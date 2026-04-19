"""Provider-agnostic LLM adapter protocol and factory.

Usage:
    from agents.llm import get_llm
    llm = get_llm(settings)
    text = llm.complete(system="You are ...", user="Analyse this ...")
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from agents.config import Settings


class LLMError(Exception):
    """Raised when any LLM provider call fails."""


@runtime_checkable
class LLMAdapter(Protocol):
    """Common interface implemented by every provider adapter."""

    @property
    def provider(self) -> str:
        """Provider identifier, e.g. 'anthropic'."""
        ...

    @property
    def model(self) -> str:
        """Model name used for API calls."""
        ...

    def complete(self, *, system: str, user: str, temperature: float = 0.0) -> str:
        """Send a completion request and return the response text.

        Args:
            system: System-role prompt (grounding instructions + task definition).
            user: User-role message (document context + task input).
            temperature: Sampling temperature. Default 0.0 = deterministic.

        Returns:
            The model's text response.

        Raises:
            LLMError: If the provider returns an error response.
        """
        ...


def get_llm(settings: "Settings") -> LLMAdapter:
    """Instantiate the correct LLM adapter from settings.

    Provider is selected by ``settings.llm_provider`` (case-insensitive).
    Model defaults to the provider's recommended model when ``settings.llm_model``
    is empty.

    Raises:
        ValueError: If ``llm_provider`` is not 'anthropic', 'openai', or 'google'.
    """
    provider = settings.llm_provider.lower()
    model: str | None = settings.llm_model or None  # "" → use provider default

    if provider == "anthropic":
        from agents.llm.providers.anthropic import AnthropicAdapter
        return AnthropicAdapter(api_key=settings.llm_api_key, model=model)
    elif provider == "openai":
        from agents.llm.providers.openai import OpenAIAdapter
        return OpenAIAdapter(api_key=settings.llm_api_key, model=model)
    elif provider == "google":
        from agents.llm.providers.google import GoogleAdapter
        return GoogleAdapter(api_key=settings.llm_api_key, model=model)
    else:
        raise ValueError(
            f"Unknown LLM provider: {provider!r}. "
            "Must be one of: anthropic, openai, google"
        )
