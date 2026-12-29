"""FastAPI entrypoint for the Grounded Customer Support RAG Chatbot."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app.config import Settings, get_settings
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

_UI_PATH = Path(__file__).resolve().parent.parent / "static" / "index.html"


@app.get("/ui", include_in_schema=False)
def serve_ui() -> FileResponse:
    """Serve the single-file customer support chat UI."""
    return FileResponse(_UI_PATH, media_type="text/html")


@lru_cache
def get_telemetry() -> TelemetryStore:
    """Return a singleton TelemetryStore shared across requests."""
    return TelemetryStore()


def get_vector_store(settings: Settings = Depends(get_settings)) -> VectorStore:
    return VectorStore(settings)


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


@app.post("/ingest", response_model=IngestResponse)
def ingest(
    settings: Settings = Depends(get_settings),
    vector_store: VectorStore = Depends(get_vector_store),
) -> IngestResponse:
    """Chunk and index all Markdown articles from the configured articles directory."""
    try:
        return ingest_articles(settings=settings, vector_store=vector_store)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@app.post("/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    pipeline: SupportPipeline = Depends(get_pipeline),
) -> ChatResponse:
    """Run input guardrails, retrieval, grounded generation, and output guardrails."""
    try:
        return pipeline.handle_chat(request)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
