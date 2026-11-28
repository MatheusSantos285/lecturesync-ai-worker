from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.main import app
from app.schemas.gemini_outputs import (
    ChunkAnalysisResult,
    DifficultyLevel,
    ExecutiveSummaryConsolidationSchema,
    StudyQuestionSchema,
    TopicExtractionSchema,
)

TEST_INTERNAL_TOKEN = "test-internal-secret-token-2026"


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        ENVIRONMENT="testing",
        INTERNAL_API_KEY=TEST_INTERNAL_TOKEN,
        GEMINI_API_KEY="fake-gemini-api-key-for-tests",
        DEFAULT_GEMINI_MODEL="gemini-2.0-flash",
    )


def build_fake_chunk_result(part_label: str = "Parte 1") -> ChunkAnalysisResult:
    """Cria um ChunkAnalysisResult válido respeitando a regra de >= 3 flashcards."""
    return ChunkAnalysisResult(
        preliminary_structural_analysis=f"Mapeamento estrutural da {part_label} cobrindo introdução, núcleo e conclusão.",
        chunk_summary=f"Resumo executivo denso referente à {part_label} da aula sobre arquitetura distribuída.",
        topics=[
            TopicExtractionSchema(
                title=f"Padrão Saga - {part_label}",
                summary="Gerenciamento de transações distribuídas por meio de transações locais e compensatórias.",
                key_concepts=["Saga", "Transação Compensatória", "Idempotência"],
                code_or_formulas=[],
            )
        ],
        suggested_questions=[
            StudyQuestionSchema(
                question=f"Qual o papel de uma transação compensatória na {part_label}?",
                answer="Desfazer semanticamente o efeito de uma transação local confirmada quando uma etapa posterior falha.",
                difficulty=DifficultyLevel.MEDIUM,
                hint="Pense em rollback semântico em microsserviços.",
            ),
            StudyQuestionSchema(
                question=f"Por que o protocolo 2PC é evitado em microsserviços ({part_label})?",
                answer="Porque impõe bloqueios distribuídos que reduzem disponibilidade e aumentam latência.",
                difficulty=DifficultyLevel.HARD,
                hint="Considere o teorema CAP e locks de banco.",
            ),
            StudyQuestionSchema(
                question=f"Quais são os dois estilos de coordenação do padrão Saga ({part_label})?",
                answer="Coreografia baseada em eventos e Orquestração com coordenador central.",
                difficulty=DifficultyLevel.EASY,
                hint="Um é descentralizado e o outro tem um maestro.",
            ),
        ],
        action_items=[
            "Entregar trabalho prático até sexta-feira",
            f"Ler capítulo específico da {part_label}",
        ],
    )


def build_fake_consolidation_result() -> ExecutiveSummaryConsolidationSchema:
    return ExecutiveSummaryConsolidationSchema(
        preliminary_structural_analysis="Fio condutor conectando todas as partes sobre transações distribuídas.",
        executive_summary="Resumo executivo unificado consolidando todos os macro-blocos da aula com coesão.",
    )


def make_gemini_response(parsed_obj, input_tokens: int = 1000, output_tokens: int = 400):
    """Simula o objeto de retorno de client.aio.models.generate_content."""
    return SimpleNamespace(
        parsed=parsed_obj,
        usage_metadata=SimpleNamespace(
            prompt_token_count=input_tokens,
            candidates_token_count=output_tokens,
        ),
        candidates=[SimpleNamespace(finish_reason="STOP")],
    )


@pytest.fixture
def mock_gemini_client() -> MagicMock:
    client = MagicMock()
    client.aio = MagicMock()
    client.aio.models = MagicMock()
    client.aio.models.generate_content = AsyncMock()
    return client


@pytest.fixture
async def async_client(test_settings: Settings, mock_gemini_client: MagicMock):
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.state.gemini_client = mock_gemini_client

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client

    app.dependency_overrides.clear()