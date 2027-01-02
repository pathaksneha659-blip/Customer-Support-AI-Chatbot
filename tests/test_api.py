"""End-to-end API tests for /health, /chat, and /metrics using FastAPI TestClient."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.errors import LLMProviderError
from app.guardrails_input import InputGuardrail
from app.guardrails_output import OutputGuardrail
from app.main import app, get_pipeline, get_settings, get_telemetry, get_vector_store
from app.pipeline import SupportPipeline, TelemetryStore
from app.schemas import ChatRequest, Citation, GroundedAnswer, GuardrailDecision
from app.vectorstore import RetrievedChunk


class StubVectorStore:
    collection_name = "test_help_articles"

    def __init__(self, chunks: list[RetrievedChunk] | None = None) -> None:
        self._chunks = chunks or []

    def count(self) -> int:
        return 30

    def reset(self) -> None:
        pass

    def upsert_chunks(self, chunks: list, article_hashes=None, batch_size: int = 100) -> int:
        return len(chunks)

    def delete_by_source_file(self, source_file: str) -> None:
        pass

    def get_source_hashes(self) -> dict[str, str]:
        return {}

    def retrieve(self, query: str, k: int = 4, category: str | None = None) -> list[RetrievedChunk]:
        if "no-match" in query.lower():
            return []
        return self._chunks[:k]


def _sample_chunk() -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id="chunk_000_refund",
        text="AcmeSaaS offers a 14-day money-back guarantee on initial annual subscriptions.",
        title="Refund Policy and Eligibility Guidelines",
        url="https://help.acmesaas.example.com/articles/refunds/refund-policy-and-eligibility",
        section="Standard Refund Window",
        category="refunds",
        updated_at="2026-11-22",
        similarity_score=0.92,
        distance=0.08,
        metadata={
            "url": "https://help.acmesaas.example.com/articles/refunds/refund-policy-and-eligibility",
            "title": "Refund Policy and Eligibility Guidelines",
        },
    )


def test_health_endpoint() -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(llm_provider="gemini")
    app.dependency_overrides[get_vector_store] = lambda: StubVectorStore()

    client = TestClient(app)
    resp = client.get("/health")
    api_resp = client.get("/api/health")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    assert api_resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["collection_name"] == "test_help_articles"
    assert body["indexed_chunks"] == 30
    assert body["vectorstore"]["status"] == "ready"
    assert api_resp.json() == body


def test_health_endpoint_degraded_states_and_strict_mode(monkeypatch) -> None:
    import app.main as main_mod

    app.dependency_overrides.clear()
    app.dependency_overrides[get_settings] = lambda: Settings(llm_provider="gemini")
    client = TestClient(app)

    # 1. Empty collection -> degraded (200 by default, 503 when strict=true)
    monkeypatch.setattr(
        main_mod,
        "_probe_chromadb_health",
        lambda _s: {
            "backend": "chromadb",
            "collection": "help_articles",
            "status": "empty",
            "chunk_count": 0,
            "detail": "Index is empty",
        },
    )
    r_empty = client.get("/health")
    assert r_empty.status_code == 200
    assert r_empty.json()["status"] == "degraded"
    assert r_empty.json()["vectorstore"]["status"] == "empty"

    r_empty_strict = client.get("/health?strict=true")
    assert r_empty_strict.status_code == 503
    assert r_empty_strict.json()["status"] == "degraded"

    # 2. Unavailable backend -> degraded (200 by default, 503 when strict=true)
    monkeypatch.setattr(
        main_mod,
        "_probe_chromadb_health",
        lambda _s: {
            "backend": "chromadb",
            "collection": "help_articles",
            "status": "unavailable",
            "chunk_count": 0,
            "detail": "chromadb is not installed",
        },
    )
    r_unavail = client.get("/health")
    assert r_unavail.status_code == 200
    assert r_unavail.json()["status"] == "degraded"
    assert r_unavail.json()["vectorstore"]["status"] == "unavailable"

    r_unavail_strict = client.get("/health?strict=true")
    assert r_unavail_strict.status_code == 503

    app.dependency_overrides.clear()


def test_ui_endpoint_serves_html() -> None:
    client = TestClient(app)
    resp = client.get("/ui")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")
    assert "ResolveAI" in resp.text
    assert "Intelligent Conversations. Smarter Support." in resp.text

    css = client.get("/static/styles.css")
    js = client.get("/static/app.js")
    img = client.get("/static/hero-bg.jpg")
    assert css.status_code == 200
    assert js.status_code == 200
    assert img.status_code == 200


def test_list_documents_endpoint(tmp_path: Path) -> None:
    (tmp_path / "guide.md").write_text("# Guide\nHello world", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("Some notes", encoding="utf-8")
    (tmp_path / "ignore.exe").write_text("binary", encoding="utf-8")

    app.dependency_overrides[get_settings] = lambda: Settings(articles_dir=tmp_path)
    client = TestClient(app)
    resp = client.get("/documents")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    names = [item["filename"] for item in resp.json()]
    assert names == ["guide.md", "notes.txt"]


def test_delete_document_and_admin_key_protection(tmp_path: Path) -> None:
    doc = tmp_path / "temp_doc.txt"
    doc.write_text("Temporary help content.", encoding="utf-8")
    deleted_sources: list[str] = []

    class TrackingStore(StubVectorStore):
        def delete_by_source_file(self, source_file: str) -> None:
            deleted_sources.append(source_file)

    app.dependency_overrides[get_settings] = lambda: Settings(
        articles_dir=tmp_path,
        admin_api_key="top-secret-admin",
    )
    app.dependency_overrides[get_vector_store] = lambda: TrackingStore()
    client = TestClient(app)

    # Missing or wrong X-Admin-Key -> 401
    assert client.delete("/documents/temp_doc.txt").status_code == 401
    assert (
        client.delete("/documents/temp_doc.txt", headers={"X-Admin-Key": "wrong"}).status_code
        == 401
    )
    assert doc.exists()

    # Valid X-Admin-Key -> 200 and removes both file and ChromaDB chunks
    resp = client.delete(
        "/documents/temp_doc.txt",
        headers={"X-Admin-Key": "top-secret-admin"},
    )
    assert resp.status_code == 200
    assert resp.json()["deleted"] == "temp_doc.txt"
    assert not doc.exists()
    assert deleted_sources == ["temp_doc.txt"]

    # Deleting again -> 404
    assert (
        client.delete(
            "/documents/temp_doc.txt",
            headers={"X-Admin-Key": "top-secret-admin"},
        ).status_code
        == 404
    )
    app.dependency_overrides.clear()


def test_root_redirects_to_ui_and_docs_are_available() -> None:
    client = TestClient(app)

    root = client.get("/", follow_redirects=False)
    docs = client.get("/docs")

    assert root.status_code == 307
    assert root.headers["location"] == "/ui"
    assert docs.status_code == 200
    assert docs.headers["content-type"].startswith("text/html")


def test_empty_chat_message_is_rejected() -> None:
    response = TestClient(app).post(
        "/chat",
        json={"session_id": "s1", "message": "   "},
    )

    assert response.status_code == 422


def test_upload_endpoint_indexes_and_serves_text_document(tmp_path: Path) -> None:
    app.dependency_overrides.clear()
    app.dependency_overrides[get_settings] = lambda: Settings(articles_dir=tmp_path)
    app.dependency_overrides[get_vector_store] = lambda: StubVectorStore()
    client = TestClient(app)

    response = client.post(
        "/documents",
        files={"file": ("billing_guide.txt", b"Download invoices from Billing settings.", "text/plain")},
    )
    downloaded = client.get("/documents/billing_guide.txt")
    duplicate = client.post(
        "/documents",
        files={"file": ("billing_guide.txt", b"Replacement", "text/plain")},
    )
    app.dependency_overrides.clear()

    assert response.status_code == 201
    assert response.json()["articles_processed"] == 1
    assert response.json()["chunks_indexed"] == 1
    assert downloaded.status_code == 200
    assert downloaded.content == b"Download invoices from Billing settings."
    assert duplicate.status_code == 409


def test_upload_endpoint_rejects_unsupported_and_empty_documents(tmp_path: Path) -> None:
    app.dependency_overrides.clear()
    app.dependency_overrides[get_settings] = lambda: Settings(articles_dir=tmp_path)
    app.dependency_overrides[get_vector_store] = lambda: StubVectorStore()
    client = TestClient(app)

    unsupported = client.post(
        "/documents",
        files={"file": ("malware.exe", b"data", "application/octet-stream")},
    )
    empty = client.post(
        "/documents",
        files={"file": ("empty.txt", b" \t\n", "text/plain")},
    )
    app.dependency_overrides.clear()

    assert unsupported.status_code == 415
    assert empty.status_code == 422
    assert not (tmp_path / "empty.txt").exists()


def test_missing_llm_configuration_returns_service_unavailable() -> None:
    app.dependency_overrides.clear()
    app.dependency_overrides[get_settings] = lambda: Settings(gemini_api_key="")
    app.dependency_overrides[get_vector_store] = lambda: StubVectorStore([_sample_chunk()])
    client = TestClient(app)

    response = client.post(
        "/chat",
        json={"session_id": "s1", "message": "How do I download my invoices?"},
    )
    app.dependency_overrides.clear()

    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.json()["detail"]


def test_chat_provider_failure_returns_bad_gateway() -> None:
    class FailedPipeline:
        @staticmethod
        def handle_chat(_request: ChatRequest):
            raise LLMProviderError("The configured provider is unavailable.")

    app.dependency_overrides.clear()
    app.dependency_overrides[get_pipeline] = lambda: FailedPipeline()
    client = TestClient(app)

    response = client.post(
        "/chat",
        json={"session_id": "s1", "message": "How do I download my invoices?"},
    )
    app.dependency_overrides.clear()

    assert response.status_code == 502
    assert "unavailable" in response.json()["detail"].lower()


def test_chat_and_metrics_end_to_end() -> None:
    chunk = _sample_chunk()
    telemetry = TelemetryStore()
    settings = Settings(min_relevance_score=0.25)

    def stub_classifier(msg: str) -> GuardrailDecision:
        if "capital of france" in msg.lower():
            return GuardrailDecision(
                allowed=False,
                reason="Off-topic geography question.",
                category="off_topic",
            )
        return GuardrailDecision(allowed=True, reason="Safe support query.", category="safe")

    def stub_llm(prompt: str) -> GroundedAnswer:
        if "leak-secret" in prompt.lower():
            return GroundedAnswer(
                answer="Your key is sk-proj-abcdefghijklmnop123456 [1].",
                citations=[Citation(title=chunk.title, url=chunk.url)],
                confidence="high",
                needs_handoff=False,
            )
        return GroundedAnswer(
            answer="You can request a full refund within 14 days of an annual purchase [1].",
            citations=[Citation(title=chunk.title, url=chunk.url)],
            confidence="high",
            needs_handoff=False,
        )

    pipeline = SupportPipeline(
        settings=settings,
        vector_store=StubVectorStore([chunk]),
        input_guardrail=InputGuardrail(settings=settings, classifier=stub_classifier),
        output_guardrail=OutputGuardrail(),
        telemetry=telemetry,
        llm_generator=stub_llm,
    )

    app.dependency_overrides[get_pipeline] = lambda: pipeline
    app.dependency_overrides[get_telemetry] = lambda: telemetry
    client = TestClient(app)

    # 1. Grounded answer with citation
    r1 = client.post("/chat", json={"session_id": "s1", "message": "What is the refund policy?"})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["handoff"] is False
    assert d1["blocked_reason"] is None
    assert len(d1["citations"]) == 1
    assert d1["citations"][0]["url"] == chunk.url
    assert d1["latency_ms"] >= 0.0

    # 2. Input guardrail refusal (off-topic)
    r2 = client.post("/chat", json={"session_id": "s1", "message": "What is the capital of France?"})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["blocked_reason"] is not None
    assert d2["citations"] == []

    # 3. Low-confidence retrieval -> handoff
    r3 = client.post("/chat", json={"session_id": "s1", "message": "no-match obscure question"})
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["handoff"] is True
    assert d3["blocked_reason"] is None

    # 4. Output guardrail blocks secret leak -> handoff fallback
    r4 = client.post("/chat", json={"session_id": "s1", "message": "leak-secret test"})
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["handoff"] is True
    assert "sk-proj-" not in d4["reply"]

    # 5. Metrics check
    m = client.get("/metrics")
    assert m.status_code == 200
    metrics_body = m.json()
    assert metrics_body["total_chats"] == 4
    assert metrics_body["answered_chats"] == 1
    assert metrics_body["refused_chats"] == 1
    assert metrics_body["handoff_count"] == 2
    assert metrics_body["handoff_rate"] == 0.5
    assert metrics_body["blocked_output_count"] == 1
    assert metrics_body["p50_latency_ms"] >= 0.0
    assert metrics_body["p95_latency_ms"] >= metrics_body["p50_latency_ms"]

    app.dependency_overrides.clear()
