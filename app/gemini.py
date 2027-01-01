"""Gemini chat completions through Google's OpenAI-compatible API."""

from __future__ import annotations

from typing import Any

from app.config import Settings
from app.errors import LLMConfigurationError, LLMProviderError


def _status_error_message(status_code: int) -> str:
    if status_code in {401, 403}:
        return "Gemini rejected the API key or account access. Check GEMINI_API_KEY."
    if status_code == 402:
        return "The Gemini account has insufficient API balance."
    if status_code == 404:
        return "The configured Gemini model is unavailable. Check GEMINI_MODEL."
    if status_code == 429:
        return "Gemini quota or rate limit reached. Please retry later."
    if status_code >= 500:
        return "The Gemini API is temporarily unavailable."
    return f"The Gemini API rejected the request (HTTP {status_code})."


def chat_completion(
    settings: Settings,
    *,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int | None = None,
    json_mode: bool = False,
) -> str:
    """Call the configured Gemini model and return non-empty message content."""
    if not settings.gemini_api_key.strip():
        raise LLMConfigurationError("GEMINI_API_KEY is not configured.")

    try:
        from openai import APIConnectionError, APIError, APIStatusError, OpenAI
    except ImportError as exc:
        raise LLMConfigurationError(
            "The openai package is required as the Gemini API client."
        ) from exc

    client = OpenAI(
        api_key=settings.gemini_api_key,
        base_url=settings.gemini_base_url,
    )
    request: dict[str, Any] = {
        "model": settings.gemini_model,
        "temperature": 0.0,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if max_tokens is not None:
        request["max_tokens"] = max_tokens
    if json_mode:
        request["response_format"] = {"type": "json_object"}

    try:
        response = client.chat.completions.create(**request)
    except APIConnectionError as exc:
        raise LLMProviderError("Could not connect to the Gemini API.") from exc
    except APIStatusError as exc:
        raise LLMProviderError(_status_error_message(exc.status_code)) from exc
    except APIError as exc:
        raise LLMProviderError("The Gemini API could not complete the request.") from exc

    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError, TypeError) as exc:
        raise LLMProviderError("Gemini returned an invalid chat completion response.") from exc

    if not isinstance(content, str) or not content.strip():
        raise LLMProviderError("Gemini returned an empty chat completion.")
    return content.strip()