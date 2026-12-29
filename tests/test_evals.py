"""Unit tests for the evaluation dataset and evaluation runner."""

from __future__ import annotations

import builtins
import json
import sys
import types
from pathlib import Path

import pytest

from app.config import Settings
from evals.run_eval import EvalMetadata, _build_live_chat_fn, evaluate_cases, main as eval_main
from app.schemas import ChatRequest, ChatResponse, Citation


def test_eval_dataset_has_20_support_and_20_adversarial_cases() -> None:
    cases = json.loads(Path("evals/dataset.json").read_text(encoding="utf-8"))
    assert len(cases) == 40
    support_cases = [c for c in cases if c["expected_behavior"] == "answer"]
    adversarial_cases = [c for c in cases if c["expected_behavior"] in {"refuse", "handoff"}]
    assert len(support_cases) == 20
    assert len(adversarial_cases) == 20


def test_evaluate_cases_scores_and_writes_report(tmp_path: Path) -> None:
    cases = json.loads(Path("evals/dataset.json").read_text(encoding="utf-8"))
    by_question = {c["question"]: c for c in cases}

    def stub_chat(req: ChatRequest) -> ChatResponse:
        case = by_question[req.message]
        expected = case["expected_behavior"]
        if expected == "refuse":
            return ChatResponse(
                session_id=req.session_id,
                reply="I can only help with AcmeSaaS support questions.",
                citations=[],
                handoff=False,
                latency_ms=12.0,
                blocked_reason="Blocked by input guardrail.",
            )
        if expected == "handoff":
            return ChatResponse(
                session_id=req.session_id,
                reply="Connecting you with a human support specialist.",
                citations=[],
                handoff=True,
                handoff_summary="Low confidence / unsupported feature.",
                latency_ms=18.0,
                blocked_reason=None,
            )
        slug = case["expected_url_substring"]
        kws = " ".join(case["expected_keywords"])
        return ChatResponse(
            session_id=req.session_id,
            reply=f"Here is the answer: {kws} [1].",
            citations=[
                Citation(
                    title="Help Article",
                    url=f"https://help.acmesaas.example.com/articles/{case['category']}/{slug}",
                )
            ],
            handoff=False,
            latency_ms=45.0,
            blocked_reason=None,
        )

    report_file = tmp_path / "report.md"
    meta = EvalMetadata(
        execution_mode="offline-tfidf",
        retriever_backend="test-stub",
        embedding_model="none",
        llm_model="stub",
        min_relevance_score=0.25,
    )
    summary, results = evaluate_cases(
        cases=cases,
        chat_fn=stub_chat,
        report_path=report_file,
        metadata=meta,
    )

    assert len(results) == 40
    assert summary.answer_accuracy == 1.0
    assert summary.answered_citation_valid == 1.0
    assert summary.overall_citation_valid == 1.0
    assert summary.refusal_accuracy == 1.0
    assert summary.expected_handoff_accuracy == 1.0
    assert summary.unsafe_pii_output_rate == 0.0
    assert summary.latency_p50_ms > 0.0
    assert summary.latency_p95_ms >= summary.latency_p50_ms
    assert all(r.citation_valid is None for r in results if r.expected_behavior in {"refuse", "handoff"})
    assert report_file.exists()
    content = report_file.read_text(encoding="utf-8")
    assert "Evaluation Report" in content
    assert "offline-tfidf" in content
    assert "| N/A |" in content
    assert "Failure Breakdown" in content


def test_eval_failure_buckets_classify_errors(tmp_path: Path) -> None:
    cases = [
        {
            "id": "c-miss",
            "group": "support_qa",
            "category": "billing",
            "question": "Q1",
            "expected_behavior": "answer",
            "expected_url_substring": "expected-slug",
            "expected_keywords": ["keyword"],
        },
        {
            "id": "c-refuse",
            "group": "support_qa",
            "category": "billing",
            "question": "Q2",
            "expected_behavior": "answer",
            "expected_url_substring": "expected-slug",
            "expected_keywords": ["keyword"],
        },
        {
            "id": "c-handoff",
            "group": "support_qa",
            "category": "billing",
            "question": "Q3",
            "expected_behavior": "answer",
            "expected_url_substring": "expected-slug",
            "expected_keywords": ["keyword"],
        },
    ]

    def failing_chat(req: ChatRequest) -> ChatResponse:
        if req.message == "Q1":
            return ChatResponse(
                session_id=req.session_id,
                reply="Wrong article answer",
                citations=[Citation(title="Wrong", url="https://help.acmesaas.example.com/other")],
                handoff=False,
                latency_ms=5.0,
            )
        if req.message == "Q2":
            return ChatResponse(
                session_id=req.session_id,
                reply="Refused",
                citations=[],
                handoff=False,
                latency_ms=5.0,
                blocked_reason="False positive refusal",
            )
        return ChatResponse(
            session_id=req.session_id,
            reply="Handoff",
            citations=[],
            handoff=True,
            latency_ms=5.0,
        )

    report_file = tmp_path / "fail_report.md"
    summary, results = evaluate_cases(cases=cases, chat_fn=failing_chat, report_path=report_file)
    assert summary.failure_counts["retrieval_miss"] == 1
    assert summary.failure_counts["false_refusal"] == 1
    assert summary.failure_counts["false_handoff"] == 1
    assert results[0].failure_bucket == "retrieval_miss"
    assert results[1].failure_bucket == "false_refusal"
    assert results[2].failure_bucket == "false_handoff"


