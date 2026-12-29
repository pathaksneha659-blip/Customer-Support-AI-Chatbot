"""Pydantic schemas for articles, chunks, and FastAPI endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ArticleMetadata(BaseModel):
    """Metadata extracted from a help-center article's YAML frontmatter."""

    title: str
    url: str
    category: str
    updated_at: str
    source_file: str = ""


class DocumentChunk(BaseModel):
    """A single heading-aware chunk ready for embedding and retrieval."""

    chunk_id: str
    text: str
    title: str
    url: str
    category: str
    updated_at: str
    source_file: str
    section_heading: str
    heading_path: str
    chunk_index: int
    char_count: int


class ChatRequest(BaseModel):
    """Incoming customer support question."""

    question: str = Field(..., min_length=2, max_length=2000)
    category: str | None = Field(
        default=None,
        description="Optional category filter (billing, refunds, accounts, security, integrations).",
    )
    top_k: int | None = Field(default=None, ge=1, le=20)


class Citation(BaseModel):
    """A grounded source citation returned alongside a chat answer."""

    title: str
    url: str
    category: str
    section_heading: str
    updated_at: str
    relevance_score: float
    snippet: str


class ChatResponse(BaseModel):
    """Grounded answer with citations and grounding status."""

    answer: str
    citations: list[Citation]
    grounded: bool
    provider: Literal["openai", "anthropic"]
    model: str


class IngestResponse(BaseModel):
    """Summary returned after indexing help-center articles."""

    articles_processed: int
    chunks_indexed: int
    collection_name: str


class HealthResponse(BaseModel):
    """Service health and vector store status."""

    status: Literal["ok"]
    collection_name: str
    indexed_chunks: int
    llm_provider: Literal["openai", "anthropic"]
