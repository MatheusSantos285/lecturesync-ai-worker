# LectureSync - AI Worker (Microsserviço de Processamento Cognitivo)

O **LectureSync AI Worker** (`lecturesync-ai-worker`) é o microsserviço assíncrono em Python dedicado ao processamento de linguagem natural e síntese pedagógica do ecossistema **LectureSync**. Ele opera isolado na rede interna, sendo acionado pela Core API (Java 21 / Spring Boot 3) para transformar transcrições brutas de aulas longas em **Guias de Estudo Estruturados** (Resumo Executivo, Tópicos Principais, Flashcards de revisão ativa e Tarefas/Avisos) com telemetria completa de tokens e latência.

---

## Arquitetura e Decisões Técnicas (ADRs)

O serviço foi construído sobre **FastAPI**, **Pydantic v2** e o SDK oficial **`google-genai`**, traduzindo diretamente as decisões arquiteturais do projeto:

* **SDK Assíncrono Unificado (`google-genai`):** Execução não-bloqueante via `client.aio.models.generate_content`, com o ciclo de vida do cliente gerenciado no `lifespan` da aplicação FastAPI.
* **Roteamento Adaptativo e Macro-Chunking Temporal Paralelo:**
  * **Via Rápida (`SINGLE_PASS`):** Transcrições com até $140.000$ caracteres (aproximadamente $35.000$ tokens) são processadas em uma única chamada direta.
  * **Via Paralela (`PARALLEL_MACRO_CHUNKING`):** Transcrições extensas são fatiadas em macro-blocos de aproximadamente $120.000$ caracteres com *overlap* semântico de $4.000$ caracteres (respeitando quebras de parágrafo e pontuação), processados concorrentemente via `asyncio.gather` sob controle de `asyncio.Semaphore`. A consolidação combina agregação determinística em Python (preservando a ordem cronológica e deduplicando `action_items`) com um estágio *Lightweight Reduce* apenas para o resumo executivo.
* **Estabilidade de Contrato via CFG e *In-Schema CoT*:** Os schemas **Pydantic v2** são compilados em Gramática Livre de Contexto (*Constrained Decoding*), utilizando ordenação topológica *Chain-of-Thought* (`preliminary_structural_analysis` como primeiro campo) e `safety_settings` calibrados em `BLOCK_ONLY_HIGH` para evitar falsos positivos em conteúdos acadêmicos.
* **Resiliência e Observabilidade:** Retentativas automáticas com *exponential backoff* e *jitter* via `tenacity` para falhas transitórias (`429`, `5xx`, *timeout*) e respostas de erro padronizadas no formato **RFC 7807 (*Problem Details*)**.
* **Segurança Inter-Serviços:** Autenticação obrigatória via cabeçalho `X-Internal-Token` validado em tempo constante (`secrets.compare_digest`), prevenindo ataques de temporização (*timing attacks*).

---

## Estrutura do Projeto

```text
lecturesync-ai-worker/
├── app/
│   ├── main.py                      # Instância FastAPI, lifespan (genai.Client) e Handlers RFC 7807
│   ├── core/
│   │   ├── config.py                # Pydantic BaseSettings (env vars e limiares de chunking)
│   │   ├── security.py              # Validação do header X-Internal-Token
│   │   └── exceptions.py            # Exceções de domínio (429, Timeout, CFG Error)
│   ├── api/v1/
│   │   ├── router.py                # Agregador de rotas v1
│   │   └── endpoints/
│   │       ├── health.py            # GET /health
│   │       └── transcription.py     # POST /internal/v1/transcriptions/process
│   ├── schemas/
│   │   ├── gemini_outputs.py        # Schemas Pydantic v2 para CFG (CoT topológico)
│   │   └── transcription.py         # Contratos Request/Response + Telemetria
│   ├── services/
│   │   ├── chunker.py               # Roteador adaptativo + Macro-Chunking semântico
│   │   ├── gemini_service.py        # Wrapper assíncrono + Semaphore + Retries (tenacity)
│   │   └── orchestrator.py          # Pipeline Single-Pass vs. Parallel Map + Lightweight Reduce
│   └── prompts/
│       └── templates.py             # System instructions e templates pedagógicos
├── tests/                           # Suíte Pytest (unitários e integração assíncrona)
├── Dockerfile                       # Imagem python:3.12-slim com usuário não-root e HEALTHCHECK
├── docker-compose.yml
├── pyproject.toml
└── requirements.txt
```

---

## Variáveis de Ambiente

Crie um arquivo `.env` na raiz do projeto com as configurações abaixo:

| Variável | Descrição | Valor Padrão |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | Chave da API do Google Gemini | *(Obrigatória)* |
| `INTERNAL_API_KEY` | Segredo compartilhado com a Core API Java (`X-Internal-Token`) | *(Obrigatória)* |
| `DEFAULT_GEMINI_MODEL` | Modelo padrão do Gemini utilizado na geração | `gemini-3.5-flash-lite` |
| `GEMINI_TEMPERATURE` | Temperatura de amostragem do modelo | `0.15` |
| `GEMINI_MAX_OUTPUT_TOKENS` | Limite máximo de tokens de saída por chamada | `8192` |
| `MAX_CONCURRENCY` | Limite de chamadas simultâneas no `asyncio.Semaphore` | `5` |

---

## Endpoints Disponíveis

A documentação interativa (*Swagger UI*) pode ser acessada em `http://127.0.0.1:8001/docs`.

* `GET /health` — *Liveness/Readiness probe* retornando status operacional, versão e modelo ativo.
* `POST /internal/v1/transcriptions/process` — Rota interna protegida por `X-Internal-Token`. Recebe o payload da transcrição bruta, executa o pipeline cognitivo e devolve o guia consolidado acompanhado da telemetria (`routing_strategy`, `total_chunks_processed`, `total_input_tokens`, `total_output_tokens`, `processing_time_ms` e `model_used`).

---

## Como Executar

### 1. Execução Local (Desenvolvimento)
1. Certifique-se de ter **Python 3.11+** instalado.
2. Crie e ative o ambiente virtual e instale as dependências:
   ```bash
   python -m venv .venv
   # Windows (PowerShell):
   .\.venv\Scripts\Activate.ps1
   # Linux/macOS:
   source .venv/bin/activate

   pip install --only-binary=:all: -r requirements.txt
   ```
3. Execute a suíte de testes automatizados:
   ```bash
   pytest -v
   ```
4. Inicie o servidor ASGI na porta `8001`:
   ```bash
   uvicorn app.main:app --reload --port 8001
   ```

### 2. Execução via Docker Compose
```bash
docker compose up --build -d
docker compose logs -f ai-worker
```

---
*Projeto desenvolvido como componente prático de Engenharia de Software.*