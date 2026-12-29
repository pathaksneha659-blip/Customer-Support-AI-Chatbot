"""Grounded RAG pipeline using ChromaDB retrieval and OpenAI or Anthropic LLMs."""

from __future__ import annotations

from app.config import Settings
from app.models import ChatResponse, Citation
from app.vectorstore import RetrievedChunk, VectorStore

SYSTEM_PROMPT = """You are a grounded customer support assistant for AcmeSaaS.
Answer the user's question ONLY using the provided Help Center context excerpts.

Rules:
1. Never invent policies, pricing, timelines, URLs, or product capabilities not explicitly stated in the context.
2. Cite supporting sources inline using bracketed numbers like [1], [2] that correspond to the provided context blocks.
3. If the context does not contain enough information to answer the question, state clearly that you do not have that information in the help center and suggest contacting support@acmesaas.example.com.
4. Keep answers concise, accurate, and directly actionable."""

NO_CONTEXT_ANSWER = (
    "I couldn't find relevant information in the AcmeSaaS Help Center to answer your question. "
    "Please contact our support team at support@acmesaas.example.com for further assistance."
)


class RAGService:
    """Coordinates retrieval, prompt grounding, and LLM generation."""

    def __init__(self, settings: Settings, vector_store: VectorStore) -> None:
        self._settings = settings
        self._vector_store = vector_store

    def _build_context_prompt(self, question: str, chunks: list[RetrievedChunk]) -> str:
        blocks: list[str] = []
        for idx, chunk in enumerate(chunks, start=1):
            meta = chunk.metadata
            blocks.append(
                f"[{idx}] Title: {meta.get('title', 'Unknown')}\n"
                f"Category: {meta.get('category', '')} | Updated: {meta.get('updated_at', '')}\n"
                f"URL: {meta.get('url', '')}\n"
                f"Section: {meta.get('heading_path', meta.get('section_heading', ''))}\n"
                f"Content:\n{chunk.text}"
            )
        context = "\n\n---\n\n".join(blocks)
        return f"Help Center Context:\n{context}\n\nCustomer Question: {question}"

    def _call_openai(self, user_prompt: str) -> str:
        if not self._settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is not configured")
        from openai import OpenAI

        client = OpenAI(api_key=self._settings.openai_api_key)
        response = client.chat.completions.create(
            model=self._settings.openai_chat_model,
            temperature=0.0,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
        content = response.choices[0].message.content
        return (content or "").strip()

    def _call_anthropic(self, user_prompt: str) -> str:
        if not self._settings.anthropic_api_key:
            raise ValueError("ANTHROPIC_API_KEY is not configured")
        from anthropic import Anthropic

        client = Anthropic(api_key=self._settings.anthropic_api_key)
        response = client.messages.create(
            model=self._settings.anthropic_chat_model,
            max_tokens=1024,
            temperature=0.0,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
        )
        text_parts = [
            block.text for block in response.content if getattr(block, "type", None) == "text"
        ]
        return "\n".join(text_parts).strip()

    def _generate_answer(self, user_prompt: str) -> tuple[str, str]:
        if self._settings.llm_provider == "anthropic":
            return self._call_anthropic(user_prompt), self._settings.anthropic_chat_model
        return self._call_openai(user_prompt), self._settings.openai_chat_model

    def answer(
        self,
        question: str,
        category: str | None = None,
        top_k: int | None = None,
    ) -> ChatResponse:
        """Retrieve relevant help-center chunks and generate a grounded response."""
        k = top_k or self._settings.top_k_results
        candidates = self._vector_store.retrieve(query=question, k=k, category=category)
        relevant = [
            c for c in candidates if c.relevance_score >= self._settings.min_relevance_score
        ]

        active_model = (
            self._settings.anthropic_chat_model
            if self._settings.llm_provider == "anthropic"
            else self._settings.openai_chat_model
        )

        if not relevant:
            return ChatResponse(
                answer=NO_CONTEXT_ANSWER,
                citations=[],
                grounded=False,
                provider=self._settings.llm_provider,
                model=active_model,
            )

        user_prompt = self._build_context_prompt(question=question, chunks=relevant)
        answer_text, model_used = self._generate_answer(user_prompt)

        citations = [
            Citation(
                title=str(chunk.metadata.get("title", "")),
                url=str(chunk.metadata.get("url", "")),
                category=str(chunk.metadata.get("category", "")),
                section_heading=str(chunk.metadata.get("section_heading", "")),
                updated_at=str(chunk.metadata.get("updated_at", "")),
                relevance_score=chunk.relevance_score,
                snippet=chunk.text[:240].strip(),
            )
            for chunk in relevant
        ]

        return ChatResponse(
            answer=answer_text,
            citations=citations,
            grounded=True,
            provider=self._settings.llm_provider,
            model=model_used,
        )
