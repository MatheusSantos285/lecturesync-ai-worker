from app.schemas.transcription import ChunkingConfig
from app.services.chunker import MacroChunker


def test_single_pass_below_threshold():
    chunker = MacroChunker()
    config = ChunkingConfig(single_pass_threshold_chars=140_000)
    text = "Conteúdo acadêmico sobre bancos de dados relacionais. " * 100

    result = chunker.split(text, config)

    assert result.routing_strategy == "SINGLE_PASS"
    assert len(result.chunks) == 1
    assert result.chunks[0] == text.strip()


def test_parallel_macro_chunking_with_paragraph_anchor_and_overlap():
    chunker = MacroChunker()
    config = ChunkingConfig(
        single_pass_threshold_chars=10_000,
        target_chunk_size_chars=5_000,
        overlap_chars=500,
    )
    paragraph = "Este é um parágrafo acadêmico completo sobre engenharia de software.\n"
    long_text = paragraph * 200  # ~13.800 chars

    result = chunker.split(long_text, config)

    assert result.routing_strategy == "PARALLEL_MACRO_CHUNKING"
    assert len(result.chunks) >= 3
    # Garante que há sobreposição semântica entre o fim do bloco 0 e o início do bloco 1
    tail_sample = result.chunks[0][-100:]
    assert tail_sample in result.chunks[1]


def test_chunker_fallback_without_newlines():
    chunker = MacroChunker()
    config = ChunkingConfig(
        single_pass_threshold_chars=10_000,
        target_chunk_size_chars=4_000,
        overlap_chars=300,
    )
    # Simula transcrição contínua de Whisper sem quebras de linha
    text = "Frase completa sem quebra de linha mas com pontuação final. " * 200

    result = chunker.split(text, config)

    assert result.routing_strategy == "PARALLEL_MACRO_CHUNKING"
    assert len(result.chunks) >= 3
    # Verifica que o corte ancorou em final de frase (ponto final)
    assert result.chunks[0].endswith(".")