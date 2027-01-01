"""Unit tests for vectorstore validation, score normalization, and incremental ingestion."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.config import Settings
from app.handoff import evaluate_retrieval_confidence
from app.models import DocumentChunk
from app.vectorstore import (
    RetrievedChunk,
    deduplicate_by_canonical_url,
    format_chunk_with_breadcrumbs,
    normalize_cosine_distance,
    validate_chunks,
)
from scripts.ingest import run_ingest


class InMemoryVectorStore:
    """In-memory implementation of VectorStoreProtocol for fast deterministic tests."""

    def __init__(self) -> None:
        self._records: dict[str, tuple[DocumentChunk, str]] = {}

    @property
    def collection_name(self) -> str:
        return "in_memory_test"

    def count(self) -> int:
        return len(self._records)

    def reset(self) -> None:
        self._records.clear()

    def upsert_chunks(
        self,
        chunks: list[DocumentChunk],
        article_hashes: dict[str, str] | None = None,
        batch_size: int = 100,
    ) -> int:
        validate_chunks(chunks)
        hashes = article_hashes or {}
        for chunk in chunks:
            self._records[chunk.chunk_id] = (chunk, hashes.get(chunk.source_file, ""))
        return len(chunks)

    def delete_by_source_file(self, source_file: str) -> None:
        to_delete = [
            cid for cid, (chunk, _) in self._records.items() if chunk.source_file == source_file
        ]
        for cid in to_delete:
            del self._records[cid]

    def get_source_hashes(self) -> dict[str, str]:
        hashes: dict[str, str] = {}
        for chunk, art_hash in self._records.values():
            if chunk.source_file not in hashes:
                hashes[chunk.source_file] = art_hash
        return hashes

    def retrieve(
        self,
        query: str,
        k: int = 4,
        category: str | None = None,
    ) -> list[RetrievedChunk]:
        results: list[RetrievedChunk] = []
        for chunk, _ in self._records.values():
            if category and chunk.category != category:
                continue
            overlap = len(set(query.lower().split()) & set(chunk.text.lower().split()))
            distance = round(max(0.0, 1.0 - min(1.0, overlap / 5.0)), 4)
            results.append(
                RetrievedChunk(
                    chunk_id=chunk.chunk_id,
                    text=chunk.text,
                    title=chunk.title,
                    url=chunk.url,
                    section=chunk.section_heading,
                    category=chunk.category,
                    updated_at=chunk.updated_at,
                    similarity_score=normalize_cosine_distance(distance),
                    distance=distance,
                    metadata={"source_file": chunk.source_file},
                )
            )
        results.sort(key=lambda r: r.similarity_score, reverse=True)
        return results[:k]


def _make_chunk(title: str = "Billing FAQ", url: str = "https://example.com/billing") -> DocumentChunk:
    return DocumentChunk(
        chunk_id="chunk_000_abc",
        text="Invoices are generated on the first of the month.",
        title=title,
        url=url,
        category="billing",
        updated_at="2026-11-15",
        source_file="01_billing.md",
        section_heading="Overview",
        heading_path="Overview",
        chunk_index=0,
        char_count=49,
    )


def test_validate_chunks_rejects_empty_title_or_url() -> None:
    validate_chunks([_make_chunk()])

    with pytest.raises(ValueError, match="empty title"):
        validate_chunks([_make_chunk(title="   ")])

    with pytest.raises(ValueError, match="empty url"):
        validate_chunks([_make_chunk(url="")])


def test_normalize_cosine_distance() -> None:
    assert normalize_cosine_distance(0.0) == 1.0
    assert normalize_cosine_distance(0.25) == 0.75
    assert normalize_cosine_distance(1.0) == 0.0
    assert normalize_cosine_distance(1.5) == 0.0


def test_incremental_ingest_and_rebuild(tmp_path: Path) -> None:
    a1 = tmp_path / "01_billing.md"
    a1.write_text(
        '---\ntitle: "Billing"\nurl: "https://help.example.com/billing"\n'
        'category: "billing"\nupdated_at: "2026-11-01"\n---\n\n## Overview\nMonthly invoices.',
        encoding="utf-8",
    )
    a2 = tmp_path / "02_refunds.md"
    a2.write_text(
        '---\ntitle: "Refunds"\nurl: "https://help.example.com/refunds"\n'
        'category: "refunds"\nupdated_at: "2026-11-02"\n---\n\n## Policy\n14-day guarantee.',
        encoding="utf-8",
    )

    store = InMemoryVectorStore()
    settings = Settings()

    # 1. Initial incremental run -> adds both articles
    s1 = run_ingest(articles_dir=tmp_path, store=store, settings=settings, rebuild=False)
    assert s1.articles_added == 2
    assert s1.articles_skipped == 0
    assert s1.total_chunks_in_store == 2

    # 2. Second incremental run with no changes -> skips both
    s2 = run_ingest(articles_dir=tmp_path, store=store, settings=settings, rebuild=False)
    assert s2.articles_added == 0
    assert s2.articles_skipped == 2
    assert s2.chunks_indexed == 0

    # 3. Modify one article, delete the other -> updates 1, deletes 1
    a1.write_text(
        '---\ntitle: "Billing"\nurl: "https://help.example.com/billing"\n'
        'category: "billing"\nupdated_at: "2026-11-10"\n---\n\n## Overview\nUpdated invoice info.',
        encoding="utf-8",
    )
    a2.unlink()
    s3 = run_ingest(articles_dir=tmp_path, store=store, settings=settings, rebuild=False)
    assert s3.articles_updated == 1
    assert s3.articles_deleted == 1
    assert s3.total_chunks_in_store == 1

    # 4. Rebuild -> resets and re-indexes remaining article
    s4 = run_ingest(articles_dir=tmp_path, store=store, settings=settings, rebuild=True)
    assert s4.articles_added == 1
    assert s4.articles_skipped == 0
    assert s4.total_chunks_in_store == 1


def test_incremental_ingest_indexes_uploaded_text_documents(tmp_path: Path) -> None:
    text_file = tmp_path / "uploaded_guide.txt"
    text_file.write_text("Workspace owners can download invoices in Billing settings.", encoding="utf-8")
    store = InMemoryVectorStore()

    summary = run_ingest(articles_dir=tmp_path, store=store, settings=Settings())

    assert summary.articles_scanned == 1
    assert summary.articles_added == 1
    assert summary.chunks_indexed == 1
    assert summary.total_chunks_in_store == 1


def test_deduplicate_by_canonical_url_and_breadcrumbs() -> None:
    c1 = RetrievedChunk(
        chunk_id="c1",
        text="Section 1 text",
        title="Billing Guide",
        url="https://help.acmesaas.example.com/articles/billing/guide/",
        section="Overview",
        category="billing",
        updated_at="2026-11-01",
        similarity_score=0.72,
        distance=0.28,
        metadata={},
    )
    c2 = RetrievedChunk(
        chunk_id="c2",
        text="Section 2 text",
        title="Billing Guide",
        url="HTTPS://help.acmesaas.example.com/articles/billing/guide?ref=top",
        section="Invoices",
        category="billing",
        updated_at="2026-11-01",
        similarity_score=0.88,
        distance=0.12,
        metadata={},
    )
    deduped = deduplicate_by_canonical_url([c1, c2], max_per_url=1)
    assert len(deduped) == 1
    assert deduped[0].chunk_id == "c2"

    formatted = format_chunk_with_breadcrumbs("Billing Guide", "Invoices", "Download PDF.")
    assert formatted.startswith("[Billing Guide] Invoices\n")

    handoff_res = evaluate_retrieval_confidence([c1, c2], min_relevance_score=0.95)
    assert handoff_res.needs_handoff is True
    assert len(handoff_res.fallback_citations) == 1


def test_confident_retrieval_keeps_multiple_sections_from_one_article() -> None:
    chunks = [
        RetrievedChunk(
            chunk_id=f"section-{index}",
            text=f"Section {index} detail",
            title="Billing Guide",
            url="https://example.com/billing",
            section=f"Section {index}",
            category="billing",
            updated_at="2026-11-01",
            similarity_score=score,
            distance=1 - score,
            metadata={},
        )
        for index, score in enumerate((0.91, 0.82), start=1)
    ]

    decision = evaluate_retrieval_confidence(chunks, min_relevance_score=0.25)

    assert decision.needs_handoff is False
    assert [chunk.chunk_id for chunk in decision.relevant_chunks] == [
        "section-1",
        "section-2",
    ]
