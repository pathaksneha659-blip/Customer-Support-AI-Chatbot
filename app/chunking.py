"""Heading-aware Markdown chunker that preserves YAML frontmatter metadata.

Splits Markdown help-center articles by ATX headings (# through ######),
tracks the active heading hierarchy, avoids emitting heading-only chunks,
and subdivides oversized sections at paragraph/sentence boundaries with overlap
while keeping each chunk within sensible size bounds.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import yaml

from app.models import ArticleMetadata, DocumentChunk

FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.!?])\s+")

REQUIRED_FRONTMATTER_FIELDS = ("title", "url", "category", "updated_at")
SUPPORTED_DOCUMENT_SUFFIXES = frozenset({".md", ".txt", ".pdf"})


@dataclass
class _Section:
    level: int
    heading: str
    heading_path: str
    body: str


def parse_frontmatter(raw_text: str, source_file: str = "") -> tuple[ArticleMetadata, str]:
    """Extract YAML frontmatter and return (ArticleMetadata, markdown_body)."""
    match = FRONTMATTER_RE.match(raw_text)
    if not match:
        raise ValueError(f"Missing YAML frontmatter in {source_file or '<string>'}")

    data = yaml.safe_load(match.group(1)) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Invalid YAML frontmatter mapping in {source_file or '<string>'}")

    missing = [field for field in REQUIRED_FRONTMATTER_FIELDS if not data.get(field)]
    if missing:
        raise ValueError(
            f"Missing required frontmatter fields {missing} in {source_file or '<string>'}"
        )

    metadata = ArticleMetadata(
        title=str(data["title"]).strip(),
        url=str(data["url"]).strip(),
        category=str(data["category"]).strip(),
        updated_at=str(data["updated_at"]).strip(),
        source_file=source_file,
    )
    body = raw_text[match.end() :].strip()
    return metadata, body


def _split_into_sections(body: str, article_title: str) -> list[_Section]:
    """Parse Markdown body into heading-scoped sections, ignoring headings inside code fences."""
    sections: list[_Section] = []
    heading_stack: list[tuple[int, str]] = []
    current_heading = article_title
    current_level = 1
    buffer: list[str] = []
    in_fence = False
    fence_marker = ""

    def flush() -> None:
        text = "\n".join(buffer).strip()
        if not text:
            return
        path_titles = [h for _, h in heading_stack] or [article_title]
        sections.append(
            _Section(
                level=current_level,
                heading=current_heading,
                heading_path=" > ".join(path_titles),
                body=text,
            )
        )

    for line in body.splitlines():
        fence_match = FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif marker == fence_marker:
                in_fence = False
                fence_marker = ""
            buffer.append(line)
            continue

        if not in_fence:
            heading_match = HEADING_RE.match(line)
            if heading_match:
                flush()
                buffer.clear()
                level = len(heading_match.group(1))
                title = heading_match.group(2).strip()
                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()
                heading_stack.append((level, title))
                current_heading = title
                current_level = level
                continue

        buffer.append(line)

    flush()
    return sections


def _split_long_paragraph(paragraph: str, max_chars: int, overlap_chars: int) -> list[str]:
    """Split a single oversized paragraph along sentence boundaries or hard character bounds."""
    if len(paragraph) <= max_chars:
        return [paragraph]

    sentences = SENTENCE_BOUNDARY_RE.split(paragraph)
    if len(sentences) == 1:
        # Fallback to word-boundary slicing for unstructured text blocks.
        pieces: list[str] = []
        start = 0
        while start < len(paragraph):
            end = min(len(paragraph), start + max_chars)
            if end < len(paragraph):
                space_idx = paragraph.rfind(" ", start, end)
                if space_idx > start + max_chars // 2:
                    end = space_idx
            pieces.append(paragraph[start:end].strip())
            if end >= len(paragraph):
                break
            start = max(start + 1, end - overlap_chars)
        return [p for p in pieces if p]

    pieces = []
    current = ""
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(sentence) > max_chars:
            if current:
                pieces.append(current)
                current = ""
            pieces.extend(_split_long_paragraph(sentence, max_chars, overlap_chars))
            continue

        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
        else:
            pieces.append(current)
            tail = current[-overlap_chars:].strip() if overlap_chars > 0 else ""
            if tail and len(tail) + 1 + len(sentence) <= max_chars:
                current = f"{tail} {sentence}".strip()
            else:
                current = sentence

    if current:
        pieces.append(current)
    return pieces


def _split_section_body(
    body: str,
    header_prefix: str,
    max_chars: int,
    overlap_chars: int,
) -> list[str]:
    """Split a section's body at paragraph boundaries so each chunk fits within max_chars."""
    prefix_limit = max_chars // 4
    if len(header_prefix) > prefix_limit:
        header_prefix = (
            f"{header_prefix[: prefix_limit - 3].rstrip()}..."
            if prefix_limit >= 3
            else header_prefix[:prefix_limit]
        )
    prefix_separator = "\n\n" if header_prefix else ""
    available = max_chars - len(header_prefix) - len(prefix_separator)
    overlap = min(overlap_chars, max(0, available - 1))
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    if not paragraphs:
        return []

    chunks: list[str] = []
    current_parts: list[str] = []
    current_len = 0

    for para in paragraphs:
        if len(para) > available:
            if current_parts:
                chunks.append("\n\n".join(current_parts))
                current_parts = []
                current_len = 0
            chunks.extend(_split_long_paragraph(para, available, overlap))
            continue

        added_len = len(para) + (2 if current_parts else 0)
        if current_len + added_len <= available:
            current_parts.append(para)
            current_len += added_len
        else:
            chunks.append("\n\n".join(current_parts))
            if overlap > 0 and current_parts:
                last_para = current_parts[-1]
                overlap_text = last_para[-overlap:].strip()
                if overlap_text and len(overlap_text) + 2 + len(para) <= available:
                    current_parts = [overlap_text, para]
                    current_len = len(overlap_text) + 2 + len(para)
                    continue
            current_parts = [para]
            current_len = len(para)

    if current_parts:
        chunks.append("\n\n".join(current_parts))

    return [f"{header_prefix}{prefix_separator}{chunk}" for chunk in chunks]


