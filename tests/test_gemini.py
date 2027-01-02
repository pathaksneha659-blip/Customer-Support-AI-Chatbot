"""Tests for the official google-genai Gemini chat client."""

from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest
from google import genai
from google.genai import errors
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


def test_chat_uses_configured_key_model_and_json_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    class FakeClient:
        def __init__(self, *, api_key: str) -> None:
            captured["api_key"] = api_key
            self.models = SimpleNamespace(generate_content=self.generate_content)

        @staticmethod
        def generate_content(**kwargs: object) -> SimpleNamespace:
            captured["request"] = kwargs
            return SimpleNamespace(text='{"ok": true}')

    monkeypatch.setattr(genai, "Client", FakeClient)
    settings = Settings(
        gemini_api_key="unit-test-key",
        gemini_model="gemini-2.5-flash",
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
    request = captured["request"]
    assert isinstance(request, dict)
    assert request["model"] == "gemini-2.5-flash"
    assert request["contents"] == "user prompt"
    config = request["config"]
    assert config.system_instruction == "system prompt"
    assert config.max_output_tokens == 200
    assert config.response_mime_type == "application/json"
    assert config.thinking_config.thinking_budget == 0


@pytest.mark.parametrize(
    ("status_code", "message"),
    [
        (401, "rejected the api key"),
        (402, "insufficient api balance"),
        (404, "model 'gemini-missing' is unavailable"),
        (429, "quota or rate limit"),
        (503, "temporarily unavailable"),
    ],
)
def test_provider_statuses_have_actionable_errors(status_code: int, message: str) -> None:
    assert message in _status_error_message(status_code, "gemini-missing").lower()


def test_api_status_errors_do_not_leak_raw_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api_error = errors.APIError(
        code=429,
        response_json={"error": {"message": "private provider details"}},
    )

    def fail_request(**_kwargs: object) -> None:
        raise api_error

    class FakeClient:
        def __init__(self, *, api_key: str) -> None:
            self.models = SimpleNamespace(generate_content=fail_request)

    monkeypatch.setattr(genai, "Client", FakeClient)
    with pytest.raises(LLMProviderError, match="quota or rate limit") as exc_info:
        chat_completion(
            Settings(gemini_api_key="unit-test-key"),
            system_prompt="system",
            user_prompt="user",
        )
    assert "private provider details" not in str(exc_info.value)


def test_connection_failure_has_actionable_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_request(**_kwargs: object) -> None:
        raise httpx.ConnectError("network unreachable")

    class FakeClient:
        def __init__(self, *, api_key: str) -> None:
            self.models = SimpleNamespace(generate_content=fail_request)

    monkeypatch.setattr(genai, "Client", FakeClient)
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
        def __init__(self, *, api_key: str) -> None:
            self.models = SimpleNamespace(
                generate_content=lambda **_kwargs: SimpleNamespace(text="  ")
            )

    monkeypatch.setattr(genai, "Client", FakeClient)
    with pytest.raises(LLMProviderError, match="empty chat completion"):
        chat_completion(
            Settings(gemini_api_key="unit-test-key"),
            system_prompt="system",
            user_prompt="user",
        )
