"""Unit tests for the heading-aware Markdown chunker."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.chunking import (
    chunk_markdown_file,
    chunk_markdown_text,
    list_document_files,
    parse_frontmatter,
)

SAMPLE_ARTICLE = """---
title: "Sample Billing Guide"
url: "https://help.acmesaas.example.com/articles/billing/sample"
category: "billing"
updated_at: "2026-11-15"
---

# Sample Billing Guide

## Overview

AcmeSaaS generates invoices automatically on the first day of each billing cycle. Your invoice summarizes base subscription seats, metered usage overages, and taxes.

## Code Example

### Verifying Signature
```python
# This comment inside a code block must NOT be treated as a heading
def verify():
    return True
```

Use the snippet above when testing webhook payloads locally.
"""


def test_parse_frontmatter_extracts_metadata() -> None:
    meta, body = parse_frontmatter(SAMPLE_ARTICLE, source_file="sample.md")
    assert meta.title == "Sample Billing Guide"
    assert meta.url == "https://help.acmesaas.example.com/articles/billing/sample"
    assert meta.category == "billing"
    assert meta.updated_at == "2026-11-15"
    assert meta.source_file == "sample.md"
    assert body.startswith("# Sample Billing Guide")


def test_parse_frontmatter_raises_on_missing_fields() -> None:
    bad_md = "---\ntitle: Only Title\n---\n\nBody text."
    with pytest.raises(ValueError, match="Missing required frontmatter fields"):
        parse_frontmatter(bad_md)


def test_chunk_markdown_ignores_headings_in_code_fences() -> None:
    chunks = chunk_markdown_text(SAMPLE_ARTICLE, source_file="sample.md", min_chars=50)
    headings = [c.section_heading for c in chunks]
    assert "This comment inside a code block must NOT be treated as a heading" not in headings
    assert any("def verify():" in c.text for c in chunks)


def test_chunk_markdown_preserves_metadata_and_hierarchy() -> None:
    chunks = chunk_markdown_text(SAMPLE_ARTICLE, source_file="sample.md", min_chars=50)
    assert len(chunks) >= 2
    for idx, chunk in enumerate(chunks):
        assert chunk.chunk_index == idx
        assert chunk.title == "Sample Billing Guide"
        assert chunk.category == "billing"
        assert chunk.url == "https://help.acmesaas.example.com/articles/billing/sample"
        assert chunk.updated_at == "2026-11-15"
        assert chunk.source_file == "sample.md"
        assert chunk.char_count == len(chunk.text)


def test_chunk_markdown_splits_oversized_sections() -> None:
    long_para = " ".join(["AcmeSaaS supports prorated billing for mid-cycle upgrades."] * 35)
    article = f"""---
title: "Long Article"
url: "https://help.acmesaas.example.com/articles/billing/long"
category: "billing"
updated_at: "2026-11-01"
---

## Detailed Policy

{long_para}
"""
    chunks = chunk_markdown_text(
        article,
        source_file="long.md",
        max_chars=500,
        min_chars=100,
        overlap_chars=60,
    )
    assert len(chunks) >= 3
    for chunk in chunks:
        assert chunk.char_count <= 500
        assert chunk.section_heading == "Detailed Policy"
        assert chunk.heading_path == "Detailed Policy"


def test_chunk_size_is_respected_when_metadata_heading_is_long() -> None:
    article = f"""---
title: "{'A' * 100}"
url: "https://help.acmesaas.example.com/articles/long-title"
category: "accounts"
updated_at: "2026-11-01"
---

## {'B' * 100}

{' '.join(['member access instructions'] * 20)}
"""

    chunks = chunk_markdown_text(
        article,
        source_file="long-title.md",
        max_chars=64,
        min_chars=0,
        overlap_chars=10,
    )

    assert chunks
    assert all(chunk.char_count <= 64 for chunk in chunks)


def test_chunk_all_generated_articles() -> None:
    articles_dir = Path("data/help_articles")
    files = sorted(articles_dir.glob("*.md"))
    assert len(files) == 30

    total_chunks = 0
    for path in files:
        chunks = chunk_markdown_file(path, max_chars=1200, min_chars=150, overlap_chars=120)
        assert len(chunks) >= 1, f"{path.name} produced no chunks"
        for chunk in chunks:
            assert chunk.char_count <= 1200
            assert chunk.text.strip()
        total_chunks += len(chunks)

    assert total_chunks > 30


def test_chunking_supports_plain_text_documents(tmp_path: Path) -> None:
    text_file = tmp_path / "billing_notes.txt"
    text_file.write_text("Invoices are available under Settings > Billing.", encoding="utf-8")

    chunks = chunk_markdown_file(text_file)

    assert len(chunks) == 1
    assert chunks[0].title == "Billing Notes"
    assert chunks[0].category == "uploaded"
    assert chunks[0].url == "/documents/billing_notes.txt"
    assert "Invoices are available" in chunks[0].text
    assert list_document_files(tmp_path) == [text_file]


def test_uploaded_markdown_without_frontmatter_gets_metadata(tmp_path: Path) -> None:
    markdown_file = tmp_path / "workspace_setup.md"
    markdown_file.write_text(
        "# Workspace Setup\n\nInvite members from Settings > Members.",
        encoding="utf-8",
    )

    chunks = chunk_markdown_file(markdown_file)

    assert len(chunks) == 1
    assert chunks[0].title == "Workspace Setup"
    assert chunks[0].category == "uploaded"
    assert chunks[0].url == "/documents/workspace_setup.md"
    assert "Invite members" in chunks[0].text


def test_chunking_extracts_text_from_pdf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import pypdf

    class Page:
        @staticmethod
        def extract_text() -> str:
            return "The support team reviews refund requests within two business days."

    class Reader:
        pages = [Page()]

    def fake_reader(_path: str) -> Reader:
        return Reader()

    monkeypatch.setattr(pypdf, "PdfReader", fake_reader)
    pdf_file = tmp_path / "refund_policy.pdf"
    pdf_file.write_bytes(b"test PDF")

    chunks = chunk_markdown_file(pdf_file)

    assert len(chunks) == 1
    assert chunks[0].title == "Refund Policy"
    assert chunks[0].url == "/documents/refund_policy.pdf"
    assert "two business days" in chunks[0].text


def test_empty_text_documents_are_rejected(tmp_path: Path) -> None:
    empty_file = tmp_path / "empty.txt"
    empty_file.write_text(" \n\t", encoding="utf-8")

    with pytest.raises(ValueError, match="is empty"):
        chunk_markdown_file(empty_file)
