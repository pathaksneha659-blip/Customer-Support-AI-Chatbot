"""CLI script to ingest Markdown help-center articles into ChromaDB.

Supports:
- Incremental updates (default): only re-indexes new/modified articles and prunes deleted ones.
- Full rebuild (`--rebuild`): drops and recreates the collection before indexing.
- Metadata validation: ensures every chunk has a non-empty `title` and `url`.

Usage:
    python scripts/ingest.py
    python scripts/ingest.py --rebuild
    python scripts/ingest.py --articles-dir data/help_articles
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from app.chunking import chunk_markdown_file, list_document_files
from app.config import Settings, get_settings
from app.models import DocumentChunk
from app.vectorstore import (
    ChromaVectorStore,
    VectorStoreProtocol,
    compute_text_hash,
    validate_chunks,
)


@dataclass(frozen=True)
class IngestSummary:
    """Summary statistics from an ingestion run."""

    articles_scanned: int
    articles_added: int
    articles_updated: int
    articles_skipped: int
    articles_deleted: int
    chunks_indexed: int
    total_chunks_in_store: int


def run_ingest(
    articles_dir: Path,
    store: VectorStoreProtocol,
    settings: Settings,
    rebuild: bool = False,
) -> IngestSummary:
    """Chunk, validate, and index help-center articles into the vector store."""
    if not articles_dir.exists():
        raise FileNotFoundError(f"Articles directory not found: {articles_dir}")

    article_files = list_document_files(articles_dir)

    if rebuild:
        store.reset()
        existing_hashes: dict[str, str] = {}
    else:
        existing_hashes = store.get_source_hashes()

    current_filenames = {p.name for p in article_files}
    deleted_files = sorted(set(existing_hashes.keys()) - current_filenames)
    for stale_file in deleted_files:
        store.delete_by_source_file(stale_file)

    chunks_to_upsert: list[DocumentChunk] = []
    article_hashes: dict[str, str] = {}
    added = 0
    updated = 0
    skipped = 0

    for path in article_files:
        file_hash = compute_text_hash(path.read_bytes().decode("utf-8", errors="replace"))
        prev_hash = existing_hashes.get(path.name)

        if not rebuild and prev_hash == file_hash:
            skipped += 1
            continue

        chunks = chunk_markdown_file(
            file_path=path,
            max_chars=settings.chunk_max_chars,
            min_chars=settings.chunk_min_chars,
            overlap_chars=settings.chunk_overlap_chars,
        )
        validate_chunks(chunks)

        if prev_hash is None:
            added += 1
        else:
            store.delete_by_source_file(path.name)
            updated += 1

        article_hashes[path.name] = file_hash
        chunks_to_upsert.extend(chunks)

    indexed = store.upsert_chunks(chunks_to_upsert, article_hashes=article_hashes)

    return IngestSummary(
        articles_scanned=len(article_files),
        articles_added=added,
        articles_updated=updated,
        articles_skipped=skipped,
        articles_deleted=len(deleted_files),
        chunks_indexed=indexed,
        total_chunks_in_store=store.count(),
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingest Markdown help-center articles into ChromaDB."
    )
    parser.add_argument(
        "--articles-dir",
        type=Path,
        default=None,
        help="Path to directory containing .md articles (defaults to settings.articles_dir).",
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Drop and recreate the vector store collection before indexing.",
    )
    args = parser.parse_args()

    settings = get_settings()
    target_dir = args.articles_dir or settings.articles_dir
    store = ChromaVectorStore(settings=settings)

    summary = run_ingest(
        articles_dir=target_dir,
        store=store,
        settings=settings,
        rebuild=args.rebuild,
    )
    mode = "REBUILD" if args.rebuild else "INCREMENTAL"
    print(
        f"[{mode}] Scanned {summary.articles_scanned} articles | "
        f"added={summary.articles_added}, updated={summary.articles_updated}, "
        f"skipped={summary.articles_skipped}, deleted={summary.articles_deleted} | "
        f"chunks_indexed={summary.chunks_indexed}, total_in_store={summary.total_chunks_in_store}"
    )


if __name__ == "__main__":
    main()
