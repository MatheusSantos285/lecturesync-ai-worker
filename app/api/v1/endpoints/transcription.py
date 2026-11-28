from typing import Annotated
from fastapi import APIRouter, Depends, Request, status

from app.core.config import Settings, get_settings
from app.core.security import verify_internal_token
from app.schemas.transcription import (
    TranscriptionProcessRequest,
    TranscriptionProcessResponse,
)
from app.services.chunker import MacroChunker
from app.services.gemini_service import GeminiService
from app.services.orchestrator import TranscriptionOrchestrator

router = APIRouter(
    prefix="/transcriptions",
    tags=["Internal - Transcription AI"],
)


def get_orchestrator(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TranscriptionOrchestrator:
    """
    Constrói o orquestrador reutilizando o genai.Client gerenciado no lifespan da aplicação.
    """
    gemini_service = GeminiService(
        client=request.app.state.gemini_client,
        settings=settings,
    )
    return TranscriptionOrchestrator(
        chunker=MacroChunker(),
        gemini_service=gemini_service,
    )


@router.post(
    "/process",
    response_model=TranscriptionProcessResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_internal_token)],
    summary="Processa transcrição longa via Macro-Chunking Paralelo no Gemini",
    responses={
        401: {"description": "Token interno (X-Internal-Token) ausente ou inválido."},
        422: {"description": "Erro de validação no payload de entrada."},
        502: {"description": "Falha de comunicação ou parsing estruturado (CFG) no Google Gemini."},
        503: {"description": "Limite de taxa (Rate Limit 429) excedido na API do Google Gemini."},
        504: {"description": "Timeout aguardando resposta da API do Google Gemini."},
    },
)
async def process_transcription_endpoint(
    payload: TranscriptionProcessRequest,
    orchestrator: Annotated[TranscriptionOrchestrator, Depends(get_orchestrator)],
) -> TranscriptionProcessResponse:
    """
    Recebe a transcrição bruta do backend Java, decide entre Single-Pass ou
    Macro-Chunking Paralelo (asyncio.gather + Semaphore) e retorna o guia consolidado com telemetria.
    """
    return await orchestrator.process(payload)