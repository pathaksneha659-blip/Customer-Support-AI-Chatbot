"""Gemini chat completions using the official google-genai SDK."""

from __future__ import annotations

import httpx

from app.config import Settings
from app.errors import LLMConfigurationError, LLMProviderError


def _status_error_message(status_code: int | None, model: str = "gemini-2.5-flash") -> str:
    if status_code in {401, 403}:
        return "Gemini rejected the API key or account access. Check GEMINI_API_KEY."
    if status_code == 402:
        return "The Gemini account has insufficient API balance."
    if status_code == 404:
        return (
            f"The configured Gemini model '{model}' is unavailable. "
            "Check GEMINI_MODEL (supported examples: gemini-2.5-flash, gemini-2.5-flash-lite)."
        )
    if status_code == 429:
        return "Gemini quota or rate limit reached. Please retry later."
    if status_code is not None and status_code >= 500:
        return "The Gemini API is temporarily unavailable."
    if status_code is not None:
        return f"The Gemini API rejected the request (HTTP {status_code})."
    return "The Gemini API could not complete the request."


def chat_completion(
    settings: Settings,
    *,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int | None = None,
    json_mode: bool = False,
) -> str:
    """Call the configured Gemini model via google-genai and return non-empty text."""
    api_key = settings.gemini_api_key.strip()
    if not api_key:
        raise LLMConfigurationError("GEMINI_API_KEY is not configured.")

    try:
        from google import genai
        from google.genai import errors, types
    except ImportError as exc:
        raise LLMConfigurationError(
            "The google-genai package is required as the Gemini API client."
        ) from exc

    config_kwargs: dict[str, object] = {
        "system_instruction": system_prompt,
        "temperature": 0.0,
    }
    if max_tokens is not None:
        config_kwargs["max_output_tokens"] = max_tokens
    if json_mode:
        config_kwargs["response_mime_type"] = "application/json"
        if "2.5-flash" in settings.gemini_model.lower():
            config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)

    config = types.GenerateContentConfig(**config_kwargs)
    client = genai.Client(api_key=api_key)

    try:
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=user_prompt,
            config=config,
        )
    except errors.APIError as exc:
        status_code = getattr(exc, "code", None)
        raise LLMProviderError(_status_error_message(status_code, settings.gemini_model)) from exc
    except (httpx.RequestError, ConnectionError, TimeoutError, OSError) as exc:
        raise LLMProviderError("Could not connect to the Gemini API.") from exc

    try:
        content = response.text
    except (AttributeError, ValueError, TypeError) as exc:
        raise LLMProviderError("Gemini returned an invalid chat completion response.") from exc

    if not isinstance(content, str) or not content.strip():
        raise LLMProviderError("Gemini returned an empty chat completion.")
    return content.strip()
