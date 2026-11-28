from enum import Enum
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.gemini_outputs import StudyQuestionSchema, TopicExtractionSchema


class GeminiModelType(str, Enum):
    """
    Catálogo de modelos homologados na arquitetura do LectureSync (ADR-01 e Anexo 3).
    """
    GEMINI_2_0_FLASH = "gemini-2.0-flash"
    GEMINI_2_0_FLASH_LITE = "gemini-2.0-flash-lite"
    GEMINI_2_5_FLASH = "gemini-2.5-flash"
    GEMINI_2_5_PRO = "gemini-2.5-pro"
    GEMINI_3_5_FLASH_LITE = "gemini-3.5-flash-lite"


class ChunkingConfig(BaseModel):
    """
    Parâmetros de controle do Roteador Adaptativo e do Macro-Chunking Temporal Paralelo.
    Valores padrão calibrados segundo a modelagem matemática do ADR-02 (Anexo 1),
    mas abertos a sobrescrita pelo Backend Java para testes e ajuste fino (Anexo 3).
    """
    model_config = ConfigDict(extra="forbid")

    single_pass_threshold_chars: int = Field(
        default=140_000,
        ge=10_000,
        le=200_000,
        description="Limite em caracteres (~35k tokens) para execução direta em Single-Pass sem fatiamento."
    )
    target_chunk_size_chars: int = Field(
        default=120_000,
        ge=2_000,
        le=160_000,
        description="Tamanho alvo de cada Macro-Bloco em caracteres (~30k tokens no padrão de 120.000)."
    )
    overlap_chars: int = Field(
        default=4_000,
        ge=0,
        le=20_000,
        description="Janela de sobreposição semântica (~1k tokens no padrão de 4.000) entre Macro-Blocos."
    )
    max_concurrency: int = Field(
        default=5,
        ge=1,
        le=15,
        description="Limite do asyncio.Semaphore para chamadas concorrentes ao Gemini."
    )

    @model_validator(mode="after")
    def validate_overlap_smaller_than_chunk(self) -> "ChunkingConfig":
        if self.overlap_chars >= self.target_chunk_size_chars:
            raise ValueError(
                f"overlap_chars ({self.overlap_chars}) deve ser estritamente menor "
                f"que target_chunk_size_chars ({self.target_chunk_size_chars})."
            )
        return self


class TranscriptionProcessRequest(BaseModel):
    """
    Payload enviado pelo Backend Principal (Java 21 / Spring Boot 3) para o AI Worker.
    """
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "lecture_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
                "course_name": "Arquitetura de Software e Microsserviços",
                "language": "pt-BR",
                "raw_transcription": "Bom dia turma, na aula de hoje vamos aprofundar o padrão Saga...",
                "gemini_model": "gemini-2.0-flash",
                "chunking_config": {
                    "single_pass_threshold_chars": 140000,
                    "target_chunk_size_chars": 120000,
                    "overlap_chars": 4000,
                    "max_concurrency": 5,
                },
            }
        },
    )

    lecture_id: UUID = Field(
        ...,
        description="Identificador único (UUID) da transcrição registrado no PostgreSQL pelo backend Java."
    )
    course_name: str = Field(
        ...,
        min_length=2,
        max_length=255,
        description="Nome da disciplina ou curso para contextualização pedagógica do prompt."
    )
    language: str = Field(
        default="pt-BR",
        min_length=2,
        max_length=10,
        description="Idioma base da transcrição e do guia de estudos gerado."
    )
    raw_transcription: str = Field(
        ...,
        min_length=100,
        description="Texto bruto integral da transcrição da aula universitária."
    )
    gemini_model: GeminiModelType = Field(
        default=GeminiModelType.GEMINI_2_0_FLASH,
        description="Motor de inferência Gemini a ser acionado."
    )
    chunking_config: ChunkingConfig = Field(
        default_factory=ChunkingConfig,
        description="Configurações de particionamento contextual e paralelismo."
    )


class ProcessingTelemetry(BaseModel):
    """
    Metadados de observabilidade e consumo de recursos para persistência na coluna JSONB 'ai_metadata'.
    """
    routing_strategy: str = Field(
        description="Estratégia acionada pelo roteador: 'SINGLE_PASS' ou 'PARALLEL_MACRO_CHUNKING'."
    )
    total_chunks_processed: int = Field(
        ge=1,
        description="Quantidade de blocos processados no estágio de extração."
    )
    total_input_tokens: int = Field(
        ge=0,
        description="Soma dos tokens de entrada consumidos em todas as chamadas ao Gemini."
    )
    total_output_tokens: int = Field(
        ge=0,
        description="Soma dos tokens de saída gerados pelo Gemini."
    )
    processing_time_ms: float = Field(
        ge=0.0,
        description="Tempo total de processamento fim-a-fim no worker Python em milissegundos."
    )
    model_used: str = Field(
        description="Identificador exato do modelo Gemini utilizado na inferência."
    )


class ConsolidatedLectureData(BaseModel):
    """
    Guia de estudos final consolidado e validado para persistência relacional no Java.
    """
    preliminary_structural_analysis: str = Field(
        description="Raciocínio estrutural (Chain-of-Thought) consolidado da aula."
    )
    executive_summary: str = Field(
        description="Resumo executivo unificado da aula inteira (compatível com Markdown)."
    )
    topics: list[TopicExtractionSchema] = Field(
        description="Lista consolidada e ordenada cronologicamente dos tópicos principais da aula."
    )
    study_questions: list[StudyQuestionSchema] = Field(
        description="Deck consolidado de flashcards para revisão ativa."
    )
    action_items: list[str] = Field(
        description="Lista deduplicada de tarefas, leituras, avisos ou datas importantes mencionadas."
    )


class TranscriptionProcessResponse(BaseModel):
    """
    Contrato oficial de resposta (HTTP 200 OK) retornado pelo FastAPI para o Spring Boot.
    """
    model_config = ConfigDict(from_attributes=True)

    lecture_id: UUID
    status: str = Field(default="COMPLETED")
    data: ConsolidatedLectureData
    telemetry: ProcessingTelemetry