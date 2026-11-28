from uuid import uuid4

import pytest
from google.genai import errors as genai_errors

from app.schemas.gemini_outputs import ExecutiveSummaryConsolidationSchema
from tests.conftest import (
    TEST_INTERNAL_TOKEN,
    build_fake_chunk_result,
    build_fake_consolidation_result,
    make_gemini_response,
)

PROCESS_ENDPOINT = "/internal/v1/transcriptions/process"


@pytest.mark.asyncio
async def test_health_endpoint(async_client):
    response = await async_client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "UP"


@pytest.mark.asyncio
async def test_process_rejects_missing_or_invalid_token(async_client):
    payload = {
        "lecture_id": str(uuid4()),
        "course_name": "Engenharia de Software",
        "raw_transcription": "A" * 150,
    }

    # Sem header
    res_missing = await async_client.post(PROCESS_ENDPOINT, json=payload)
    assert res_missing.status_code == 401

    # Token incorreto
    res_invalid = await async_client.post(
        PROCESS_ENDPOINT,
        json=payload,
        headers={"X-Internal-Token": "wrong-token"},
    )
    assert res_invalid.status_code == 401


@pytest.mark.asyncio
async def test_process_validates_payload_min_length(async_client):
    payload = {
        "lecture_id": str(uuid4()),
        "course_name": "Engenharia de Software",
        "raw_transcription": "Texto curto demais",
    }

    response = await async_client.post(
        PROCESS_ENDPOINT,
        json=payload,
        headers={"X-Internal-Token": TEST_INTERNAL_TOKEN},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_process_single_pass_success(async_client, mock_gemini_client):
    mock_gemini_client.aio.models.generate_content.return_value = make_gemini_response(
        build_fake_chunk_result("Única"),
        input_tokens=2500,
        output_tokens=850,
    )

    lecture_id = str(uuid4())
    payload = {
        "lecture_id": lecture_id,
        "course_name": "Arquitetura de Microsserviços",
        "language": "pt-BR",
        "raw_transcription": "Discussão detalhada sobre o padrão Saga e transações distribuídas. " * 20,
        "gemini_model": "gemini-2.0-flash",
    }

    response = await async_client.post(
        PROCESS_ENDPOINT,
        json=payload,
        headers={"X-Internal-Token": TEST_INTERNAL_TOKEN},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["lecture_id"] == lecture_id
    assert body["status"] == "COMPLETED"
    assert body["telemetry"]["routing_strategy"] == "SINGLE_PASS"
    assert body["telemetry"]["total_chunks_processed"] == 1
    assert body["telemetry"]["total_input_tokens"] == 2500
    assert body["telemetry"]["total_output_tokens"] == 850
    assert len(body["data"]["study_questions"]) == 3
    assert mock_gemini_client.aio.models.generate_content.await_count == 1


@pytest.mark.asyncio
async def test_process_parallel_macro_chunking_and_deduplication(
    async_client, mock_gemini_client
):
    call_counter = {"map_calls": 0}

    async def fake_generate_content(*, model, contents, config):
        if config.response_schema is ExecutiveSummaryConsolidationSchema:
            return make_gemini_response(
                build_fake_consolidation_result(),
                input_tokens=600,
                output_tokens=250,
            )
        call_counter["map_calls"] += 1
        return make_gemini_response(
            build_fake_chunk_result(f"Parte {call_counter['map_calls']}"),
            input_tokens=3000,
            output_tokens=700,
        )

    mock_gemini_client.aio.models.generate_content.side_effect = fake_generate_content

    payload = {
        "lecture_id": str(uuid4()),
        "course_name": "Sistemas Distribuídos",
        "language": "pt-BR",
        "raw_transcription": ("Parágrafo técnico aprofundado sobre consenso Raft e Paxos.\n") * 250,
        "gemini_model": "gemini-2.0-flash",
        "chunking_config": {
            "single_pass_threshold_chars": 10_000,
            "target_chunk_size_chars": 6_000,
            "overlap_chars": 500,
            "max_concurrency": 3,
        },
    }

    response = await async_client.post(
        PROCESS_ENDPOINT,
        json=payload,
        headers={"X-Internal-Token": TEST_INTERNAL_TOKEN},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["telemetry"]["routing_strategy"] == "PARALLEL_MACRO_CHUNKING"
    assert body["telemetry"]["total_chunks_processed"] >= 2
    # 1 item repetido ("Entregar trabalho prático até sexta-feira") deve aparecer apenas 1 vez
    assert body["data"]["action_items"].count("Entregar trabalho prático até sexta-feira") == 1
    assert body["data"]["executive_summary"].startswith("Resumo executivo unificado")
    # Verifica que somou os tokens dos blocos Map + a chamada de Reduce
    expected_in = call_counter["map_calls"] * 3000 + 600
    assert body["telemetry"]["total_input_tokens"] == expected_in


@pytest.mark.asyncio
async def test_process_returns_503_on_gemini_rate_limit(async_client, mock_gemini_client):
    # Simula erro 429 da API do Gemini (desativa espera de retry sobrescrevendo apenas 1 erro simulado no endpoint)
    api_error = genai_errors.APIError(code=429, response_json={"error": {"message": "Quota exceeded"}})
    mock_gemini_client.aio.models.generate_content.side_effect = api_error

    payload = {
        "lecture_id": str(uuid4()),
        "course_name": "Compiladores",
        "raw_transcription": "Análise léxica, sintática e gramáticas livres de contexto. " * 20,
    }

    # Nota: este teste aciona os 3 retries do tenacity (~6s); em CI pode-se mockar o sleep se desejar
    response = await async_client.post(
        PROCESS_ENDPOINT,
        json=payload,
        headers={"X-Internal-Token": TEST_INTERNAL_TOKEN},
    )

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == 503
    assert "Quota/Rate Limit" in body["detail"]