class LectureSyncAIError(Exception):
    """Exceção base para erros no motor de IA do LectureSync."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class GeminiRateLimitError(LectureSyncAIError):
    """Disparada quando a cota (RPM/TPM/RPD - HTTP 429) do Gemini é excedida mesmo após retries."""

    def __init__(self, message: str = "Limite de taxa (Rate Limit 429) excedido na API do Google Gemini.") -> None:
        super().__init__(message=message, status_code=503)


class GeminiTimeoutError(LectureSyncAIError):
    """Disparada quando a inferência excede o tempo limite configurado."""

    def __init__(self, message: str = "Tempo limite excedido aguardando resposta da API do Google Gemini.") -> None:
        super().__init__(message=message, status_code=504)


class GeminiStructuredOutputError(LectureSyncAIError):
    """
    Disparada quando response.parsed retorna None (ex: truncamento por MAX_TOKENS
    ou recusa por filtros de segurança residuais).
    """

    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=502)