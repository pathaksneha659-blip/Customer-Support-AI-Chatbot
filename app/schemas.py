"""Pydantic v2 schemas for the Customer Support RAG Chatbot."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

GuardrailCategory = Literal[
    "safe",
    "off_topic",
    "unsafe",
    "prompt_injection",
    "pii_request",
]

ConfidenceLevel = Literal["high", "medium", "low"]


class UserContext(BaseModel):
    """Optional non-sensitive user/session context passed by the client."""

    model_config = ConfigDict(extra="allow")

    plan_tier: str | None = Field(
        default=None,
        description="Customer's subscription tier (e.g., Starter, Growth, Enterprise).",
    )
    locale: str | None = Field(
        default="en-US",
        description="Preferred response language/locale.",
    )
    current_page: str | None = Field(
        default=None,
        description="App route or help-center page where the user opened chat.",
    )


class ChatRequest(BaseModel):
    """Incoming customer support chat request."""

    model_config = ConfigDict(str_strip_whitespace=True)

    session_id: str = Field(..., min_length=1, max_length=128)
    message: str = Field(..., min_length=1, max_length=4000)
    user_context: UserContext | dict[str, Any] | None = Field(
        default=None,
        description="Optional non-sensitive context about the user or session.",
    )


class Citation(BaseModel):
    """Source article reference supporting a grounded answer."""

    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(..., min_length=1)
    url: str = Field(..., min_length=1)


class GuardrailDecision(BaseModel):
    """Result of pre-flight input safety and scope classification."""

    allowed: bool
    reason: str = Field(..., min_length=1)
    category: GuardrailCategory


class GroundedAnswer(BaseModel):
    """Structured JSON output expected from the RAG LLM."""

    answer: str = Field(..., min_length=1)
    citations: list[Citation] = Field(default_factory=list)
    confidence: ConfidenceLevel
    needs_handoff: bool = False
    handoff_summary: str | None = None


class ChatResponse(BaseModel):
    """Final API response returned to the customer support client."""

    session_id: str = Field(..., min_length=1)
    reply: str = Field(..., min_length=1)
    citations: list[Citation] = Field(default_factory=list)
    handoff: bool = False
    handoff_summary: str | None = None
    latency_ms: float = Field(..., ge=0.0)
    blocked_reason: str | None = None


class MetricsResponse(BaseModel):
    """Operational telemetry returned by GET /metrics."""

    total_chats: int = Field(..., ge=0)
    answered_chats: int = Field(..., ge=0)
    refused_chats: int = Field(..., ge=0)
    handoff_count: int = Field(..., ge=0)
    handoff_rate: float = Field(..., ge=0.0, le=1.0)
    blocked_output_count: int = Field(..., ge=0)
    p50_latency_ms: float = Field(..., ge=0.0)
    p95_latency_ms: float = Field(..., ge=0.0)
