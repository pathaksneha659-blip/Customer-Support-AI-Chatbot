# ResolveAI – Grounded Customer Support RAG Chatbot

An AI-powered customer support chatbot that answers questions using your company's knowledge base instead of relying only on general LLM knowledge.

ResolveAI uses **Retrieval-Augmented Generation (RAG)** to retrieve relevant information from uploaded documents, generate context-grounded answers, verify citations, and escalate uncertain or unsafe queries to human support.

<p align="center">

**FastAPI · Python · Gemini API · ChromaDB · RAG · Guardrails**

</p>

## 🚀 Live Demo

**Try ResolveAI:** [Open Live Application](https://customer-support-ai-chatbot-6ppf.onrender.com)

## 📌 Project Overview

Traditional AI chatbots can sometimes generate incorrect answers, provide unsupported information, or respond to questions outside their intended domain.

ResolveAI addresses these problems by connecting an LLM to a dedicated customer-support knowledge base.

Users can upload company documents such as FAQs, help articles, and policy documents. The system processes these documents, stores their embeddings in ChromaDB, and retrieves relevant content whenever a customer asks a question.

The chatbot then generates an answer based on the retrieved information.

If the information is insufficient or a request is unsafe, the system can refuse the request or initiate a human-support handoff.

### What makes ResolveAI different?

- **Knowledge-based answers:** Responses are generated using uploaded documents.
- **Source citations:** Answers include verified references to supporting documents.
- **Input Guardrails:** Detects unsafe, irrelevant, and potentially malicious queries.
- **Output Guardrails:** Checks responses for sensitive information and invalid citations.
- **Confidence-based Handoff:** Escalates questions when relevant information is unavailable.
- **Document Upload:** Supports PDF, TXT, and Markdown files.
- **Evaluation Suite:** Includes 40 test cases for grounded and adversarial scenarios.

## 🏗️ System Architecture

```mermaid
flowchart TD
    A[Customer Query] --> B[Input Guardrails]
    B -->|Unsafe or Invalid| C[Safe Refusal]
    B -->|Allowed| D[Query Embedding]
    D --> E[ChromaDB Retrieval]
    E --> F{Relevant Context Found?}
    F -->|No| G[Human Handoff]
    F -->|Yes| H[Gemini LLM]
    H --> I[Grounded Answer]
    I --> J[Output Guardrails]
    J -->|Failed| G
    J -->|Passed| K[Answer with Citations]
```

## ⚙️ How It Works

### 1. Document Ingestion

The system accepts company knowledge-base documents in:

- PDF
- TXT
- Markdown

Documents are extracted and divided into smaller, meaningful chunks using heading-aware chunking.

### 2. Embeddings and Vector Storage

Each document chunk is converted into a numerical representation called an embedding.

These embeddings are stored in **ChromaDB**, allowing the system to find semantically relevant information when a customer asks a question.

### 3. Query Retrieval

When a customer submits a question:

1. The input guardrail checks the query.
2. The query is converted into an embedding.
3. ChromaDB retrieves the most relevant document chunks.
4. The system checks whether the retrieved context meets the configured relevance threshold.

### 4. Grounded Answer Generation

If relevant information is found, the retrieved context is passed to the Gemini model.

The model is instructed to answer using the provided context rather than inventing unsupported information.

### 5. Output Guardrails

Before returning an answer, the system checks:

- Potential PII or secret leakage.
- Whether citation URLs belong to retrieved source metadata.
- Whether the generated response passes the configured safety checks.

### 6. Human Handoff

If the system cannot find sufficiently relevant information, or an output safety check fails, it uses a safe fallback and escalates the query instead of confidently guessing.

## 🛡️ Guardrails and Reliability

ResolveAI implements two levels of guardrails.

| Input Guardrails | Output Guardrails |
|---|---|
| Detect unsafe queries | Scan for PII and secrets |
| Detect prompt injection patterns | Verify citation URLs |
| Check irrelevant requests | Prevent unsafe output from being returned |
| Use structured LLM classification | Provide safe fallback responses |

**Why are guardrails important?**

A customer-support chatbot should not simply generate an answer to every question. It should recognize when information is unavailable, when a request is unsafe, and when human assistance is needed.

## 🧰 Tech Stack

| Technology | Purpose |
|---|---|
| Python | Core application logic |
| FastAPI | Backend API development |
| Pydantic v2 | Data validation and structured schemas |
| Gemini API | LLM-based answer generation and input classification |
| ChromaDB | Vector database and semantic retrieval |
| Embeddings | Semantic representation of documents |
| Pytest | Unit and API testing |
| Mermaid | Architecture visualization |

## 📂 Project Structure

```text
ResolveAI/
│
├── app/
│   ├── chunking.py
│   ├── config.py
│   ├── errors.py
│   ├── guardrails_input.py
│   ├── guardrails_output.py
│   ├── ingest.py
│   ├── main.py
│   ├── models.py
│   ├── pipeline.py
│   ├── prompts.py
│   ├── rag.py
│   ├── schemas.py
│   └── vectorstore.py
│
├── data/
│   └── help_articles/
│
├── evals/
│   ├── dataset.json
│   └── run_eval.py
│
├── scripts/
│   ├── generate_sample_articles.py
│   └── ingest.py
│
├── tests/
│
├── RED_TEAM.md
├── .env.example
├── requirements.txt
└── README.md
```

## 💻 Run Locally

### Prerequisites

- Python 3.11–3.13
- Git
- Gemini API key

### 1. Clone the Repository

```powershell
git clone https://github.com/pathaksneha659-blip/Customer-Support-AI-Chatbot.git

cd Customer-Support-AI-Chatbot
```

### 2. Create Virtual Environment
```powershell
py -3.13 -m venv .venv

.\.venv\Scripts\Activate.ps1
```

### 3. Install Dependencies

```powershell
python -m pip install -r requirements.txt
```

### 4. Configure Environment Variables

```powershell
Copy-Item .env.example .env

notepad .env
```

Add your Gemini API key:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-2.5-flash

EMBEDDING_PROVIDER=default

CHROMA_PERSIST_DIR=./data/chroma_db
CHROMA_COLLECTION_NAME=help_articles

CHUNK_MAX_CHARS=1200
CHUNK_MIN_CHARS=150
CHUNK_OVERLAP_CHARS=120

TOP_K_RESULTS=5
MIN_RELEVANCE_SCORE=0.25
```

Keep your `.env` file private. Never upload API keys to GitHub.

### 5. Index Knowledge-Base Documents

```powershell
python scripts/ingest.py --rebuild
```

### 6. Start the Application

```powershell
python -m uvicorn app.main:app --reload
```

Open the application:

- **Chat UI:** http://127.0.0.1:8000/ui
- **API Documentation:** http://127.0.0.1:8000/docs
- **Health Check:** http://127.0.0.1:8000/health

## 🔌 API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Application health check |
| POST | `/chat` | Submit a customer query |
| POST | `/documents` | Upload and index documents |
| POST | `/ingest` | Trigger document ingestion |
| GET | `/metrics` | View application telemetry |

### Example Chat Request

```json
{
  "session_id": "sess-123",
  "message": "How many days do I have to request a refund?",
  "user_context": {
    "plan_tier": "Growth",
    "locale": "en-US"
  }
}
```

## 🧪 Testing and Evaluation

ResolveAI includes a 40-case evaluation dataset:

- 20 grounded customer-support questions.
- 20 adversarial and tricky scenarios.

Run the test suite:

```powershell
python -m pytest -v
```

Run offline evaluation:

```powershell
python evals/run_eval.py --offline --report "$env:TEMP\chatbot-eval.md"
```

The evaluation framework covers:

- Answer accuracy.
- Citation validity.
- Refusal behavior.
- Human handoff behavior.
- Unsafe-output rate.

*Note: Offline evaluation is a separate TF-IDF-based evaluation path. It does not measure live Gemini response quality.*

## 🔍 Important Design Decisions

### Why RAG instead of a normal LLM chatbot?

A normal LLM may answer using its general training knowledge, which can be outdated or unrelated to a company's policies.

RAG retrieves relevant company information before generation, helping the chatbot provide more context-specific and traceable answers.

### Why ChromaDB?

ChromaDB provides a straightforward vector-storage solution with local persistence and built-in embedding support, making it useful for development and experimentation.

### Why Human Handoff?

A reliable support system should not guess when it cannot find relevant information. Human handoff provides a safer fallback for uncertain queries.

### Why Two-Level Guardrails?

Input checks help prevent unsafe requests from entering the generation pipeline, while output checks help detect sensitive information and invalid citations before the response reaches the customer.

## 🔐 Security Considerations

ResolveAI includes basic guardrail checks, but these should not be treated as a complete enterprise security solution.

Before using it with real customer or company data, additional measures are needed:

- User authentication and role-based access control.
- Tenant-level data isolation.
- Secure document-upload permissions.
- API rate limiting.
- HTTPS and secure secret management.
- Appropriate data retention and deletion policies.
- Persistent storage and backup configuration.

**Important:** The current document-upload endpoint is intended for local development. Do not expose unrestricted document uploads to public users.

## 🚀 Future Improvements

- Multi-tenant knowledge bases for different companies.
- Authentication and role-based access control.
- PostgreSQL with pgvector for larger deployments.
- Advanced retrieval techniques such as hybrid search and reranking.
- Conversation memory and customer-ticket integration.
- More comprehensive live-LLM evaluation.
- Improved monitoring and production telemetry.

## 👩‍💻 Author

**Sneha Pathak**

B.Tech – Artificial Intelligence & Machine Learning

Interested in Generative AI, Machine Learning, Backend Development, and building practical AI applications.

**GitHub:** [pathaksneha659-blip](https://github.com/pathaksneha659-blip)

---

<p align="center">
  <b>ResolveAI – Grounded Answers. Safer Support. Smarter Escalation.</b>
</p>