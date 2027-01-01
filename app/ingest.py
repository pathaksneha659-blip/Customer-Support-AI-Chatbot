"""Ingest Markdown help-center articles into ChromaDB.

Usage:
    python -m app.ingest
"""

from __future__ import annotations

from pathlib import Path

from app.chunking import chunk_markdown_file, list_document_files
from app.config import Settings, get_settings
from app.models import DocumentChunk, IngestResponse
from app.vectorstore import VectorStore


def ingest_articles(
    settings: Settings,
    vector_store: VectorStore,
    articles_dir: Path | None = None,
) -> IngestResponse:
    """Chunk all supported help-center documents and upsert them into ChromaDB."""
    target_dir = articles_dir or settings.articles_dir
    if not target_dir.exists():
        raise FileNotFoundError(f"Articles directory not found: {target_dir}")

    article_files = list_document_files(target_dir)
    all_chunks: list[DocumentChunk] = []
    for path in article_files:
        chunks = chunk_markdown_file(
            file_path=path,
            max_chars=settings.chunk_max_chars,
            min_chars=settings.chunk_min_chars,
            overlap_chars=settings.chunk_overlap_chars,
        )
        all_chunks.extend(chunks)

    indexed = vector_store.upsert_chunks(all_chunks)
    return IngestResponse(
        articles_processed=len(article_files),
        chunks_indexed=indexed,
        collection_name=vector_store.collection_name,
    )


def main() -> None:
    settings = get_settings()
    store = VectorStore(settings)
    result = ingest_articles(settings=settings, vector_store=store)
    print(
        f"Ingested {result.articles_processed} articles "
        f"({result.chunks_indexed} chunks) into '{result.collection_name}'."
    )


if __name__ == "__main__":
    main()
