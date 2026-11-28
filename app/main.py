import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from google import genai

from app.api.v1.endpoints import health
from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.exceptions import LectureSyncAIError

# Configuração de Logging Estruturado
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("lecturesync.worker")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Gerencia o ciclo de vida do aplicativo FastAPI.
    Inicializa o cliente unificado google-genai no startup e libera recursos no shutdown.
    """
    settings = get_settings()
    logger.info(
        "Inicializando %s v%s [Ambiente: %s]",
        settings.PROJECT_NAME,
        settings.VERSION,
        settings.ENVIRONMENT,
    )

    app.state.gemini_client = genai.Client(api_key=settings.GEMINI_API_KEY)
    logger.info(
        "Cliente google-genai inicializado com sucesso. Motor padrão: %s",
        settings.DEFAULT_GEMINI_MODEL,
    )

    yield

    logger.info("Encerrando %s...", settings.PROJECT_NAME)


def create_application() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.VERSION,
        description=(
            "Microsserviço Worker de Inteligência Artificial do LectureSync. "
            "Opera em rede interna executando Macro-Chunking Temporal Paralelo e "
            "Decodificação Restrita (CFG) via Google Gemini SDK (google-genai)."
        ),
        lifespan=lifespan,
        docs_url="/docs" if settings.ENVIRONMENT != "production" else None,
        redoc_url="/redoc" if settings.ENVIRONMENT != "production" else None,
    )

    # =========================================================================
    # EXCEPTION HANDLERS GLOBAIS (RFC 7807-friendly para a Core API Java)
    # =========================================================================
    @app.exception_handler(LectureSyncAIError)
    async def lecturesync_ai_error_handler(
        request: Request, exc: LectureSyncAIError
    ) -> JSONResponse:
        logger.warning(
            "Erro de domínio de IA [%s] em %s: %s",
            exc.status_code,
            request.url.path,
            exc.message,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "type": f"https://lecturesync.com.br/errors/{exc.__class__.__name__.lower()}",
                "title": "Falha no Motor de Inteligência Artificial",
                "status": exc.status_code,
                "detail": exc.message,
                "instance": str(request.url.path),
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception("Erro interno não tratado em %s: %s", request.url.path, exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "type": "https://lecturesync.com.br/errors/internal-server-error",
                "title": "Erro Interno no AI Worker",
                "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
                "detail": "Ocorreu um erro inesperado durante o processamento da transcrição.",
                "instance": str(request.url.path),
            },
        )

    # =========================================================================
    # REGISTRO DE ROTAS
    # =========================================================================
    app.include_router(health.router)
    app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)

    return app


app = create_application()