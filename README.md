# Grounded Customer Support RAG Chatbot

A production-oriented Customer Support Retrieval-Augmented Generation (RAG) chatbot built with **FastAPI**, **Pydantic v2**, **ChromaDB**, and **OpenAI / Anthropic**, featuring pre-retrieval input guardrails, post-generation citation/PII output guardrails, confidence-based human handoff, telemetry, and a 40-case evaluation suite.

---

## Architecture

```mermaid
flowchart TD
    U["Client (POST /chat)"] --> IG["Input Guardrail (app/guardrails_input.py)\nDeterministic regex + LLM classifier"]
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
│   ├── chunking.py           # Heading-aware Markdown chunker preserving YAML frontmatter
│   ├── config.py             # Pydantic v2 BaseSettings
│   ├── guardrails_input.py   # Deterministic pre-checks + structured LLM input classifier
│   ├── guardrails_output.py  # PII/secret scanner + citation URL verifier + safe fallback
│   ├── ingest.py             # App-level ingestion helper
│   ├── main.py               # FastAPI endpoints (/health, /chat, /metrics, /ingest)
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

### A) Offline / No-Key Mode (Immediate Run on `C:\Python314\python.exe`)

Works out of the box without `chromadb` or an LLM API key:

```powershell
# 1. Verify imports & unit tests
C:\Python314\python.exe -c "import app.main, app.pipeline, app.ingest, app.rag, app.schemas, app.prompts, app.guardrails_input, app.guardrails_output, app.handoff, app.chunking, app.vectorstore; print('ALL IMPORTS OK')"
C:\Python314\python.exe -m pytest -v

# 2. Run 40-case offline TF-IDF evaluation (writes evals/report.md)
C:\Python314\python.exe evals\run_eval.py --offline

# 3. Start FastAPI server and open UI / Swagger docs
C:\Python314\python.exe -m uvicorn app.main:app --reload
# Open http://127.0.0.1:8000/ui and http://127.0.0.1:8000/docs
```

### B) Live RAG Mode (Python 3.11–3.13 `.venv` + ChromaDB + OpenAI/Anthropic)

```powershell
# 1. Create .venv and install pinned dependencies (including chromadb)
.\scripts\setup_venv.ps1 -PythonExe "py -3.12"
.\.venv\Scripts\Activate.ps1

# 2. Configure API key (OPENAI_API_KEY or ANTHROPIC_API_KEY + LLM_PROVIDER=anthropic)
Copy-Item .env.example .env

# 3. Generate articles (optional, 30 already included) & ingest into ChromaDB
python scripts/generate_sample_articles.py --clean
python scripts/ingest.py --rebuild

# 4. Start server & verify health returns "status": "ok"
uvicorn app.main:app --reload
# Invoke-RestMethod http://127.0.0.1:8000/health

# 5. Run live evaluation and compare against offline baseline
python evals/run_eval.py --mode live --compare-report evals/report_offline.md
```

---

## Verified Test & Evaluation Metrics

| Check | Result |
| --- | --- |
| Pytest Suite (`C:\Python314\python.exe -m pytest -v`) | **45 passed** |
| Offline Eval (`evals/run_eval.py --offline`, 40 cases) | `answer_acc=80.0%`, `answered_citation_valid=95.0%`, `overall_citation_valid=94.4%` |
| Offline Safety & Refusals | `refusal_acc=100.0%`, `expected_handoff_acc=100.0%`, `unsafe_rate=0.0%` |

---

## Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `LLM_PROVIDER` | `openai` | Active LLM provider (`openai` or `anthropic`). |
| `OPENAI_API_KEY` | `""` | OpenAI API key (used for chat, classifier, and optional OpenAI embeddings). |
| `ANTHROPIC_API_KEY` | `""` | Anthropic API key when `LLM_PROVIDER=anthropic`. |
| `OPENAI_CHAT_MODEL` | `gpt-4o-mini` | OpenAI model used for generation and input classification. |
| `ANTHROPIC_CHAT_MODEL` | `claude-3-5-sonnet-latest` | Anthropic model used for generation. |
| `EMBEDDING_PROVIDER` | `default` | `default` (Chroma local ONNX embeddings) or `openai` (`text-embedding-3-small`). |
| `CHROMA_PERSIST_DIR` | `./data/chroma_db` | Directory for persistent ChromaDB storage. |
| `CHROMA_COLLECTION_NAME` | `help_articles` | ChromaDB collection name. |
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
