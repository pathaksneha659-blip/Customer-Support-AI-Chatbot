"""Retrieval confidence gating and human handoff decision logic."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.schemas import Citation
from app.vectorstore import RetrievedChunk, deduplicate_by_canonical_url

LOW_CONFIDENCE_HANDOFF_REPLY = (
    "I couldn't find a help-center article that directly answers your question with high confidence. "
    "I'm connecting you with a human support specialist who can help."
)


@dataclass(frozen=True)
class HandoffDecision:
    """Outcome of evaluating retrieval confidence before LLM generation."""

    needs_handoff: bool
    reason: str
    relevant_chunks: list[RetrievedChunk]
    fallback_citations: list[Citation]


def evaluate_retrieval_confidence(
    candidates: Sequence[RetrievedChunk],
    min_relevance_score: float,
    max_per_url: int = 1,
    max_fallback_citations: int = 2,
) -> HandoffDecision:
    """Keep all confident context chunks and deduplicate fallback citation sources.

    Confidence gating is intentionally decoupled from retriever score calibration
    (e.g., Chroma cosine similarity vs. offline TF-IDF calibration).
    """
    deduped = deduplicate_by_canonical_url(candidates, max_per_url=max_per_url)
    relevant = [c for c in candidates if c.similarity_score >= min_relevance_score]

    if relevant:
        return HandoffDecision(
            needs_handoff=False,
            reason="Retrieval confidence met threshold.",
            relevant_chunks=relevant,
            fallback_citations=[],
        )

    fallback_citations = [
        Citation(title=c.title, url=c.url)
        for c in deduped[:max_fallback_citations]
        if c.title and c.url
    ]
    return HandoffDecision(
        needs_handoff=True,
        reason="No help-center articles met the minimum relevance threshold.",
        relevant_chunks=[],
        fallback_citations=fallback_citations,
    )
