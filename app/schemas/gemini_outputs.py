from enum import Enum
from pydantic import BaseModel, Field, field_validator


class DifficultyLevel(str, Enum):
    """
    Níveis de dificuldade padronizados com o Enum do PostgreSQL (flashcard_difficulty)
    e com o contrato da Core API em Java.
    """
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"


class TopicExtractionSchema(BaseModel):
    """
    Representa um tópico estruturado extraído diretamente da transcrição da aula.
    """
    title: str = Field(
        description="Título conciso, claro e acadêmico do tópico abordado na aula."
    )
    summary: str = Field(
        description=(
            "Síntese técnica densa (entre 60 e 120 palavras) explicando os conceitos, "
            "demonstrações, causas e efeitos ou argumentos apresentados pelo professor neste tópico."
        )
    )
    key_concepts: list[str] = Field(
        description="Lista contendo de 3 a 5 termos técnicos, conceitos-chave ou ferramentas centrais do tópico."
    )
    code_or_formulas: list[str] = Field(
        description=(
            "Lista de fórmulas matemáticas (em LaTeX) ou trechos de código importantes "
            "mencionados no tópico. Retorne uma lista vazia [] caso não existam."
        )
    )


class StudyQuestionSchema(BaseModel):
    """
    Representa um Flashcard voltado à prática de revisão ativa (Active Recall).
    Alinhado com a tabela 'flashcards' do PostgreSQL (front_question, back_answer, difficulty, hint).
    """
    question: str = Field(
        description=(
            "Pergunta conceitual clara, direta e desafiadora posicionada na frente do flashcard "
            "para testar a compreensão ativa do aluno. Proibido formular perguntas binárias de sim/não."
        )
    )
    answer: str = Field(
        description=(
            "Resposta objetiva, precisa e autocontida (máximo de 50 palavras) no verso do flashcard, "
            "baseada estritamente nas evidências da transcrição."
        )
    )
    difficulty: DifficultyLevel = Field(
        description="Classificação do rigor cognitivo exigido pelo flashcard (EASY, MEDIUM ou HARD)."
    )
    hint: str = Field(
        description=(
            "Dica breve e sutil (máximo de 15 palavras) para auxiliar na recordação ativa "
            "sem entregar a resposta diretamente."
        )
    )


class ChunkAnalysisResult(BaseModel):
    """
    Contrato Pydantic v2 compilado em Gramática Livre de Contexto (CFG) no Gemini
    para a Via Rápida (Single-Pass <= 35k tokens) e para o Estágio 1 (Parallel Map) do Macro-Chunking.

    ATENÇÃO: A ordem física dos atributos abaixo implementa o padrão In-Schema Chain-of-Thought (ADR-03)
    e NÃO deve ser alterada, pois governa o condicionamento autorregressivo dos tokens.
    """
    # 1º Passo Autorregressivo: Rascunho Analítico (Chain-of-Thought Internalizado)
    preliminary_structural_analysis: str = Field(
        description=(
            "Rascunho analítico breve (máximo de 80 palavras) mapeando cronologicamente os blocos "
            "temáticos do início, meio e fim da transcrição antes de consolidar o guia de estudos."
        )
    )

    # 2º Passo Autorregressivo: Síntese Executiva
    chunk_summary: str = Field(
        description=(
            "Resumo executivo abrangente do conteúdo ministrado (entre 150 e 300 palavras), "
            "conectando a tese central, o desenvolvimento teórico e as conclusões."
        )
    )

    # 3º Passo Autorregressivo: Decomposição Estrutural em Tópicos
    topics: list[TopicExtractionSchema] = Field(
        description=(
            "Lista ordenada cronologicamente contendo entre 4 e 8 tópicos principais "
            "extraídos diretamente deste segmento da aula."
        )
    )

    # 4º Passo Autorregressivo: Extração de Flashcards (condicionada pelos tópicos já gerados)
    suggested_questions: list[StudyQuestionSchema] = Field(
        description=(
            "Lista contendo entre 8 e 15 flashcards de revisão ativa distribuídos uniformemente "
            "entre o início, o meio e o fim do conteúdo analisado."
        )
    )

    # 5º Passo Autorregressivo: Captura de Entregas e Avisos Acadêmicos
    action_items: list[str] = Field(
        description=(
            "Lista de avisos administrativos relevantes do professor, datas de provas, "
            "leituras recomendadas ou entregas mencionadas. Retorne [] se não houver."
        )
    )

    @field_validator("suggested_questions")
    @classmethod
    def validate_minimum_questions(cls, v: list[StudyQuestionSchema]) -> list[StudyQuestionSchema]:
        if len(v) < 3:
            raise ValueError("O modelo deve extrair no mínimo 3 flashcards válidos por segmento processado.")
        return v


class ExecutiveSummaryConsolidationSchema(BaseModel):
    """
    Contrato enxuto utilizado exclusivamente no Estágio 2 (Lightweight Reduce) do Macro-Chunking (ADR-02).
    Unifica os resumos parciais dos Macro-Blocos em uma única síntese executiva coesa,
    enquanto os tópicos e flashcards originais são preservados via concatenação determinística em Python.
    """
    preliminary_structural_analysis: str = Field(
        description=(
            "Análise integradora breve (máximo de 80 palavras) identificando o fio condutor "
            "que conecta todas as partes da aula."
        )
    )
    executive_summary: str = Field(
        description=(
            "Resumo executivo global e unificado da aula inteira (entre 200 e 350 palavras), "
            "integrando de forma fluida e sem redundâncias os resumos parciais de cada hora da aula."
        )
    )