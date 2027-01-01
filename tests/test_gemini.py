"""Tests for the Gemini OpenAI-compatible chat client."""

from __future__ import annotations

from types import SimpleNamespace

import httpx
import openai
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.errors import LLMConfigurationError, LLMProviderError
from app.gemini import _status_error_message, chat_completion


def test_gemini_is_the_only_configured_llm_provider() -> None:
    assert Settings().llm_provider == "gemini"
    with pytest.raises(ValidationError):
        Settings(llm_provider="deepseek")


def test_missing_gemini_key_fails_before_client_creation() -> None:
    with pytest.raises(LLMConfigurationError, match="GEMINI_API_KEY"):
        chat_completion(Settings(gemini_api_key=""), system_prompt="system", user_prompt="user")


def test_chat_uses_configured_key_url_model_and_json_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    class FakeClient:
        def __init__(self, *, api_key: str, base_url: str) -> None:
            captured["api_key"] = api_key
            captured["base_url"] = base_url
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self.create),
            )

        @staticmethod
        def create(**kwargs: object) -> SimpleNamespace:
            captured["request"] = kwargs
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))]
            )

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    settings = Settings(
        gemini_api_key="unit-test-key",
        gemini_base_url="https://gemini.example.test/openai/",
        gemini_model="unit-test-model",
    )

    result = chat_completion(
        settings,
        system_prompt="system prompt",
        user_prompt="user prompt",
        max_tokens=200,
        json_mode=True,
    )

    assert result == '{"ok": true}'
    assert captured["api_key"] == "unit-test-key"
    assert captured["base_url"] == "https://gemini.example.test/openai/"
    request = captured["request"]
    assert isinstance(request, dict)
    assert request["model"] == "unit-test-model"
    assert request["max_tokens"] == 200
    assert request["response_format"] == {"type": "json_object"}


@pytest.mark.parametrize(
    ("status_code", "message"),
    [
        (401, "rejected the api key"),
        (402, "insufficient api balance"),
        (404, "model is unavailable"),
        (429, "quota or rate limit"),
        (503, "temporarily unavailable"),
    ],
)
def test_provider_statuses_have_actionable_errors(status_code: int, message: str) -> None:
    assert message in _status_error_message(status_code).lower()


def test_api_status_errors_do_not_leak_raw_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/openai/")
    response = httpx.Response(status_code=429, request=request)
    api_error = openai.APIStatusError("private provider details", response=response, body=None)

    def fail_request(**_kwargs: object) -> None:
        raise api_error

    class FakeClient:
        def __init__(self, *, api_key: str, base_url: str) -> None:
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=fail_request))

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    with pytest.raises(LLMProviderError, match="quota or rate limit") as exc_info:
        chat_completion(
            Settings(gemini_api_key="unit-test-key"),
            system_prompt="system",
            user_prompt="user",
        )
    assert "private provider details" not in str(exc_info.value)


def test_connection_failure_has_actionable_error(monkeypatch: pytest.MonkeyPatch) -> None:
    request = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/openai/")
    api_error = openai.APIConnectionError(request=request)

    def fail_request(**_kwargs: object) -> None:
        raise api_error

    class FakeClient:
        def __init__(self, *, api_key: str, base_url: str) -> None:
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=fail_request))

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    with pytest.raises(LLMProviderError, match="Could not connect"):
        chat_completion(
            Settings(gemini_api_key="unit-test-key"),
            system_prompt="system",
            user_prompt="user",
        )


def test_empty_completion_is_an_explicit_provider_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeClient:
        def __init__(self, *, api_key: str, base_url: str) -> None:
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(
                    create=lambda **_kwargs: SimpleNamespace(
                        choices=[SimpleNamespace(message=SimpleNamespace(content="  "))]
                    )
                )
            )

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    with pytest.raises(LLMProviderError, match="empty chat completion"):
        chat_completion(
            Settings(gemini_api_key="unit-test-key"),
            system_prompt="system",
            user_prompt="user",
        )