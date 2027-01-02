"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the Customer Support RAG Chatbot."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM configuration (Gemini via official google-genai SDK)
    llm_provider: Literal["gemini"] = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Embedding configuration
    embedding_provider: Literal["default", "openai"] = "default"
    openai_embedding_api_key: str = ""
    openai_embedding_model: str = "text-embedding-3-small"

    # Storage & data paths
    articles_dir: Path = Path("data/help_articles")
    chroma_persist_dir: Path = Path("data/chroma_db")
    chroma_collection_name: str = "help_articles"

    # Heading-aware chunking parameters
    chunk_max_chars: int = 1200
    chunk_min_chars: int = 150
    chunk_overlap_chars: int = 120

    # Retrieval & grounding parameters
    top_k_results: int = 5
    min_relevance_score: float = 0.25

    # Optional admin key protecting document upload/delete/re-index endpoints
    admin_api_key: str = ""


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
