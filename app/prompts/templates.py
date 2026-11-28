SYSTEM_INSTRUCTION_EXTRACTION = (
    "Atue como um Especialista em Pedagogia Universitária e Engenharia do Conhecimento. "
    "Analise a transcrição bruta da aula fornecida, ignorando vícios de linguagem oral, "
    "hesitações, ruídos de transcrição automática e digressões fora do tema. "
    "Extraia um guia de estudos academicamente rigoroso, preservando definições técnicas, "
    "fórmulas, trechos de código, relações de causa e efeito e exemplos práticos de forma "
    "uniforme ao longo de todo o conteúdo (início, meio e fim). "
    "Não invente informações ausentes da transcrição e respeite estritamente o idioma solicitado."
)

SYSTEM_INSTRUCTION_CONSOLIDATION = (
    "Atue como um Editor Acadêmico Sênior. Sua tarefa é unificar resumos executivos parciais "
    "provenientes de diferentes blocos cronológicos de uma mesma aula universitária em uma "
    "única síntese global coesa, fluida e sem repetições. Preserve a progressão lógica dos "
    "conceitos do início ao encerramento da aula."
)


def build_extraction_prompt(
    *,
    course_name: str,
    language: str,
    transcript_segment: str,
    chunk_index: int = 1,
    total_chunks: int = 1,
) -> str:
    """
    Monta o prompt do usuário para a Via Rápida (Single-Pass) ou para cada bloco do Parallel Map.
    """
    segment_header = (
        f"Segmento {chunk_index} de {total_chunks} da aula."
        if total_chunks > 1
        else "Transcrição integral da aula."
    )

    return (
        f"DISCIPLINA: {course_name}\n"
        f"IDIOMA DE SAÍDA OBRIGATÓRIO: {language}\n"
        f"ESCOPO: {segment_header}\n\n"
        "INSTRUÇÕES ADICIONAIS:\n"
        "- Preencha primeiro 'preliminary_structural_analysis' mapeando a linha do tempo deste trecho.\n"
        "- Mantenha a distribuição uniforme de tópicos e flashcards entre início, meio e fim do texto.\n"
        "- Caso este segmento possua trechos repetidos nas extremidades (overlap), não duplique conceitos.\n\n"
        "TRANSCRIÇÃO DA AULA:\n"
        f"{transcript_segment}"
    )


def build_consolidation_prompt(
    *,
    course_name: str,
    language: str,
    partial_summaries: list[str],
) -> str:
    """
    Monta o prompt enxuto do Estágio 2 (Lightweight Reduce) para unificar os resumos parciais.
    """
    formatted_parts = "\n\n".join(
        f"### Parte {idx} de {len(partial_summaries)}\n{summary}"
        for idx, summary in enumerate(partial_summaries, start=1)
    )

    return (
        f"DISCIPLINA: {course_name}\n"
        f"IDIOMA DE SAÍDA OBRIGATÓRIO: {language}\n\n"
        "Abaixo estão os resumos executivos parciais extraídos em ordem cronológica dos macro-blocos "
        "da aula. Consolide-os em um único resumo executivo global coeso e abrangente:\n\n"
        f"{formatted_parts}"
    )