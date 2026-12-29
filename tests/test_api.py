"""End-to-end API tests for /health, /chat, and /metrics using FastAPI TestClient."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.guardrails_input import InputGuardrail
from app.guardrails_output import OutputGuardrail
from app.main import app, get_pipeline, get_settings, get_telemetry, get_vector_store
from app.pipeline import SupportPipeline, TelemetryStore
from app.schemas import Citation, GroundedAnswer, GuardrailDecision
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
    app.dependency_overrides[get_settings] = lambda: Settings(llm_provider="openai")
    app.dependency_overrides[get_vector_store] = lambda: StubVectorStore()

    client = TestClient(app)
    resp = client.get("/health")
    app.dependency_overrides.clear()

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["collection_name"] == "test_help_articles"
    assert body["indexed_chunks"] == 30
    assert body["vectorstore"]["status"] == "ready"


def test_health_endpoint_degraded_states_and_strict_mode(monkeypatch) -> None:
    import app.main as main_mod

    app.dependency_overrides.clear()
    app.dependency_overrides[get_settings] = lambda: Settings(llm_provider="openai")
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
    assert "AcmeSaaS Customer Support RAG" in resp.text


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
