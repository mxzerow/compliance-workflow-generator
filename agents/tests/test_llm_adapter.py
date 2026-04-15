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
