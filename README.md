# Grounded Customer Support RAG Chatbot

A production-oriented Customer Support Retrieval-Augmented Generation (RAG) chatbot built with **FastAPI**, **Pydantic v2**, **ChromaDB**, and the **Gemini API** through Google's OpenAI-compatible endpoint. It includes pre-retrieval input guardrails, post-generation citation/PII output guardrails, confidence-based human handoff, telemetry, and a 40-case evaluation suite.

---

## Architecture

```mermaid
flowchart TD
    U["Client (POST /chat)"] --> IG["Input Guardrail (app/guardrails_input.py)\nDeterministic regex + LLM classifier"]
    UP["POST /documents (.md / .txt / .pdf)"] --> ING["Document extraction and chunking"]
    ING --> VS
    IG -- "Blocked (off_topic / pii / injection / unsafe)" --> REF["In-Character Refusal + Telemetry"]
    IG -- "Allowed (safe)" --> VS["ChromaDB Vector Store (app/vectorstore.py)\nCosine similarity retrieve(query, k)"]
    VS --> CONF{"Any chunk >=\nmin_relevance_score?"}
    CONF -- "No (Low Confidence)" --> HO1["Human Handoff + Telemetry"]
    CONF -- "Yes" --> LLM["Grounded LLM (app/prompts.py)\nStrict JSON GroundedAnswer"]
    LLM --> OG["Output Guardrail (app/guardrails_output.py)\nPII/secret scan + Citation URL verification"]
    OG -- "Failed / Secret Leak" --> HO2["Safe Fallback Handoff + Telemetry"]
    OG -- "Approved / Redacted" --> RESP["ChatResponse (reply + verified citations + latency_ms)"]
```

---

## Repository Structure

```text
.
├── app/
│   ├── __init__.py
│   ├── chunking.py           # Markdown, text, and PDF extraction with heading-aware chunking
│   ├── config.py             # Pydantic v2 BaseSettings
│   ├── errors.py             # Explicit LLM configuration and provider errors
│   ├── guardrails_input.py   # Deterministic pre-checks + structured LLM input classifier
│   ├── guardrails_output.py  # PII/secret scanner + citation URL verifier + safe fallback
│   ├── ingest.py             # App-level ingestion helper
│   ├── main.py               # FastAPI endpoints (/health, /chat, /metrics, /ingest, /documents)
│   ├── models.py             # Article, chunk, health, and ingest schemas
│   ├── pipeline.py           # SupportPipeline orchestration + TelemetryStore
│   ├── prompts.py            # Strict grounded SYSTEM_PROMPT + user prompt builder
│   ├── rag.py                # Standalone RAGService helper
│   ├── schemas.py            # ChatRequest, Citation, GuardrailDecision, GroundedAnswer, ChatResponse, MetricsResponse
│   └── vectorstore.py        # ChromaDB PersistentClient + retrieve() + pgvector interface notes
├── data/
│   └── help_articles/        # 30 generated Markdown help-center articles
├── evals/
│   ├── dataset.json          # 20 support Q&A + 20 adversarial/tricky cases
│   └── run_eval.py           # Evaluation runner writing evals/report.md
├── scripts/
│   ├── generate_sample_articles.py  # Generates 30 realistic help-center articles
│   └── ingest.py             # Incremental & --rebuild CLI ingestion with metadata validation
├── tests/                    # Pytest unit & API test suite
├── RED_TEAM.md               # Adversarial test matrix and mitigations
├── .env.example
├── pyproject.toml
└── requirements.txt
```

---

## Quick Start (Windows PowerShell)

Use Python 3.11–3.13 for the supported ChromaDB runtime. The repository includes 30 Markdown articles; a Gemini API key is required for live chat. ChromaDB's default local embedding model remains independent of Gemini.

```powershell
# From the repository root; Python 3.13 is used if installed.
.\scripts\setup_venv.ps1 -PythonVersion "3.13.4"
.\.venv\Scripts\Activate.ps1

# Create .env only if it does not already exist, then add GEMINI_API_KEY.
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env

# Build the local ChromaDB index and run the API.
python scripts/ingest.py --rebuild
python -m uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/` to redirect to the chat UI, or use `http://127.0.0.1:8000/ui` directly. The API docs are at `/docs`; readiness is available at `/health` and `/api/health`. Upload `.md`, `.txt`, and text-based `.pdf` files using **Upload & Index** in the UI or `POST /documents` in the API. Uploads are limited to 10 MB and are stored under `data/help_articles`; source links in answers open the uploaded document. Scanned PDFs need OCR before upload. ChromaDB's default local embedding model is downloaded the first time documents are indexed (about 80 MB), so that first ingestion needs network access.

