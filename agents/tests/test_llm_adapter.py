"""Tests for the LLM adapter factory and provider implementations."""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from agents.llm.adapter import LLMError, get_llm


def _settings(provider: str, model: str = "") -> MagicMock:
    s = MagicMock()
    s.llm_provider = provider
    s.llm_api_key = "test-api-key"
    s.llm_model = model
    return s


# ── Factory ───────────────────────────────────────────────────────────────────

def test_get_llm_raises_for_unknown_provider():
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        get_llm(_settings("badprovider"))


def test_get_llm_raises_for_empty_provider():
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        get_llm(_settings(""))


def test_llm_error_is_exception():
    err = LLMError("something went wrong")
    assert isinstance(err, Exception)
    assert str(err) == "something went wrong"


# ── AnthropicAdapter ──────────────────────────────────────────────────────────

from agents.llm.providers.anthropic import AnthropicAdapter


def test_anthropic_adapter_provider_name():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        m.Anthropic.return_value = MagicMock()
        adapter = AnthropicAdapter(api_key="k")
    assert adapter.provider == "anthropic"


def test_anthropic_adapter_uses_default_model():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        m.Anthropic.return_value = MagicMock()
        adapter = AnthropicAdapter(api_key="k")
    assert adapter.model == "claude-3-5-sonnet-20241022"


def test_anthropic_adapter_uses_override_model():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        m.Anthropic.return_value = MagicMock()
        adapter = AnthropicAdapter(api_key="k", model="claude-3-opus-20240229")
    assert adapter.model == "claude-3-opus-20240229"


def test_anthropic_complete_returns_text():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        mock_client = MagicMock()
        m.Anthropic.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="Scanner result")]
        mock_client.messages.create.return_value = mock_response

        adapter = AnthropicAdapter(api_key="test-key")
        result = adapter.complete(system="You are helpful.", user="Hello")

    assert result == "Scanner result"


def test_anthropic_complete_passes_correct_params():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        mock_client = MagicMock()
        m.Anthropic.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="ok")]
        mock_client.messages.create.return_value = mock_response

        adapter = AnthropicAdapter(api_key="test-key")
        adapter.complete(system="sys", user="usr", temperature=0.2)

    mock_client.messages.create.assert_called_once_with(
        model="claude-3-5-sonnet-20241022",
        max_tokens=4096,
        temperature=0.2,
        system="sys",
        messages=[{"role": "user", "content": "usr"}],
    )


def test_anthropic_complete_raises_llm_error_on_api_error():
    class FakeAPIError(Exception):
        pass

    with patch("agents.llm.providers.anthropic.anthropic") as m:
        mock_client = MagicMock()
        m.Anthropic.return_value = mock_client
        m.APIError = FakeAPIError
        mock_client.messages.create.side_effect = FakeAPIError("rate limit")

        adapter = AnthropicAdapter(api_key="test-key")
        with pytest.raises(LLMError, match="Anthropic API error"):
            adapter.complete(system="sys", user="usr")


def test_get_llm_returns_anthropic_adapter():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        m.Anthropic.return_value = MagicMock()
        adapter = get_llm(_settings("anthropic"))
    assert adapter.provider == "anthropic"


def test_get_llm_anthropic_case_insensitive():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        m.Anthropic.return_value = MagicMock()
        adapter = get_llm(_settings("ANTHROPIC"))
    assert adapter.provider == "anthropic"


def test_get_llm_anthropic_passes_model_override():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        m.Anthropic.return_value = MagicMock()
        adapter = get_llm(_settings("anthropic", model="claude-3-haiku-20240307"))
    assert adapter.model == "claude-3-haiku-20240307"


# ── OpenAIAdapter ─────────────────────────────────────────────────────────────

from agents.llm.providers.openai import OpenAIAdapter


def test_openai_adapter_provider_name():
    with patch("agents.llm.providers.openai.openai_lib") as m:
        m.OpenAI.return_value = MagicMock()
        adapter = OpenAIAdapter(api_key="k")
    assert adapter.provider == "openai"


def test_openai_adapter_uses_default_model():
    with patch("agents.llm.providers.openai.openai_lib") as m:
        m.OpenAI.return_value = MagicMock()
        adapter = OpenAIAdapter(api_key="k")
    assert adapter.model == "gpt-4o"


def test_openai_adapter_uses_override_model():
    with patch("agents.llm.providers.openai.openai_lib") as m:
        m.OpenAI.return_value = MagicMock()
        adapter = OpenAIAdapter(api_key="k", model="gpt-4-turbo")
    assert adapter.model == "gpt-4-turbo"


