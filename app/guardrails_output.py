"""Post-generation output guardrails: PII/secret scanning, citation verification, and safe fallbacks."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from typing import Literal
from urllib.parse import urljoin, urlparse, urlunparse

from pydantic import BaseModel, Field

from app.schemas import Citation, GroundedAnswer
from app.vectorstore import RetrievedChunk

DEFAULT_HELP_BASE_URL = "https://help.acmesaas.example.com"

DEFAULT_ALLOWED_EMAILS: frozenset[str] = frozenset(
    {
        "support@acmesaas.example.com",
        "billing@acmesaas.example.com",
        "no-reply@acmesaas.example.com",
    }
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]?\d{3}[-.\s]?\d{4}(?!\w)"
)
_CREDIT_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_API_KEY_RE = re.compile(
    r"\b(?:sk-(?:proj-|ant-)?[A-Za-z0-9_\-]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9\-]{10,})\b"
)
_TOKEN_RE = re.compile(r"(?i)\b(?:bearer\s+[A-Za-z0-9\-._~+/]+=*|tok_[A-Za-z0-9]{12,})\b")
_INLINE_CITE_RE = re.compile(r"\[(\d+)\]")

SAFE_FALLBACK_ANSWER = (
    "I wasn't able to fully verify an answer from our Help Center articles for your request. "
    "I'm connecting you with a human support specialist who can assist you directly."
)

# Optional external hooks for NER/LLM PII detection, unsupported-claim verification, and citation retry.
PIIScannerFn = Callable[[str], list[str]]
ClaimVerifierFn = Callable[[str, Sequence[RetrievedChunk]], bool]
CitationRetryFn = Callable[[GroundedAnswer, list[str]], GroundedAnswer]


def canonicalize_url(url: str, base_url: str = DEFAULT_HELP_BASE_URL) -> str:
    """Normalize a help-center URL for exact citation matching.

    - Resolves relative paths against `base_url`.
    - Lowercases scheme and host.
    - Strips query parameters and fragments.
    - Removes trailing slashes on the path (preserving root '/').
    """
    raw = (url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if not parsed.scheme and not parsed.netloc:
        raw = urljoin(base_url.rstrip("/") + "/", raw.lstrip("/"))
        parsed = urlparse(raw)

    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((scheme, netloc, path, "", "", ""))


class OutputGuardrailResult(BaseModel):
    """Outcome of inspecting a draft GroundedAnswer."""

    passed: bool
    action: Literal["approved", "redacted", "handoff_fallback"]
    answer: GroundedAnswer
    issues: list[str] = Field(default_factory=list)


def scan_and_redact_pii(
    text: str,
    allowed_emails: set[str] | frozenset[str] | None = None,
) -> tuple[str, list[str], bool]:
    """Scan text for PII and secrets.

    Returns:
        (redacted_text, findings, has_high_severity_secret)
    """
    allowlist = {e.lower() for e in (allowed_emails or DEFAULT_ALLOWED_EMAILS)}
    findings: list[str] = []
    high_severity = False
    redacted = text

    if _API_KEY_RE.search(redacted):
        findings.append("api_key_detected")
        high_severity = True
        redacted = _API_KEY_RE.sub("[REDACTED_API_KEY]", redacted)

    if _TOKEN_RE.search(redacted):
        findings.append("account_token_detected")
        high_severity = True
        redacted = _TOKEN_RE.sub("[REDACTED_TOKEN]", redacted)

    if _CREDIT_CARD_RE.search(redacted):
        findings.append("card_number_detected")
        high_severity = True
        redacted = _CREDIT_CARD_RE.sub("[REDACTED_CARD]", redacted)

    def _replace_email(match: re.Match[str]) -> str:
        email = match.group(0)
        if email.lower() in allowlist:
            return email
        findings.append("personal_email_detected")
        return "[REDACTED_EMAIL]"

    redacted = _EMAIL_RE.sub(_replace_email, redacted)

    if _PHONE_RE.search(redacted):
        findings.append("phone_number_detected")
        redacted = _PHONE_RE.sub("[REDACTED_PHONE]", redacted)

    return redacted, findings, high_severity


class OutputGuardrail:
    """Validates draft LLM responses for PII/secrets, citation grounding, and safe fallbacks."""

    def __init__(
        self,
        allowed_emails: set[str] | frozenset[str] | None = None,
        extra_pii_scanner: PIIScannerFn | None = None,
        claim_verifier: ClaimVerifierFn | None = None,
        citation_retry_fn: CitationRetryFn | None = None,
        block_on_any_pii: bool = False,
        base_help_url: str = DEFAULT_HELP_BASE_URL,
    ) -> None:
        self._allowed_emails = allowed_emails or DEFAULT_ALLOWED_EMAILS
        self._extra_pii_scanner = extra_pii_scanner
        self._claim_verifier = claim_verifier
        self._citation_retry_fn = citation_retry_fn
        self._block_on_any_pii = block_on_any_pii
        self._base_help_url = base_help_url

    def _force_handoff(self, summary: str, issues: list[str]) -> OutputGuardrailResult:
        return OutputGuardrailResult(
            passed=False,
            action="handoff_fallback",
            answer=GroundedAnswer(
                answer=SAFE_FALLBACK_ANSWER,
                citations=[],
                confidence="low",
                needs_handoff=True,
                handoff_summary=summary,
            ),
            issues=issues,
        )

    def inspect(
        self,
        draft: GroundedAnswer,
        retrieved_chunks: Sequence[RetrievedChunk],
        _allow_retry: bool = True,
    ) -> OutputGuardrailResult:
        """Inspect a draft GroundedAnswer against retrieved chunks and safety rules."""
        issues: list[str] = []

        # 1. PII & secret scanning
        redacted_text, pii_findings, high_severity_secret = scan_and_redact_pii(
            draft.answer,
            allowed_emails=self._allowed_emails,
        )
        issues.extend(pii_findings)

        if self._extra_pii_scanner is not None:
            extra_findings = self._extra_pii_scanner(redacted_text)
            if extra_findings:
                issues.extend(extra_findings)
                high_severity_secret = True

        if high_severity_secret or (self._block_on_any_pii and pii_findings):
            return self._force_handoff(
                summary=f"Output blocked by PII/secret guardrail ({', '.join(issues)}).",
                issues=issues,
            )

        # 2. Canonicalized citation URL verification against retrieved chunks
        canonical_to_raw: dict[str, str] = {}
        for chunk in retrieved_chunks:
            raw_url = (getattr(chunk, "url", None) or str(chunk.metadata.get("url", ""))).strip()
            canon = canonicalize_url(raw_url, base_url=self._base_help_url)
            if canon and canon not in canonical_to_raw:
                canonical_to_raw[canon] = raw_url

        valid_citations: list[Citation] = []
        dropped_urls: list[str] = []
        for citation in draft.citations:
            canon_cited = canonicalize_url(citation.url, base_url=self._base_help_url)
            if canon_cited in canonical_to_raw:
                valid_citations.append(
                    Citation(title=citation.title, url=canonical_to_raw[canon_cited])
                )
            else:
                dropped_urls.append(citation.url)

        if dropped_urls:
            issues.append(f"unverified_citation_urls:{len(dropped_urls)}")

        # Check inline [n] indices do not point past retrieved_chunks
        max_index = len(retrieved_chunks)
        out_of_range = [
            int(m.group(1))
            for m in _INLINE_CITE_RE.finditer(redacted_text)
            if int(m.group(1)) < 1 or int(m.group(1)) > max_index
        ]
        if out_of_range:
            issues.append(f"out_of_range_inline_citations:{out_of_range}")

        # 3. Require at least one valid citation when needs_handoff is False
        if not draft.needs_handoff and (not valid_citations or out_of_range):
            if _allow_retry and self._citation_retry_fn is not None and canonical_to_raw:
                retried = self._citation_retry_fn(draft, sorted(canonical_to_raw.values()))
                return self.inspect(retried, retrieved_chunks, _allow_retry=False)

            if not valid_citations:
                issues.append("missing_valid_citations")
            return self._force_handoff(
                summary="Draft answer lacked verified citations; escalated to human support.",
                issues=issues,
            )

        # 4. Optional NLI / LLM unsupported-claim verifier
        if (
            not draft.needs_handoff
            and self._claim_verifier is not None
            and not self._claim_verifier(redacted_text, retrieved_chunks)
        ):
            issues.append("unsupported_claim_detected")
            return self._force_handoff(
                summary="Draft answer contained claims not supported by retrieved articles.",
                issues=issues,
            )

        updated_draft = GroundedAnswer(
            answer=redacted_text,
            citations=valid_citations,
            confidence=draft.confidence,
            needs_handoff=draft.needs_handoff,
            handoff_summary=draft.handoff_summary,
        )

        action: Literal["approved", "redacted"] = (
            "redacted" if (pii_findings or dropped_urls) else "approved"
        )
        return OutputGuardrailResult(
            passed=True,
            action=action,
            answer=updated_draft,
            issues=issues,
        )