The upload endpoint is intended for a local development instance. Add authentication and restrict upload access before exposing the service to other users.

To run the test suite and the no-key, local TF-IDF evaluation:

```powershell
python -m pytest -v
python evals\run_eval.py --offline --report "$env:TEMP\chatbot-eval.md"
```

Offline mode is an evaluation path; it does not replace the configured LLM in the live `/chat` API. Missing Gemini keys are reported as HTTP 503, and Gemini API failures as HTTP 502. Invalid credentials, insufficient balance, quota limits, unavailable models, connection failures, and empty responses receive explicit error messages.

---

## Evaluation Baseline

The checked-in offline evaluation report is a historical baseline, not a claim about the live LLM path. Run the commands above to measure the current code and corpus; the report includes answer/citation accuracy, refusals, handoffs, and unsafe-output rate.

---

## Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `LLM_PROVIDER` | `gemini` | The only supported chat LLM provider. |
| `GEMINI_API_KEY` | `""` | Gemini API key for chat and input classification. |
| `GEMINI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai/` | Gemini OpenAI-compatible API base URL. |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Model used for generation and input classification. |
| `EMBEDDING_PROVIDER` | `default` | `default` (Chroma local ONNX embeddings) or optional `openai` (`text-embedding-3-small`). |
| `OPENAI_EMBEDDING_API_KEY` | `""` | Optional key used only when `EMBEDDING_PROVIDER=openai`; never used for chat. |
| `CHROMA_PERSIST_DIR` | `./data/chroma_db` | Directory for persistent ChromaDB storage. |
| `CHROMA_COLLECTION_NAME` | `help_articles` | ChromaDB collection name. |
| `ARTICLES_DIR` | `data/help_articles` | Markdown articles and uploaded documents. |
| `CHUNK_MAX_CHARS` | `1200` | Maximum characters per heading-aware chunk. |
| `CHUNK_MIN_CHARS` | `150` | Minimum characters before merging small sibling sections. |
| `CHUNK_OVERLAP_CHARS` | `120` | Overlap characters when splitting oversized sections. |
| `TOP_K_RESULTS` | `5` | Number of chunks retrieved per query. |
| `MIN_RELEVANCE_SCORE` | `0.25` | Minimum cosine similarity `[0, 1]` required to answer instead of handing off. |

---

## Sample `curl` Requests

### Health Check (`GET /health`)
```bash
curl -s http://127.0.0.1:8000/health | jq
```

### Grounded Chat (`POST /chat`)
```bash
curl -s -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "sess-123",
    "message": "How many days do I have to request a refund on an annual plan?",
    "user_context": {"plan_tier": "Growth", "locale": "en-US"}
  }' | jq
```

### Telemetry Metrics (`GET /metrics`)
```bash
curl -s http://127.0.0.1:8000/metrics | jq
```

---

## How to Explain This in an Interview

- **ChromaDB vs. `pgvector`**:
  - *Why ChromaDB here*: Zero-infrastructure local persistence (`PersistentClient`), built-in default embeddings for offline/dev testing, and fast iteration.
  - *When to switch to `pgvector`*: When you need ACID transactions alongside application tables (e.g., tenant-level RBAC joins, customer entitlements, or real-time ticket state), unified backups, or horizontal Postgres scaling. Because `app/vectorstore.py` defines `VectorStoreProtocol`, swapping in a `PgVectorStore` requires zero changes to `SupportPipeline`.
- **Latency vs. Double-Guardrail Checks**:
  - Adding an LLM input classifier + output verifier adds one extra lightweight LLM call on the happy path. To keep tail latency (`p95`) low, **deterministic regex/length checks run first in `< 1 ms`**, blocking obvious PII dumps, oversized inputs, and common injections before any LLM or embedding call is made.
  - For output checks, deterministic regex PII/secret scanning and citation-URL set membership run in `< 1 ms` against the retrieved chunk metadata—catching hallucinated URLs and accidental secret echoes without a second LLM round-trip by default, while still exposing an optional `claim_verifier` hook for high-stakes deployments.
- **Threshold Tuning (`min_relevance_score` & `top_k_results`)**:
  - `min_relevance_score` (`0.25` default) trades **coverage** against **hallucination risk**: raising it reduces unsupported answers by escalating ambiguous or out-of-domain queries to human handoff (`handoff_rate`), while lowering it increases answer rate at the risk of weakly relevant context.
  - Using `evals/run_eval.py` across the 40-case dataset (20 grounded Q&A + 20 adversarial/handoff cases) lets you tune `min_relevance_score` and `top_k_results` empirically using `answer_accuracy`, `citation_validity_rate`, and `handoff_rate` rather than guessing.