def _merge_small_sections(
    sections: list[_Section],
    min_chars: int,
    max_chars: int,
) -> list[_Section]:
    """Merge consecutive short sibling/child sections when they fit comfortably together."""
    if not sections or min_chars <= 0:
        return sections

    merged: list[_Section] = []
    for sec in sections:
        if (
            merged
            and len(merged[-1].body) < min_chars
            and len(merged[-1].body) + 2 + len(sec.body) <= max_chars
            and merged[-1].level <= sec.level
        ):
            prev = merged[-1]
            combined_body = f"{prev.body}\n\n### {sec.heading}\n{sec.body}"
            merged[-1] = _Section(
                level=prev.level,
                heading=prev.heading,
                heading_path=prev.heading_path,
                body=combined_body,
            )
        else:
            merged.append(sec)
    return merged


def _build_chunk_id(source_file: str, url: str, chunk_index: int) -> str:
    """Create a deterministic chunk ID for idempotent vector store upserts."""
    key = f"{source_file}|{url}|{chunk_index}"
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
    return f"chunk_{chunk_index:03d}_{digest}"


def chunk_markdown_text(
    raw_text: str,
    source_file: str = "",
    max_chars: int = 1200,
    min_chars: int = 150,
    overlap_chars: int = 120,
) -> list[DocumentChunk]:
    """Split a Markdown article with YAML frontmatter into heading-aware DocumentChunks."""
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    if overlap_chars < 0 or overlap_chars >= max_chars:
        raise ValueError("overlap_chars must be >= 0 and < max_chars")

    metadata, body = parse_frontmatter(raw_text, source_file=source_file)
    if not body:
        return []

    sections = _split_into_sections(body, article_title=metadata.title)
    sections = _merge_small_sections(sections, min_chars=min_chars, max_chars=max_chars)

    chunks: list[DocumentChunk] = []
    chunk_index = 0
    for section in sections:
        header_prefix = f"[{metadata.title}] {section.heading_path}"
        formatted_texts = _split_section_body(
            body=section.body,
            header_prefix=header_prefix,
            max_chars=max_chars,
            overlap_chars=overlap_chars,
        )
        for text in formatted_texts:
            chunks.append(
                DocumentChunk(
                    chunk_id=_build_chunk_id(metadata.source_file, metadata.url, chunk_index),
                    text=text,
                    title=metadata.title,
                    url=metadata.url,
                    category=metadata.category,
                    updated_at=metadata.updated_at,
                    source_file=metadata.source_file,
                    section_heading=section.heading,
                    heading_path=section.heading_path,
                    chunk_index=chunk_index,
                    char_count=len(text),
                )
            )
            chunk_index += 1

    return chunks


def chunk_markdown_file(
    file_path: Path,
    max_chars: int = 1200,
    min_chars: int = 150,
    overlap_chars: int = 120,
) -> list[DocumentChunk]:
    """Read a Markdown, text, or text-based PDF file and return heading-aware chunks."""
    suffix = file_path.suffix.lower()
    if suffix not in SUPPORTED_DOCUMENT_SUFFIXES:
        raise ValueError(f"Unsupported document type: {suffix or '<no extension>'}")

    if suffix == ".md":
        raw_text = file_path.read_text(encoding="utf-8")
        if not FRONTMATTER_RE.match(raw_text):
            raw_text = _as_markdown_document(file_path, raw_text)
    elif suffix == ".txt":
        raw_text = _as_markdown_document(
            file_path,
            file_path.read_text(encoding="utf-8-sig"),
        )
    else:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError, PdfStreamError

        try:
            reader = PdfReader(str(file_path))
            text = "\n\n".join(page.extract_text() or "" for page in reader.pages).strip()
        except (PdfReadError, PdfStreamError) as exc:
            raise ValueError(f"Unable to read PDF document {file_path.name}: {exc}") from exc
        if not text:
            raise ValueError(
                f"PDF document {file_path.name} contains no extractable text. "
                "Scanned PDFs require OCR before upload."
            )
        raw_text = _as_markdown_document(file_path, text)

    return chunk_markdown_text(
        raw_text=raw_text,
        source_file=file_path.name,
        max_chars=max_chars,
        min_chars=min_chars,
        overlap_chars=overlap_chars,
    )


def _as_markdown_document(file_path: Path, text: str) -> str:
    """Wrap plain text or extracted PDF text in the metadata expected by the chunker."""
    if not text.strip():
        raise ValueError(f"Document {file_path.name} is empty.")

    metadata = {
        "title": file_path.stem.replace("_", " ").replace("-", " ").strip().title(),
        "url": f"/documents/{quote(file_path.name, safe='')}",
        "category": "uploaded",
        "updated_at": datetime.now(timezone.utc).date().isoformat(),
    }
    frontmatter = yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{frontmatter}\n---\n\n{text.strip()}"


def list_document_files(articles_dir: Path) -> list[Path]:
    """Return supported help-center documents in stable filename order."""
    return sorted(
        path
        for path in articles_dir.iterdir()
        if path.is_file() and path.suffix.lower() in SUPPORTED_DOCUMENT_SUFFIXES
    )
