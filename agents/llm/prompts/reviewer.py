"""Reviewer agent prompt templates — stub (implemented in Task 8)."""
from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION  # noqa: F401


def reviewer_system_prompt(*, taxonomy_yaml: str) -> str:
    raise NotImplementedError


def reviewer_user_prompt(*, mappings, conflicts, clarifications, source_identifier, document_metadata) -> str:
    raise NotImplementedError
