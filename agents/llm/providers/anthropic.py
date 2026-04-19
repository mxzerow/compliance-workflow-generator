"""Anthropic Claude provider adapter."""
from __future__ import annotations

import anthropic

from agents.llm.adapter import LLMError

_DEFAULT_MODEL = "claude-3-5-sonnet-20241022"
_MAX_TOKENS = 4096


class AnthropicAdapter:
    """LLM adapter for Anthropic Claude models."""

    def __init__(self, *, api_key: str, model: str | None = None) -> None:
        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model or _DEFAULT_MODEL

    @property
    def provider(self) -> str:
        return "anthropic"

    @property
    def model(self) -> str:
        return self._model

    def complete(self, *, system: str, user: str, temperature: float = 0.0) -> str:
        """Call the Anthropic Messages API and return the response text.

        Raises:
            LLMError: Wraps any anthropic.APIError.
        """
        try:
            response = self._client.messages.create(
                model=self._model,
                max_tokens=_MAX_TOKENS,
                temperature=temperature,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            return response.content[0].text
        except anthropic.APIError as exc:
            raise LLMError(f"Anthropic API error: {exc}") from exc
