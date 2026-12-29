"""End-to-end Customer Support RAG pipeline with guardrails, handoff, and telemetry."""

from __future__ import annotations

import json
import math
import threading
import time
from collections.abc import Callable

from pydantic import ValidationError

from app.config import Settings, get_settings
from app.guardrails_input import InputGuardrail, get_refusal_message
from app.guardrails_output import OutputGuardrail, SAFE_FALLBACK_ANSWER
from app.handoff import LOW_CONFIDENCE_HANDOFF_REPLY, evaluate_retrieval_confidence
from app.prompts import SYSTEM_PROMPT, build_rag_user_prompt
from app.schemas import (
    ChatRequest,
    ChatResponse,
    GroundedAnswer,
    MetricsResponse,
)
from app.vectorstore import VectorStoreProtocol

LLMGeneratorFn = Callable[[str], GroundedAnswer]


def _percentile(sorted_values: list[float], pct: float) -> float:
    """Compute nearest-rank percentile for a sorted non-empty list of floats."""
    if not sorted_values:
        return 0.0
    rank = max(1, math.ceil((pct / 100.0) * len(sorted_values)))
    return round(sorted_values[rank - 1], 2)


class TelemetryStore:
    """Thread-safe in-memory telemetry collector for chat outcomes and latency."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._total_chats = 0
        self._answered_chats = 0
        self._refused_chats = 0
        self._handoff_count = 0
        self._blocked_output_count = 0
        self._latencies_ms: list[float] = []

    def record(
        self,
        *,
        refused: bool,
        handoff: bool,
        blocked_output: bool,
        latency_ms: float,
    ) -> None:
        with self._lock:
            self._total_chats += 1
            if refused:
                self._refused_chats += 1
            elif handoff:
                self._handoff_count += 1
            else:
                self._answered_chats += 1

            if blocked_output:
                self._blocked_output_count += 1

            self._latencies_ms.append(max(0.0, latency_ms))

    def snapshot(self) -> MetricsResponse:
        with self._lock:
            total = self._total_chats
            handoff_rate = round(self._handoff_count / total, 4) if total > 0 else 0.0
            sorted_latencies = sorted(self._latencies_ms)
            return MetricsResponse(
                total_chats=total,
                answered_chats=self._answered_chats,
                refused_chats=self._refused_chats,
                handoff_count=self._handoff_count,
                handoff_rate=handoff_rate,
                blocked_output_count=self._blocked_output_count,
                p50_latency_ms=_percentile(sorted_latencies, 50.0),
                p95_latency_ms=_percentile(sorted_latencies, 95.0),
            )


def _deduplicate_citations(chunks: list[RetrievedChunk], limit: int = 3) -> list[Citation]:
    seen_urls: set[str] = set()
    citations: list[Citation] = []
    for chunk in chunks:
        if not chunk.url or not chunk.title or chunk.url in seen_urls:
            continue
        seen_urls.add(chunk.url)
        citations.append(Citation(title=chunk.title, url=chunk.url))
        if len(citations) >= limit:
            break
    return citations


class SupportPipeline:
    """Orchestrates input guardrails, retrieval, grounded generation, and output guardrails."""

    def __init__(
        self,
        settings: Settings | None = None,
        vector_store: VectorStoreProtocol | None = None,
        input_guardrail: InputGuardrail | None = None,
        output_guardrail: OutputGuardrail | None = None,
        telemetry: TelemetryStore | None = None,
        llm_generator: LLMGeneratorFn | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        if vector_store is None:
            from app.vectorstore import ChromaVectorStore

            vector_store = ChromaVectorStore(settings=self._settings)
        self._vector_store = vector_store
        self._input_guardrail = input_guardrail or InputGuardrail(settings=self._settings)
        self._output_guardrail = output_guardrail or OutputGuardrail()
        self._telemetry = telemetry or TelemetryStore()
        self._llm_generator = llm_generator

    def _call_llm(self, user_prompt: str) -> GroundedAnswer:
        if self._llm_generator is not None:
            return self._llm_generator(user_prompt)

        if self._settings.llm_provider == "anthropic":
            if not self._settings.anthropic_api_key:
                raise ValueError("ANTHROPIC_API_KEY is not configured.")
            from anthropic import Anthropic

            client = Anthropic(api_key=self._settings.anthropic_api_key)
            resp = client.messages.create(
                model=self._settings.anthropic_chat_model,
                max_tokens=1024,
                temperature=0.0,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_prompt}],
            )
            raw = "".join(
                block.text for block in resp.content if getattr(block, "type", None) == "text"
            ).strip()
        else:
            if not self._settings.openai_api_key:
                raise ValueError("OPENAI_API_KEY is not configured.")
            from openai import OpenAI

            client = OpenAI(api_key=self._settings.openai_api_key)
            resp = client.chat.completions.create(
                model=self._settings.openai_chat_model,
                temperature=0.0,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
            )
            raw = (resp.choices[0].message.content or "").strip()

        try:
            return GroundedAnswer.model_validate(json.loads(raw))
        except (json.JSONDecodeError, ValidationError, TypeError):
            return GroundedAnswer(
                answer=SAFE_FALLBACK_ANSWER,
                citations=[],
                confidence="low",
                needs_handoff=True,
                handoff_summary="LLM returned malformed structured JSON.",
            )

    def handle_chat(self, request: ChatRequest) -> ChatResponse:
        """Execute the full guarded RAG chat flow and record telemetry."""
        start = time.perf_counter()

        # 1. Pre-retrieval input guardrails
        decision = self._input_guardrail.evaluate(request.message)
        if not decision.allowed:
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            self._telemetry.record(
                refused=True,
                handoff=False,
                blocked_output=False,
                latency_ms=latency_ms,
            )
            return ChatResponse(
                session_id=request.session_id,
                reply=get_refusal_message(decision),
                citations=[],
                handoff=False,
                handoff_summary=None,
                latency_ms=latency_ms,
                blocked_reason=decision.reason,
            )

        # 2. Vector retrieval & confidence / handoff check
        candidates = self._vector_store.retrieve(
            query=request.message,
            k=self._settings.top_k_results,
        )
        handoff_decision = evaluate_retrieval_confidence(
            candidates=candidates,
            min_relevance_score=self._settings.min_relevance_score,
        )

        # 3. Low-confidence retrieval -> immediate human handoff
        if handoff_decision.needs_handoff:
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            self._telemetry.record(
                refused=False,
                handoff=True,
                blocked_output=False,
                latency_ms=latency_ms,
            )
            return ChatResponse(
                session_id=request.session_id,
                reply=LOW_CONFIDENCE_HANDOFF_REPLY,
                citations=handoff_decision.fallback_citations,
                handoff=True,
                handoff_summary=handoff_decision.reason,
                latency_ms=latency_ms,
                blocked_reason=None,
            )

        relevant = handoff_decision.relevant_chunks

        # 4. Grounded LLM generation
        user_prompt = build_rag_user_prompt(
            message=request.message,
            retrieved_chunks=relevant,
            user_context=request.user_context,
        )
        draft = self._call_llm(user_prompt)

        # 5. Post-generation output guardrails
        guard_result = self._output_guardrail.inspect(draft, relevant)
        final_answer = guard_result.answer
        blocked_output = guard_result.action == "handoff_fallback"

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        self._telemetry.record(
            refused=False,
            handoff=final_answer.needs_handoff,
            blocked_output=blocked_output,
            latency_ms=latency_ms,
        )

        return ChatResponse(
            session_id=request.session_id,
            reply=final_answer.answer,
            citations=final_answer.citations,
            handoff=final_answer.needs_handoff,
            handoff_summary=final_answer.handoff_summary,
            latency_ms=latency_ms,
            blocked_reason=None,
        )
