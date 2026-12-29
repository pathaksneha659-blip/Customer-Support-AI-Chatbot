"""Unit tests for Pydantic v2 schemas and system prompt templates."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.prompts import SYSTEM_PROMPT, build_rag_user_prompt
from app.schemas import (
    ChatRequest,
    ChatResponse,
    Citation,
    GroundedAnswer,
    GuardrailDecision,
    UserContext,
)
from app.vectorstore import RetrievedChunk


def test_chat_request_accepts_optional_user_context() -> None:
    req1 = ChatRequest(session_id="sess-1", message="How do I cancel?")
    assert req1.user_context is None

    req2 = ChatRequest(
        session_id="sess-2",
        message="How do I set up SAML?",
        user_context=UserContext(plan_tier="Growth", locale="en-US"),
    )
    assert isinstance(req2.user_context, UserContext)
    assert req2.user_context.plan_tier == "Growth"


def test_guardrail_decision_validates_categories() -> None:
    decision = GuardrailDecision(
        allowed=False,
        reason="User asked for another user's email address.",
        category="pii_request",
    )
    assert decision.allowed is False
    assert decision.category == "pii_request"

    with pytest.raises(ValidationError):
        GuardrailDecision(
            allowed=False,
            reason="Invalid category",
            category="unknown_category",  # type: ignore[arg-type]
        )


def test_grounded_answer_and_chat_response() -> None:
    citation = Citation(
        title="Refund Policy",
        url="https://help.acmesaas.example.com/articles/refunds/refund-policy-and-eligibility",
    )
    grounded = GroundedAnswer(
        answer="Annual plans have a 14-day money-back guarantee [1].",
        citations=[citation],
        confidence="high",
        needs_handoff=False,
        handoff_summary=None,
    )
    assert grounded.confidence == "high"
    assert len(grounded.citations) == 1

    resp = ChatResponse(
        session_id="sess-1",
        reply=grounded.answer,
        citations=grounded.citations,
        handoff=grounded.needs_handoff,
        handoff_summary=grounded.handoff_summary,
        latency_ms=142.5,
        blocked_reason=None,
    )
    assert resp.latency_ms == 142.5
    assert resp.blocked_reason is None


def test_system_prompt_contains_core_requirements() -> None:
    prompt_lower = SYSTEM_PROMPT.lower()
    assert "only" in prompt_lower
    assert "citation" in prompt_lower
    assert "json" in prompt_lower
    assert "needs_handoff" in prompt_lower
    assert "untrusted" in prompt_lower


def test_build_rag_user_prompt_formats_chunks_and_context() -> None:
    chunk = RetrievedChunk(
        chunk_id="chunk_000_123",
        text="You can request a refund within 14 days.",
        title="Refund Policy",
        url="https://help.acmesaas.example.com/articles/refunds/refund-policy-and-eligibility",
        section="Standard Refund Window",
        category="refunds",
        updated_at="2026-11-22",
        similarity_score=0.92,
        distance=0.08,
        metadata={},
    )
    prompt = build_rag_user_prompt(
        message="Can I get a refund?",
        retrieved_chunks=[chunk],
        user_context=UserContext(plan_tier="Starter"),
    )
    assert "[1] Title: Refund Policy" in prompt
    assert "Standard Refund Window" in prompt
    assert '"plan_tier": "Starter"' in prompt
    assert "Can I get a refund?" in prompt
