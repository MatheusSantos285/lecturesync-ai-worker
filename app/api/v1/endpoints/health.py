from typing import Annotated
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    status_code=status.HTTP_200_OK,
    summary="Verifica a integridade operacional do AI Worker",
)
async def health_check(
    settings: Annotated[Settings, Depends(get_settings)],
) -> JSONResponse:
    return JSONResponse(
        content={
            "status": "UP",
            "service": settings.PROJECT_NAME,
            "version": settings.VERSION,
            "default_model": settings.DEFAULT_GEMINI_MODEL,
        }
    )