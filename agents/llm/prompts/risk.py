"""Risk agent prompt templates — stub (implemented in Task 8)."""
from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION  # noqa: F401


def risk_system_prompt(*, baseline_policy: str) -> str:
    raise NotImplementedError


def risk_user_prompt(*, mappings, source_identifier, document_metadata) -> str:
    raise NotImplementedError
