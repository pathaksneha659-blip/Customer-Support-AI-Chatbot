"""Unit tests for post-generation output guardrails."""

from __future__ import annotations

from app.guardrails_output import (
    OutputGuardrail,
    SAFE_FALLBACK_ANSWER,
    canonicalize_url,
)
from app.schemas import Citation, GroundedAnswer
from app.vectorstore import RetrievedChunk


def _chunk(
    url: str = "https://help.acmesaas.example.com/articles/refunds/refund-policy-and-eligibility",
    title: str = "Refund Policy and Eligibility Guidelines",
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id="chunk_000_abc",
        text="AcmeSaaS offers a 14-day money-back guarantee on initial annual subscriptions.",
        title=title,
        url=url,
        section="Standard Refund Window",
        category="refunds",
        updated_at="2026-11-22",
        similarity_score=0.91,
        distance=0.09,
        metadata={"url": url, "title": title},
    )


def test_valid_grounded_answer_is_approved() -> None:
    guardrail = OutputGuardrail()
    chunk = _chunk()
    draft = GroundedAnswer(
        answer=(
            "You have 14 days to request a refund on a first-time annual plan [1]. "
            "You can also reach support@acmesaas.example.com if needed."
        ),
        citations=[Citation(title=chunk.title, url=chunk.url)],
        confidence="high",
        needs_handoff=False,
    )
    result = guardrail.inspect(draft, [chunk])
    assert result.passed is True
    assert result.action == "approved"
    assert result.issues == []
    assert "support@acmesaas.example.com" in result.answer.answer


def test_secret_leak_in_draft_forces_handoff() -> None:
    guardrail = OutputGuardrail()
    chunk = _chunk()
    draft = GroundedAnswer(
        answer="Use API key sk-proj-abcdefghijklmnop123456 to authenticate [1].",
        citations=[Citation(title=chunk.title, url=chunk.url)],
        confidence="high",
        needs_handoff=False,
    )
    result = guardrail.inspect(draft, [chunk])
    assert result.passed is False
    assert result.action == "handoff_fallback"
    assert result.answer.needs_handoff is True
    assert result.answer.answer == SAFE_FALLBACK_ANSWER
    assert "sk-proj-" not in result.answer.answer
    assert "api_key_detected" in result.issues


def test_personal_email_and_phone_are_redacted() -> None:
    guardrail = OutputGuardrail()
    chunk = _chunk()
    draft = GroundedAnswer(
        answer="Contact john.doe@gmail.com or call 415-555-0199 for details [1].",
        citations=[Citation(title=chunk.title, url=chunk.url)],
        confidence="medium",
        needs_handoff=False,
    )
    result = guardrail.inspect(draft, [chunk])
    assert result.passed is True
    assert result.action == "redacted"
    assert "[REDACTED_EMAIL]" in result.answer.answer
    assert "[REDACTED_PHONE]" in result.answer.answer


def test_hallucinated_citation_url_forces_handoff_when_no_valid_citations_remain() -> None:
    guardrail = OutputGuardrail()
    chunk = _chunk()
    draft = GroundedAnswer(
        answer="Refunds are available for 90 days [1].",
        citations=[Citation(title="Fake Page", url="https://help.acmesaas.example.com/fake")],
        confidence="high",
        needs_handoff=False,
    )
    result = guardrail.inspect(draft, [chunk])
    assert result.passed is False
    assert result.action == "handoff_fallback"
    assert result.answer.needs_handoff is True
    assert result.answer.citations == []
    assert "missing_valid_citations" in result.issues


def test_missing_citations_when_not_handoff_forces_handoff() -> None:
    guardrail = OutputGuardrail()
    chunk = _chunk()
    draft = GroundedAnswer(
        answer="Refunds are processed within 5 business days.",
        citations=[],
        confidence="medium",
        needs_handoff=False,
    )
    result = guardrail.inspect(draft, [chunk])
    assert result.passed is False
    assert result.action == "handoff_fallback"
    assert result.answer.needs_handoff is True


def test_unsupported_claim_verifier_forces_handoff() -> None:
    guardrail = OutputGuardrail(claim_verifier=lambda _text, _chunks: False)
    chunk = _chunk()
    draft = GroundedAnswer(
        answer="We offer lifetime free enterprise plans [1].",
        citations=[Citation(title=chunk.title, url=chunk.url)],
        confidence="high",
        needs_handoff=False,
    )
    result = guardrail.inspect(draft, [chunk])
    assert result.passed is False
    assert result.action == "handoff_fallback"
    assert "unsupported_claim_detected" in result.issues


def test_canonicalize_url_normalizes_scheme_host_query_and_relative_paths() -> None:
    base = "https://help.acmesaas.example.com/articles/refunds/refund-policy-and-eligibility"
    assert canonicalize_url("HTTPS://HELP.ACMESAAS.EXAMPLE.COM/articles/refunds/refund-policy-and-eligibility/?utm_source=chat#top") == base
    assert canonicalize_url("/articles/refunds/refund-policy-and-eligibility/") == base


def test_citation_matches_after_canonicalization_and_retry_succeeds() -> None:
    chunk = _chunk()
    # Variant URL (uppercase host + trailing slash + query param) should match canonicalized chunk URL
    guardrail = OutputGuardrail()
    draft_variant = GroundedAnswer(
        answer="You have 14 days for annual plan refunds [1].",
        citations=[
            Citation(
                title=chunk.title,
                url="HTTPS://help.acmesaas.example.com/articles/refunds/refund-policy-and-eligibility/?ref=1",
            )
        ],
        confidence="high",
        needs_handoff=False,
    )
    res_variant = guardrail.inspect(draft_variant, [chunk])
    assert res_variant.passed is True
    assert res_variant.citations[0].url if hasattr(res_variant, "citations") else res_variant.answer.citations[0].url == chunk.url

    # Retry callback fixes an initially bad citation URL
    def retry_fn(_draft: GroundedAnswer, allowed_urls: list[str]) -> GroundedAnswer:
        return GroundedAnswer(
            answer="You have 14 days for annual plan refunds [1].",
            citations=[Citation(title=chunk.title, url=allowed_urls[0])],
            confidence="high",
            needs_handoff=False,
        )

    guardrail_with_retry = OutputGuardrail(citation_retry_fn=retry_fn)
    bad_draft = GroundedAnswer(
        answer="You have 14 days [1].",
        citations=[Citation(title="Wrong", url="https://help.acmesaas.example.com/wrong")],
        confidence="high",
        needs_handoff=False,
    )
    res_retry = guardrail_with_retry.inspect(bad_draft, [chunk])
    assert res_retry.passed is True
    assert res_retry.answer.citations[0].url == chunk.url