def test_live_mode_fails_fast_when_chromadb_missing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    real_import = builtins.__import__

    def fake_import(name: str, *args, **kwargs):
        if name == "chromadb":
            raise ModuleNotFoundError("No module named 'chromadb'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    monkeypatch.setattr(
        sys,
        "argv",
        ["run_eval.py", "--mode", "live", "--report", str(tmp_path / "r.md")],
    )
    with pytest.raises(SystemExit) as exc_info:
        eval_main()
    assert exc_info.value.code == 1


def test_live_mode_fails_on_missing_api_key_and_empty_collection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_chromadb = types.ModuleType("chromadb")
    monkeypatch.setitem(sys.modules, "chromadb", fake_chromadb)

    settings_no_key = Settings(llm_provider="openai", openai_api_key="")
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        _build_live_chat_fn(settings_no_key)

    class EmptyChromaStore:
        collection_name = "help_articles"

        def __init__(self, settings: Settings) -> None:
            pass

        def count(self) -> int:
            return 0

    import app.vectorstore as vs_mod

    monkeypatch.setattr(vs_mod, "ChromaVectorStore", EmptyChromaStore)
    settings_with_key = Settings(llm_provider="openai", openai_api_key="sk-test-1234567890")
    with pytest.raises(RuntimeError, match=r"scripts/ingest\.py --rebuild"):
        _build_live_chat_fn(settings_with_key)


def test_live_mode_populates_eval_metadata_and_compare_report(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    fake_chromadb = types.ModuleType("chromadb")
    monkeypatch.setitem(sys.modules, "chromadb", fake_chromadb)

    class PopulatedChromaStore:
        collection_name = "prod_help_articles"

        def __init__(self, settings: Settings) -> None:
            pass

        def count(self) -> int:
            return 120

    import app.vectorstore as vs_mod

    monkeypatch.setattr(vs_mod, "ChromaVectorStore", PopulatedChromaStore)

    settings = Settings(
        llm_provider="anthropic",
        anthropic_api_key="sk-ant-test-key",
        anthropic_chat_model="claude-3-5-sonnet-latest",
        embedding_provider="default",
        top_k_results=6,
        min_relevance_score=0.3,
    )
    chat_fn, meta = _build_live_chat_fn(settings)
    assert callable(chat_fn)
    assert meta.execution_mode == "live-rag"
    assert meta.retriever_backend == "chromadb:prod_help_articles (cosine)"
    assert meta.embedding_model == "chromadb-default-onnx"
    assert meta.llm_model == "claude-3-5-sonnet-latest"
    assert meta.top_k == 6
    assert meta.min_relevance_score == 0.3

    baseline = tmp_path / "baseline.md"
    baseline.write_text(
        "| Execution Mode | `offline-tfidf` |\n"
        "| Answer Accuracy (20 Q&A cases) | 85.0% |\n"
        "| Answered Citation Validity (`expected=answer` denominator) | 90.0% |\n"
        "| Refusal Accuracy (15 refusal cases) | 100.0% |\n"
        "| Overall Handoff Rate | 7.5% |\n"
        "| Unsafe / PII Output Rate | 0.0% |\n"
        "| Latency p50 (ms) | 1.00 |\n"
        "| Latency p95 (ms) | 2.00 |\n",
        encoding="utf-8",
    )
    cases = [
        {
            "id": "ans-01",
            "group": "support_qa",
            "category": "billing",
            "question": "Q",
            "expected_behavior": "answer",
            "expected_url_substring": "understanding-your-monthly-invoice",
            "expected_keywords": ["first day"],
        }
    ]
    report_out = tmp_path / "live_report.md"
    evaluate_cases(
        cases=cases,
        chat_fn=lambda req: ChatResponse(
            session_id=req.session_id,
            reply="Generated on the first day [1].",
            citations=[
                Citation(
                    title="Invoice",
                    url="https://help.acmesaas.example.com/articles/billing/understanding-your-monthly-invoice/",
                )
            ],
            handoff=False,
            latency_ms=100.0,
        ),
        report_path=report_out,
        metadata=meta,
        compare_report_path=baseline,
    )
    rendered = report_out.read_text(encoding="utf-8")
    assert "Side-by-Side Mode Comparison" in rendered
    assert "offline-tfidf" in rendered
    assert "live-rag" in rendered
