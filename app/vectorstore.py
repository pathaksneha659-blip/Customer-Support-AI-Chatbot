"""Vector store indexing and retrieval for Customer Support RAG chunks.

Defaults to a persistent ChromaDB backend (`ChromaVectorStore`).

Optional `pgvector` Backend Notes
-------------------------------
Any alternative backend (such as PostgreSQL + `pgvector`) can be plugged in by
implementing `VectorStoreProtocol` (`count`, `reset`, `upsert_chunks`,
`delete_by_source_file`, `get_source_hashes`, and `retrieve`).

Recommended `pgvector` schema (1536-dim for `text-embedding-3-small`):
    CREATE EXTENSION IF NOT EXISTS vector;
    CREATE TABLE help_chunks (
        chunk_id    TEXT PRIMARY KEY,
        content     TEXT NOT NULL,
        embedding   VECTOR(1536) NOT NULL,
        title       TEXT NOT NULL,
        url         TEXT NOT NULL,
        section     TEXT NOT NULL,
        source_file TEXT NOT NULL,
        article_hash TEXT NOT NULL,
        metadata    JSONB NOT NULL DEFAULT '{}'
    );
    CREATE INDEX ON help_chunks USING hnsw (embedding vector_cosine_ops);

Cosine similarity query in `pgvector`:
    SELECT chunk_id, content, title, url, section, metadata,
           (embedding <=> $1::vector) AS distance,
           1.0 - (embedding <=> $1::vector) AS similarity_score
    FROM help_chunks
    ORDER BY embedding <=> $1::vector
    LIMIT $2;
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urljoin, urlparse, urlunparse

from app.config import Settings, get_settings
from app.models import DocumentChunk

DEFAULT_HELP_BASE_URL = "https://help.acmesaas.example.com"


@dataclass(frozen=True)
class RetrievedChunk:
    """A retrieved chunk with normalized similarity [0, 1] and raw cosine distance."""

    chunk_id: str
    text: str
    title: str
    url: str
    section: str
    category: str
    updated_at: str
    similarity_score: float
    distance: float
    metadata: dict[str, Any]

    @property
    def relevance_score(self) -> float:
        """Alias for similarity_score used by downstream confidence checks."""
        return self.similarity_score


class VectorStoreProtocol(Protocol):
    """Backend-agnostic interface for ChromaDB or pgvector implementations."""

    @property
    def collection_name(self) -> str: ...

    def count(self) -> int: ...

    def reset(self) -> None: ...

    def upsert_chunks(
        self,
        chunks: list[DocumentChunk],
        article_hashes: dict[str, str] | None = None,
        batch_size: int = 100,
    ) -> int: ...

    def delete_by_source_file(self, source_file: str) -> None: ...

    def get_source_hashes(self) -> dict[str, str]: ...

    def retrieve(
        self,
        query: str,
        k: int = 4,
        category: str | None = None,
    ) -> list[RetrievedChunk]: ...


def compute_text_hash(text: str) -> str:
    """Return a stable SHA-256 hex digest for incremental change detection."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate_chunks(chunks: list[DocumentChunk]) -> None:
    """Ensure every chunk has non-empty required metadata before indexing."""
    for idx, chunk in enumerate(chunks):
        if not chunk.title or not chunk.title.strip():
            raise ValueError(
                f"Chunk index {idx} (id={chunk.chunk_id}, file={chunk.source_file}) has an empty title."
            )
        if not chunk.url or not chunk.url.strip():
            raise ValueError(
                f"Chunk index {idx} (id={chunk.chunk_id}, file={chunk.source_file}) has an empty url."
            )
        if not chunk.chunk_id or not chunk.chunk_id.strip():
            raise ValueError(f"Chunk index {idx} has an empty chunk_id.")
        if not chunk.text or not chunk.text.strip():
            raise ValueError(f"Chunk {chunk.chunk_id} has empty text.")


def normalize_cosine_distance(distance: float) -> float:
    """Convert ChromaDB cosine distance [0, 2] to normalized similarity [0.0, 1.0]."""
    return round(max(0.0, min(1.0, 1.0 - float(distance))), 4)


def canonicalize_url(url: str, base_url: str = DEFAULT_HELP_BASE_URL) -> str:
    """Normalize a help-center URL for deduplication and citation matching."""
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


def format_chunk_with_breadcrumbs(title: str, section: str, text: str) -> str:
    """Prepend title and section breadcrumbs to chunk text if not already present."""
    clean_text = text.strip()
    clean_title = (title or "").strip()
    clean_section = (section or "").strip()
    if not clean_title and not clean_section:
        return clean_text
    breadcrumb = f"[{clean_title}]" if clean_title else ""
    if clean_section and clean_section.lower() != clean_title.lower():
        breadcrumb = f"{breadcrumb} {clean_section}".strip()
    if breadcrumb and clean_text.startswith(f"[{clean_title}]"):
        return clean_text
    return f"{breadcrumb}\n{clean_text}" if breadcrumb else clean_text


def deduplicate_by_canonical_url(
    chunks: Sequence[RetrievedChunk],
    max_per_url: int = 1,
    max_total: int | None = None,
    base_url: str = DEFAULT_HELP_BASE_URL,
) -> list[RetrievedChunk]:
    """Deduplicate retrieved chunks by canonical URL, keeping top-scoring sections."""
    sorted_chunks = sorted(chunks, key=lambda c: c.similarity_score, reverse=True)
    counts: dict[str, int] = {}
    deduped: list[RetrievedChunk] = []

    for chunk in sorted_chunks:
        canon = canonicalize_url(chunk.url, base_url=base_url) or chunk.chunk_id
        seen_count = counts.get(canon, 0)
        if seen_count >= max_per_url:
            continue
        counts[canon] = seen_count + 1
        deduped.append(chunk)
        if max_total is not None and len(deduped) >= max_total:
            break

    return deduped


