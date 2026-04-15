"""OpenAI GPT provider adapter."""
from __future__ import annotations

import openai as openai_lib

from agents.llm.adapter import LLMError

_DEFAULT_MODEL = "gpt-4o"


class OpenAIAdapter:
    """LLM adapter for OpenAI chat completion models."""

    def __init__(self, *, api_key: str, model: str | None = None) -> None:
        self._client = openai_lib.OpenAI(api_key=api_key)
        self._model = model or _DEFAULT_MODEL

    @property
    def provider(self) -> str:
        return "openai"

    @property
    def model(self) -> str:
        return self._model

    def complete(self, *, system: str, user: str, temperature: float = 0.0) -> str:
        """Call the OpenAI Chat Completions API and return the response text.

        Returns empty string if the model returns a null content field.

        Raises:
            LLMError: Wraps any openai.OpenAIError.
        """
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                temperature=temperature,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
            return response.choices[0].message.content or ""
        except openai_lib.OpenAIError as exc:
            raise LLMError(f"OpenAI API error: {exc}") from exc
