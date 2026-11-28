import asyncio
import logging
import time

from app.prompts.templates import (
    SYSTEM_INSTRUCTION_CONSOLIDATION,
    SYSTEM_INSTRUCTION_EXTRACTION,
    build_consolidation_prompt,
    build_extraction_prompt,
)
from app.schemas.gemini_outputs import (
    ChunkAnalysisResult,
    ExecutiveSummaryConsolidationSchema,
    StudyQuestionSchema,
    TopicExtractionSchema,
)
from app.schemas.transcription import (
    ConsolidatedLectureData,
    ProcessingTelemetry,
    TranscriptionProcessRequest,
    TranscriptionProcessResponse,
)
from app.services.chunker import MacroChunker
from app.services.gemini_service import GeminiCallResult, GeminiService

logger = logging.getLogger("lecturesync.worker.orchestrator")


class TranscriptionOrchestrator:
    """
    Orquestra o pipeline ponta a ponta do AI Worker:
    MacroChunker -> asyncio.gather(GeminiService + Semaphore) -> Merge & Lightweight Reduce -> Telemetria.
    """

    def __init__(self, chunker: MacroChunker, gemini_service: GeminiService) -> None:
        self._chunker = chunker
        self._gemini_service = gemini_service

    @staticmethod
    def _deduplicate_strings(items: list[str]) -> list[str]:
        """Deduplica itens textuais preservando a ordem cronológica original (case-insensitive)."""
        seen: set[str] = set()
        result: list[str] = []
        for item in items:
            normalized = " ".join(item.strip().lower().split())
            if normalized and normalized not in seen:
                seen.add(normalized)
                result.append(item.strip())
        return result

    async def process(self, payload: TranscriptionProcessRequest) -> TranscriptionProcessResponse:
        """
        Executa o processamento completo de uma transcrição e retorna o contrato tipado para a Core API Java.
        """
        start_time = time.perf_counter()
        model_name = payload.gemini_model.value
        chunking_result = self._chunker.split(payload.raw_transcription, payload.chunking_config)
        chunks = chunking_result.chunks
        total_chunks = len(chunks)

        logger.info(
            "Iniciando processamento | lecture_id=%s | strategy=%s | chunks=%d | model=%s",
            payload.lecture_id,
            chunking_result.routing_strategy,
            total_chunks,
            model_name,
        )

        semaphore = asyncio.Semaphore(payload.chunking_config.max_concurrency)

        # =====================================================================
        # VIA RÁPIDA: SINGLE-PASS (<= ~35k tokens)
        # =====================================================================
        if total_chunks == 1:
            prompt = build_extraction_prompt(
                course_name=payload.course_name,
                language=payload.language,
                transcript_segment=chunks[0],
                chunk_index=1,
                total_chunks=1,
            )
            single_result = await self._gemini_service.generate_structured(
                model=model_name,
                system_instruction=SYSTEM_INSTRUCTION_EXTRACTION,
                user_prompt=prompt,
                response_schema=ChunkAnalysisResult,
                semaphore=semaphore,
            )

            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
            parsed = single_result.parsed

            return TranscriptionProcessResponse(
                lecture_id=payload.lecture_id,
                status="COMPLETED",
                data=ConsolidatedLectureData(
                    preliminary_structural_analysis=parsed.preliminary_structural_analysis,
                    executive_summary=parsed.chunk_summary,
                    topics=parsed.topics,
                    study_questions=parsed.suggested_questions,
                    action_items=self._deduplicate_strings(parsed.action_items),
                ),
                telemetry=ProcessingTelemetry(
                    routing_strategy=chunking_result.routing_strategy,
                    total_chunks_processed=1,
                    total_input_tokens=single_result.input_tokens,
                    total_output_tokens=single_result.output_tokens,
                    processing_time_ms=elapsed_ms,
                    model_used=model_name,
                ),
            )

        # =====================================================================
        # ESTÁGIO 1 (PARALLEL MAP): MACRO-CHUNKING CONCORRENTE COM ASYNCIO.GATHER
        # =====================================================================
        map_tasks = [
            self._gemini_service.generate_structured(
                model=model_name,
                system_instruction=SYSTEM_INSTRUCTION_EXTRACTION,
                user_prompt=build_extraction_prompt(
                    course_name=payload.course_name,
                    language=payload.language,
                    transcript_segment=chunk_text,
                    chunk_index=idx,
                    total_chunks=total_chunks,
                ),
                response_schema=ChunkAnalysisResult,
                semaphore=semaphore,
            )
            for idx, chunk_text in enumerate(chunks, start=1)
        ]

        partial_results: list[GeminiCallResult[ChunkAnalysisResult]] = await asyncio.gather(*map_tasks)

        # Agregação determinística em Python (preserva fidelidade técnica dos tópicos e flashcards)
        total_input_tokens = 0
        total_output_tokens = 0
        partial_summaries: list[str] = []
        all_topics: list[TopicExtractionSchema] = []
        all_questions: list[StudyQuestionSchema] = []
        all_action_items: list[str] = []

        for result in partial_results:
            total_input_tokens += result.input_tokens
            total_output_tokens += result.output_tokens
            partial_summaries.append(result.parsed.chunk_summary)
            all_topics.extend(result.parsed.topics)
            all_questions.extend(result.parsed.suggested_questions)
            all_action_items.extend(result.parsed.action_items)

        # =====================================================================
        # ESTÁGIO 2 (LIGHTWEIGHT REDUCE): CONSOLIDAÇÃO GLOBAL DO RESUMO EXECUTIVO
        # =====================================================================
        consolidation_prompt = build_consolidation_prompt(
            course_name=payload.course_name,
            language=payload.language,
            partial_summaries=partial_summaries,
        )

        consolidation_result = await self._gemini_service.generate_structured(
            model=model_name,
            system_instruction=SYSTEM_INSTRUCTION_CONSOLIDATION,
            user_prompt=consolidation_prompt,
            response_schema=ExecutiveSummaryConsolidationSchema,
            semaphore=semaphore,
        )

        total_input_tokens += consolidation_result.input_tokens
        total_output_tokens += consolidation_result.output_tokens
        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)

        logger.info(
            "Processamento concluído | lecture_id=%s | chunks=%d | in_tokens=%d | out_tokens=%d | time_ms=%.2f",
            payload.lecture_id,
            total_chunks,
            total_input_tokens,
            total_output_tokens,
            elapsed_ms,
        )

        return TranscriptionProcessResponse(
            lecture_id=payload.lecture_id,
            status="COMPLETED",
            data=ConsolidatedLectureData(
                preliminary_structural_analysis=consolidation_result.parsed.preliminary_structural_analysis,
                executive_summary=consolidation_result.parsed.executive_summary,
                topics=all_topics,
                study_questions=all_questions,
                action_items=self._deduplicate_strings(all_action_items),
            ),
            telemetry=ProcessingTelemetry(
                routing_strategy=chunking_result.routing_strategy,
                total_chunks_processed=total_chunks,
                total_input_tokens=total_input_tokens,
                total_output_tokens=total_output_tokens,
                processing_time_ms=elapsed_ms,
                model_used=model_name,
            ),
        )