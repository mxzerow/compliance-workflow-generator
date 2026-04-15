"""Google Gemini provider adapter."""
from __future__ import annotations

import google.generativeai as genai

from agents.llm.adapter import LLMError

_DEFAULT_MODEL = "gemini-1.5-pro"


class GoogleAdapter:
    """LLM adapter for Google Gemini models.

    System and user prompts are concatenated with a clear separator, since
    Gemini's system_instruction support varies across SDK versions.
    """

    def __init__(self, *, api_key: str, model: str | None = None) -> None:
        genai.configure(api_key=api_key)
        self._model_name = model or _DEFAULT_MODEL

    @property
    def provider(self) -> str:
        return "google"

    @property
    def model(self) -> str:
        return self._model_name

    def complete(self, *, system: str, user: str, temperature: float = 0.0) -> str:
        """Call the Gemini GenerativeModel API and return the response text.

        System and user prompts are joined with a labelled separator so the
        model sees them as a single structured prompt.

        Raises:
            LLMError: Wraps any exception from the Gemini SDK.
        """
        try:
            generation_config = genai.types.GenerationConfig(temperature=temperature)
            model = genai.GenerativeModel(self._model_name)
            full_prompt = f"[SYSTEM INSTRUCTION]\n{system}\n\n[USER MESSAGE]\n{user}"
            response = model.generate_content(
                full_prompt,
                generation_config=generation_config,
            )
            return response.text
        except Exception as exc:
            raise LLMError(f"Google Gemini API error: {exc}") from exc
