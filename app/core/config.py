from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    """
    Configurações globais do microsserviço LectureSync AI Worker.
    Carrega variáveis automaticamente do ambiente ou do arquivo .env.
    """
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Identificação do Serviço
    PROJECT_NAME: str = "LectureSync AI Worker"
    VERSION: str = "1.0.0"
    ENVIRONMENT: str = Field(default="development", description="development | staging | production")
    API_V1_PREFIX: str = "/internal/v1"

    # Segurança Inter-Serviços (Java Core API -> Python AI Worker)
    INTERNAL_API_KEY: str = Field(
        ...,
        min_length=16,
        description="Segredo compartilhado validado no header X-Internal-Token."
    )

    # Credenciais e Modelos Google Gemini (ADR-01)
    GEMINI_API_KEY: str = Field(
        ...,
        min_length=10,
        description="Chave de API do Google AI Studio para o SDK google-genai."
    )
    DEFAULT_GEMINI_MODEL: str = Field(
        default="gemini-2.0-flash",
        description="Motor primário selecionado no ADR-01 (1M TPM Free Tier)."
    )
    GEMINI_TEMPERATURE: float = Field(
        default=0.15,
        ge=0.0,
        le=1.0,
        description="Temperatura baixa para evitar loops de repetição e garantir rigor acadêmico."
    )
    GEMINI_MAX_OUTPUT_TOKENS: int = Field(
        default=8192,
        ge=1024,
        le=8192,
        description="Limite máximo de saída da família Flash."
    )

    # Parâmetros de Engenharia de Contexto e Macro-Chunking (ADR-02)
    SAFE_SINGLE_PASS_THRESHOLD_CHARS: int = Field(
        default=140_000,
        description="Limiar anti-Lost in the Middle (~35.000 tokens). Acima disso, ativa o Macro-Chunking."
    )
    DEFAULT_MACRO_CHUNK_SIZE_CHARS: int = Field(
        default=120_000,
        description="Tamanho padrão do Macro-Bloco (~30.000 tokens / ~1h de aula)."
    )
    DEFAULT_OVERLAP_CHARS: int = Field(
        default=4_000,
        description="Janela deslizante de sobreposição (~1.000 tokens) ancorada em quebras de parágrafo."
    )
    DEFAULT_MAX_CONCURRENCY: int = Field(
        default=5,
        ge=1,
        le=15,
        description="Limite padrão do asyncio.Semaphore para preservar a cota de 15 RPM do Free Tier."
    )


@lru_cache
def get_settings() -> Settings:
    """Retorna instância em cache das configurações da aplicação."""
    return Settings()