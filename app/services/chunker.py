from dataclasses import dataclass
from app.schemas.transcription import ChunkingConfig


@dataclass(frozen=True, slots=True)
class ChunkingResult:
    """Resultado imutável do particionamento de contexto."""
    routing_strategy: str  # "SINGLE_PASS" | "PARALLEL_MACRO_CHUNKING"
    chunks: list[str]


class MacroChunker:
    """
    Responsável pelo Roteamento Adaptativo de Contexto e pelo Macro-Chunking Temporal
    com janela deslizante de sobreposição (ADR-02).
    """

    @staticmethod
    def _find_semantic_split_point(text: str, search_start: int, search_end: int) -> int:
        """
        Procura o melhor ponto de corte semântico nos últimos 20% do bloco:
        1º Quebra de parágrafo (\n)
        2º Final de frase (. , ? , ! seguido de espaço)
        3º Último espaço em branco
        4º Corte exato em search_end (fallback extremo)
        """
        newline_pos = text.rfind("\n", search_start, search_end)
        if newline_pos != -1:
            return newline_pos + 1

        for punctuation in (". ", "? ", "! "):
            punct_pos = text.rfind(punctuation, search_start, search_end)
            if punct_pos != -1:
                return punct_pos + len(punctuation)

        space_pos = text.rfind(" ", search_start, search_end)
        if space_pos != -1:
            return space_pos + 1

        return search_end

    def split(self, raw_text: str, config: ChunkingConfig) -> ChunkingResult:
        """
        Decide entre Via Rápida (Single-Pass) ou Macro-Chunking Temporal Paralelo.
        """
        cleaned_text = raw_text.strip()
        total_length = len(cleaned_text)

        # Via Rápida (Single-Pass Guiado para transcrições <= ~35k tokens)
        if total_length <= config.single_pass_threshold_chars:
            return ChunkingResult(
                routing_strategy="SINGLE_PASS",
                chunks=[cleaned_text],
            )

        # Via de Macro-Chunking Temporal Paralelo
        chunks: list[str] = []
        start = 0
        chunk_size = config.target_chunk_size_chars
        overlap = config.overlap_chars

        while start < total_length:
            end = min(start + chunk_size, total_length)

            if end < total_length:
                search_window_start = start + int(chunk_size * 0.8)
                end = self._find_semantic_split_point(cleaned_text, search_window_start, end)

            segment = cleaned_text[start:end].strip()
            if segment:
                chunks.append(segment)

            if end >= total_length:
                break

            # Garante progresso monotônico mesmo em bordas anômalas
            next_start = max(end - overlap, start + 1)
            start = next_start

        return ChunkingResult(
            routing_strategy="PARALLEL_MACRO_CHUNKING",
            chunks=chunks,
        )