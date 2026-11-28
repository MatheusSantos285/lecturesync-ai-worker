import secrets
from typing import Annotated
from fastapi import Depends, Header, HTTPException, status
from app.core.config import Settings, get_settings


async def verify_internal_token(
    x_internal_token: Annotated[
        str | None,
        Header(
            alias="X-Internal-Token",
            description="Token secreto de autenticação inter-serviços (Java Core API -> Python Worker).",
        ),
    ] = None,
    settings: Annotated[Settings, Depends(get_settings)] = None,
) -> None:
    """
    Dependência de segurança que valida o cabeçalho X-Internal-Token em tempo constante.
    Rejeita chamadas sem o header ou com credencial divergente com HTTP 401.
    """
    if not x_internal_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Cabeçalho de autenticação interna 'X-Internal-Token' ausente.",
        )

    is_valid = secrets.compare_digest(
        x_internal_token.encode("utf-8"),
        settings.INTERNAL_API_KEY.encode("utf-8"),
    )

    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de serviço interno inválido.",
        )