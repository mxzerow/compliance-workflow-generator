"""Interpreter agent prompt templates — stub (implemented in Task 7)."""
from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION  # noqa: F401


def interpreter_system_prompt(*, taxonomy_yaml: str) -> str:
    raise NotImplementedError


def interpreter_user_prompt(*, chunks, source_identifier, document_metadata) -> str:
    raise NotImplementedError