class ChromaVectorStore:
    """Persistent ChromaDB vector store for help-center chunks."""

    def __init__(self, settings: Settings | None = None) -> None:
        import chromadb
        from chromadb.utils import embedding_functions

        self._settings = settings or get_settings()
        self._settings.chroma_persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(self._settings.chroma_persist_dir))
        self._embedding_fn = self._build_embedding_function(self._settings, embedding_functions)
        self._collection = self._get_or_create_collection()

    @staticmethod
    def _build_embedding_function(settings: Settings, embedding_functions: Any) -> Any:
        if settings.embedding_provider == "openai":
            if not settings.openai_embedding_api_key:
                raise ValueError(
                    "OPENAI_EMBEDDING_API_KEY is required when EMBEDDING_PROVIDER=openai"
                )
            return embedding_functions.OpenAIEmbeddingFunction(
                api_key=settings.openai_embedding_api_key,
                model_name=settings.openai_embedding_model,
            )
        return embedding_functions.DefaultEmbeddingFunction()

    def _get_or_create_collection(self) -> Any:
        return self._client.get_or_create_collection(
            name=self._settings.chroma_collection_name,
            embedding_function=self._embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )

    @property
    def collection_name(self) -> str:
        return self._settings.chroma_collection_name

    def count(self) -> int:
        """Return total number of indexed chunks."""
        return self._collection.count()

    def reset(self) -> None:
        """Delete and recreate the collection for a clean rebuild."""
        try:
            self._client.delete_collection(name=self._settings.chroma_collection_name)
        except Exception:
            pass
        self._collection = self._get_or_create_collection()

    def delete_by_source_file(self, source_file: str) -> None:
        """Remove all chunks originating from a specific Markdown filename."""
        self._collection.delete(where={"source_file": source_file})

    def get_source_hashes(self) -> dict[str, str]:
        """Return a mapping of {source_file: article_hash} currently stored in ChromaDB."""
        if self.count() == 0:
            return {}
        data = self._collection.get(include=["metadatas"])
        hashes: dict[str, str] = {}
        for meta in data.get("metadatas") or []:
            if not meta:
                continue
            src = str(meta.get("source_file", ""))
            art_hash = str(meta.get("article_hash", ""))
            if src and src not in hashes:
                hashes[src] = art_hash
        return hashes

    def upsert_chunks(
        self,
        chunks: list[DocumentChunk],
        article_hashes: dict[str, str] | None = None,
        batch_size: int = 100,
    ) -> int:
        """Validate and upsert DocumentChunks into ChromaDB in batches."""
        if not chunks:
            return 0
        validate_chunks(chunks)
        hashes = article_hashes or {}

        for start in range(0, len(chunks), batch_size):
            batch = chunks[start : start + batch_size]
            self._collection.upsert(
                ids=[c.chunk_id for c in batch],
                documents=[c.text for c in batch],
                metadatas=[
                    {
                        "chunk_id": c.chunk_id,
                        "title": c.title,
                        "url": c.url,
                        "section": c.section_heading,
                        "section_heading": c.section_heading,
                        "heading_path": c.heading_path,
                        "category": c.category,
                        "updated_at": c.updated_at,
                        "source_file": c.source_file,
                        "chunk_index": c.chunk_index,
                        "char_count": c.char_count,
                        "article_hash": hashes.get(c.source_file, ""),
                    }
                    for c in batch
                ],
            )
        return len(chunks)

    def retrieve(
        self,
        query: str,
        k: int = 4,
        category: str | None = None,
    ) -> list[RetrievedChunk]:
        """Search ChromaDB and return top-k chunks with normalized similarity scores."""
        if not query or not query.strip():
            raise ValueError("Query must be a non-empty string.")
        total = self.count()
        if total == 0:
            return []

        where = {"category": category} if category else None
        results = self._collection.query(
            query_texts=[query],
            n_results=min(k, total),
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        ids = (results.get("ids") or [[]])[0]
        docs = (results.get("documents") or [[]])[0]
        metas = (results.get("metadatas") or [[]])[0]
        distances = (results.get("distances") or [[]])[0]

        retrieved: list[RetrievedChunk] = []
        for chunk_id, doc, meta, dist in zip(ids, docs, metas, distances):
            meta_dict = dict(meta or {})
            dist_val = round(float(dist), 4)
            sim_val = normalize_cosine_distance(dist_val)
            retrieved.append(
                RetrievedChunk(
                    chunk_id=str(meta_dict.get("chunk_id") or chunk_id),
                    text=doc,
                    title=str(meta_dict.get("title", "")),
                    url=str(meta_dict.get("url", "")),
                    section=str(
                        meta_dict.get("section") or meta_dict.get("section_heading", "")
                    ),
                    category=str(meta_dict.get("category", "")),
                    updated_at=str(meta_dict.get("updated_at", "")),
                    similarity_score=sim_val,
                    distance=dist_val,
                    metadata=meta_dict,
                )
            )
        return retrieved


# Backward-compatible alias
VectorStore = ChromaVectorStore


def retrieve(
    query: str,
    k: int = 4,
    category: str | None = None,
    settings: Settings | None = None,
) -> list[RetrievedChunk]:
    """Retrieve top-k relevant chunks with normalized similarity scores from ChromaDB."""
    store = ChromaVectorStore(settings=settings or get_settings())
    return store.retrieve(query=query, k=k, category=category)
