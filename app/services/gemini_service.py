import asyncio
import logging
from dataclasses import dataclass
from typing import Generic, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel
from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

from app.core.config import Settings
from app.core.exceptions import (
    GeminiRateLimitError,
    GeminiStructuredOutputError,
    GeminiTimeoutError,
    LectureSyncAIError,
)

logger = logging.getLogger("lecturesync.worker.gemini")

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True, slots=True)
class GeminiCallResult(Generic[T]):
    """Encapsula o objeto Pydantic já validado pela CFG junto aos tokens consumidos."""
    parsed: T
    input_tokens: int
    output_tokens: int


def _is_retryable_exception(exc: BaseException) -> bool:
    """Identifica erros transitórios elegíveis para backoff exponencial (429, 5xx, timeout)."""
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
        return True
    if isinstance(exc, genai_errors.APIError):
        return exc.code in {429, 500, 502, 503, 504}
    return False


class GeminiService:
    """
    Wrapper assíncrono sobre o SDK oficial google-genai (client.aio)
    com Decodificação Restrita (CFG), Safety Settings acadêmicos e Retries.
    """

    def __init__(self, client: genai.Client, settings: Settings) -> None:
        self._client = client
        self._settings = settings

        # Salvaguarda ADR-03: previne falsos positivos em disciplinas sensíveis
        self._safety_settings = [
            types.SafetySetting(
                category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                threshold=types.HarmBlockThreshold.BLOCK_ONLY_HIGH,
            ),
            types.SafetySetting(
                category=types.HarmCategory.HARM_CATEGORY_HARASSMENT,
                threshold=types.HarmBlockThreshold.BLOCK_ONLY_HIGH,
            ),
            types.SafetySetting(
                category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                threshold=types.HarmBlockThreshold.BLOCK_ONLY_HIGH,
            ),
        ]

    async def generate_structured(
        self,
        *,
        model: str,
        system_instruction: str,
        user_prompt: str,
        response_schema: type[T],
        semaphore: asyncio.Semaphore,
        timeout_seconds: float = 90.0,
    ) -> GeminiCallResult[T]:
        """
        Executa uma chamada assíncrona controlada por semáforo com Constrained Decoding (CFG).
        """
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=self._settings.GEMINI_TEMPERATURE,
            max_output_tokens=self._settings.GEMINI_MAX_OUTPUT_TOKENS,
            response_mime_type="application/json",
            response_schema=response_schema,
            safety_settings=self._safety_settings,
        )

        async with semaphore:
            try:
                async for attempt in AsyncRetrying(
                    stop=stop_after_attempt(3),
                    wait=wait_exponential_jitter(initial=2.0, max=16.0, jitter=1.5),
                    retry=retry_if_exception(_is_retryable_exception),
                    reraise=True,
                ):
                    with attempt:
                        response = await asyncio.wait_for(
                            self._client.aio.models.generate_content(
                                model=model,
                                contents=user_prompt,
                                config=config,
                            ),
                            timeout=timeout_seconds,
                        )

            except (asyncio.TimeoutError, TimeoutError) as exc:
                logger.error("Timeout na chamada ao Gemini (%s): %s", model, exc)
                raise GeminiTimeoutError() from exc

            except genai_errors.APIError as exc:
                logger.error("Erro na API do Gemini [HTTP %s]: %s", exc.code, exc.message)
                if exc.code == 429:
                    raise GeminiRateLimitError(
                        f"Quota/Rate Limit excedido no modelo '{model}': {exc.message}"
                    ) from exc
                raise LectureSyncAIError(
                    message=f"Erro ao comunicar com o Google Gemini (HTTP {exc.code}): {exc.message}",
                    status_code=502,
                ) from exc

        parsed_output = response.parsed
        if not isinstance(parsed_output, response_schema):
            finish_reason = None
            if response.candidates:
                finish_reason = response.candidates[0].finish_reason
            logger.error(
                "Falha no parsing estruturado (CFG) no modelo %s. finish_reason=%s",
                model,
                finish_reason,
            )
            raise GeminiStructuredOutputError(
                f"O modelo '{model}' não retornou um objeto válido para '{response_schema.__name__}' "
                f"(finish_reason={finish_reason}). Possível truncamento por MAX_TOKENS ou bloqueio de segurança."
            )

        usage = response.usage_metadata
        input_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        output_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)

        return GeminiCallResult(
            parsed=parsed_output,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )