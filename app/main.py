"""FastAPI entrypoint for the Grounded Customer Support RAG Chatbot."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import secrets
from typing import Any

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings, get_settings
from app.errors import LLMConfigurationError, LLMProviderError
from app.ingest import ingest_articles
from app.models import IngestResponse
from app.pipeline import SupportPipeline, TelemetryStore
from app.schemas import ChatRequest, ChatResponse, MetricsResponse
from app.vectorstore import VectorStore

app = FastAPI(
    title="Customer Support RAG Chatbot",
    version="0.1.0",
    description="Grounded Customer Support Q&A with input/output guardrails, ChromaDB, and telemetry.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "null",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
_UI_PATH = _STATIC_DIR / "index.html"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
_SUPPORTED_UPLOAD_SUFFIXES = {".md", ".txt", ".pdf"}

app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")


@app.get("/ui", include_in_schema=False)
def serve_ui() -> FileResponse:
    """Serve the single-file customer support chat UI."""
    return FileResponse(_UI_PATH, media_type="text/html")


@app.get("/", include_in_schema=False)
def redirect_root_to_ui() -> RedirectResponse:
    """Send browser visits to the customer support chat UI."""
    return RedirectResponse(url="/ui", status_code=status.HTTP_307_TEMPORARY_REDIRECT)


@lru_cache
def get_telemetry() -> TelemetryStore:
    """Return a singleton TelemetryStore shared across requests."""
    return TelemetryStore()


def get_vector_store(settings: Settings = Depends(get_settings)) -> VectorStore:
    try:
        return VectorStore(settings)
    except ImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ChromaDB is unavailable. Install the project dependencies first.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


def get_pipeline(
    settings: Settings = Depends(get_settings),
    vector_store: VectorStore = Depends(get_vector_store),
    telemetry: TelemetryStore = Depends(get_telemetry),
) -> SupportPipeline:
    return SupportPipeline(
        settings=settings,
        vector_store=vector_store,
        telemetry=telemetry,
    )


def _probe_chromadb_health(settings: Settings) -> dict[str, Any]:
    """Return ChromaDB readiness metadata without raising on missing/empty stores."""
    collection_name = settings.chroma_collection_name
    persist_dir = settings.chroma_persist_dir

    try:
        import chromadb  # noqa: F401
    except ImportError:
        return {
            "backend": "chromadb",
            "collection": collection_name,
            "status": "unavailable",
            "chunk_count": 0,
            "detail": "chromadb is not installed; run in offline mode or install chromadb.",
        }

    try:
        client = chromadb.PersistentClient(path=str(persist_dir))
        collection = client.get_or_create_collection(name=collection_name)
        count = int(collection.count())

        if count <= 0:
            return {
                "backend": "chromadb",
                "collection": collection_name,
                "status": "empty",
                "chunk_count": 0,
                "detail": "Index is empty; run `python scripts/ingest.py --rebuild`.",
            }

        return {
            "backend": "chromadb",
            "collection": collection_name,
            "status": "ready",
            "chunk_count": count,
            "detail": None,
        }
    except Exception as exc:
        return {
            "backend": "chromadb",
            "collection": collection_name,
            "status": "error",
            "chunk_count": 0,
            "detail": f"Failed to query ChromaDB collection: {exc}",
        }


@app.get("/health")
@app.get("/api/health")
def health(
    strict: bool = False,
    settings: Settings = Depends(get_settings),
) -> Any:
    """Readiness check including vector store status and chunk count."""
    if get_vector_store in app.dependency_overrides:
        override_store = app.dependency_overrides[get_vector_store]()
        count = int(override_store.count())
        store_info: dict[str, Any] = {
            "backend": "override",
            "collection": getattr(override_store, "collection_name", settings.chroma_collection_name),
            "status": "ready" if count > 0 else "empty",
            "chunk_count": count,
            "detail": None,
        }
    else:
        store_info = _probe_chromadb_health(settings)

    overall_status = "ok" if store_info["status"] == "ready" else "degraded"
    payload = {
        "status": overall_status,
        "collection_name": store_info["collection"],
        "indexed_chunks": store_info["chunk_count"],
        "llm_provider": settings.llm_provider,
        "vectorstore": store_info,
    }

    if strict and overall_status != "ok":
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=payload)
    return payload


@app.get("/metrics", response_model=MetricsResponse)
def metrics(telemetry: TelemetryStore = Depends(get_telemetry)) -> MetricsResponse:
    """Return aggregated chat counts, handoff rate, blocked output count, and latency percentiles."""
    return telemetry.snapshot()


def require_admin_access(
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
    settings: Settings = Depends(get_settings),
) -> None:
    """Enforce X-Admin-Key when ADMIN_API_KEY is configured."""
    expected = settings.admin_api_key.strip()
    if not expected:
        return
    if not x_admin_key or not secrets.compare_digest(x_admin_key, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Admin-Key header.",
        )


@app.post("/ingest", response_model=IngestResponse)
def ingest(
    _: None = Depends(require_admin_access),
    settings: Settings = Depends(get_settings),
    vector_store: VectorStore = Depends(get_vector_store),
) -> IngestResponse:
    """Chunk and index all Markdown articles from the configured articles directory."""
    try:
        return ingest_articles(settings=settings, vector_store=vector_store)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@app.post("/documents", response_model=IngestResponse, status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile = File(...),
    _: None = Depends(require_admin_access),
    settings: Settings = Depends(get_settings),
    vector_store: VectorStore = Depends(get_vector_store),
) -> IngestResponse:
    """Save and index a Markdown, plain-text, or text-based PDF help document."""
    filename = Path(file.filename or "").name
    suffix = Path(filename).suffix.lower()
    if not filename or filename in {".", ".."}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A filename is required.")
    if suffix not in _SUPPORTED_UPLOAD_SUFFIXES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only .md, .txt, and .pdf documents are supported.",
        )

    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Documents must be no larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )

    target_dir = settings.articles_dir.resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    destination = (target_dir / filename).resolve()
    if destination.parent != target_dir:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename.")

    try:
        with destination.open("xb") as target:
            target.write(content)
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A document named '{filename}' already exists.",
        ) from exc

    try:
        return ingest_articles(settings=settings, vector_store=vector_store)
    except (UnicodeDecodeError, ValueError) as exc:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@app.get("/documents")
def list_documents(
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    """List supported documents currently stored in the help-center directory."""
    target_dir = settings.articles_dir.resolve()
    if not target_dir.exists():
        return []
    items: list[dict[str, Any]] = []
    for path in sorted(target_dir.iterdir()):
        if not path.is_file() or path.suffix.lower() not in _SUPPORTED_UPLOAD_SUFFIXES:
            continue
        stat = path.stat()
        items.append(
            {
                "filename": path.name,
                "size_bytes": stat.st_size,
                "suffix": path.suffix.lower().lstrip("."),
                "url": f"/documents/{path.name}",
            }
        )
    return items


@app.delete("/documents/{filename}")
def delete_document(
    filename: str,
    _: None = Depends(require_admin_access),
    settings: Settings = Depends(get_settings),
    vector_store: VectorStore = Depends(get_vector_store),
) -> dict[str, Any]:
    """Delete an uploaded document from disk and remove its chunks from ChromaDB."""
    target_dir = settings.articles_dir.resolve()
    document_path = (target_dir / filename).resolve()
    if (
        Path(filename).name != filename
        or document_path.parent != target_dir
        or document_path.suffix.lower() not in _SUPPORTED_UPLOAD_SUFFIXES
        or not document_path.is_file()
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    document_path.unlink()
    vector_store.delete_by_source_file(filename)
    return {
        "deleted": filename,
        "remaining_chunks": vector_store.count(),
    }


@app.get("/documents/{filename}", include_in_schema=False)
def download_document(
    filename: str,
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Serve a source document uploaded to the configured help-center directory."""
    target_dir = settings.articles_dir.resolve()
    document_path = (target_dir / filename).resolve()
    if (
        Path(filename).name != filename
        or document_path.parent != target_dir
        or document_path.suffix.lower() not in _SUPPORTED_UPLOAD_SUFFIXES
        or not document_path.is_file()
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return FileResponse(document_path, filename=document_path.name)


@app.post("/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    pipeline: SupportPipeline = Depends(get_pipeline),
) -> ChatResponse:
    """Run input guardrails, retrieval, grounded generation, and output guardrails."""
    try:
        return pipeline.handle_chat(request)
    except LLMConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except LLMProviderError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