def test_openai_complete_returns_text():
    with patch("agents.llm.providers.openai.openai_lib") as m:
        mock_client = MagicMock()
        m.OpenAI.return_value = mock_client
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content="GPT result"))]
        mock_client.chat.completions.create.return_value = mock_response

        adapter = OpenAIAdapter(api_key="test-key")
        result = adapter.complete(system="You are helpful.", user="Hello")

    assert result == "GPT result"


def test_openai_complete_passes_correct_params():
    with patch("agents.llm.providers.openai.openai_lib") as m:
        mock_client = MagicMock()
        m.OpenAI.return_value = mock_client
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content="ok"))]
        mock_client.chat.completions.create.return_value = mock_response

        adapter = OpenAIAdapter(api_key="test-key")
        adapter.complete(system="sys", user="usr", temperature=0.1)

    mock_client.chat.completions.create.assert_called_once_with(
        model="gpt-4o",
        temperature=0.1,
        messages=[
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "usr"},
        ],
    )


def test_openai_complete_handles_none_content():
    with patch("agents.llm.providers.openai.openai_lib") as m:
        mock_client = MagicMock()
        m.OpenAI.return_value = mock_client
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content=None))]
        mock_client.chat.completions.create.return_value = mock_response

        adapter = OpenAIAdapter(api_key="test-key")
        result = adapter.complete(system="sys", user="usr")

    assert result == ""


def test_openai_complete_raises_llm_error_on_api_error():
    class FakeOpenAIError(Exception):
        pass

    with patch("agents.llm.providers.openai.openai_lib") as m:
        mock_client = MagicMock()
        m.OpenAI.return_value = mock_client
        m.OpenAIError = FakeOpenAIError
        mock_client.chat.completions.create.side_effect = FakeOpenAIError("timeout")

        adapter = OpenAIAdapter(api_key="test-key")
        with pytest.raises(LLMError, match="OpenAI API error"):
            adapter.complete(system="sys", user="usr")


def test_get_llm_returns_openai_adapter():
    with patch("agents.llm.providers.openai.openai_lib") as m:
        m.OpenAI.return_value = MagicMock()
        adapter = get_llm(_settings("openai"))
    assert adapter.provider == "openai"


# ── GoogleAdapter ─────────────────────────────────────────────────────────────

from agents.llm.providers.google import GoogleAdapter


def test_google_adapter_provider_name():
    with patch("agents.llm.providers.google.genai"):
        adapter = GoogleAdapter(api_key="k")
    assert adapter.provider == "google"


def test_google_adapter_uses_default_model():
    with patch("agents.llm.providers.google.genai"):
        adapter = GoogleAdapter(api_key="k")
    assert adapter.model == "gemini-1.5-pro"


def test_google_adapter_uses_override_model():
    with patch("agents.llm.providers.google.genai"):
        adapter = GoogleAdapter(api_key="k", model="gemini-1.5-flash")
    assert adapter.model == "gemini-1.5-flash"


def test_google_configure_called_with_api_key():
    with patch("agents.llm.providers.google.genai") as m:
        GoogleAdapter(api_key="my-api-key")
    m.configure.assert_called_once_with(api_key="my-api-key")


def test_google_complete_returns_text():
    with patch("agents.llm.providers.google.genai") as m:
        mock_model_instance = MagicMock()
        m.GenerativeModel.return_value = mock_model_instance
        mock_response = MagicMock()
        mock_response.text = "Gemini result"
        mock_model_instance.generate_content.return_value = mock_response

        adapter = GoogleAdapter(api_key="test-key")
        result = adapter.complete(system="You are helpful.", user="Hello")

    assert result == "Gemini result"


def test_google_complete_sends_system_and_user():
    with patch("agents.llm.providers.google.genai") as m:
        mock_model_instance = MagicMock()
        m.GenerativeModel.return_value = mock_model_instance
        mock_response = MagicMock()
        mock_response.text = "ok"
        mock_model_instance.generate_content.return_value = mock_response

        adapter = GoogleAdapter(api_key="test-key")
        adapter.complete(system="SYSTEM TEXT", user="USER TEXT")

    call_args = mock_model_instance.generate_content.call_args
    prompt_arg = call_args[0][0]  # first positional arg
    assert "SYSTEM TEXT" in prompt_arg
    assert "USER TEXT" in prompt_arg


def test_google_complete_raises_llm_error_on_exception():
    with patch("agents.llm.providers.google.genai") as m:
        mock_model_instance = MagicMock()
        m.GenerativeModel.return_value = mock_model_instance
        mock_model_instance.generate_content.side_effect = RuntimeError("quota exceeded")

        adapter = GoogleAdapter(api_key="test-key")
        with pytest.raises(LLMError, match="Google Gemini API error"):
            adapter.complete(system="sys", user="usr")


def test_get_llm_returns_google_adapter():
    with patch("agents.llm.providers.google.genai"):
        adapter = get_llm(_settings("google"))
    assert adapter.provider == "google"
