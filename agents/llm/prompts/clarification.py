"""Clarification agent prompt templates — stub (implemented in Task 7)."""
from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION  # noqa: F401


def clarification_system_prompt() -> str:
    raise NotImplementedError


def clarification_user_prompt(*, unknowns, source_identifier, mappings) -> str:
    raise NotImplementedError
