"""Clarification agent prompt templates.

The Clarification agent converts unknown/ambiguous values from the Interpreter
into structured questions for HR professionals.
"""
from __future__ import annotations

from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION

_SYSTEM = (
    "You are a compliance clarification specialist. Your role is to convert a list "
    "of unknown or ambiguous values from a regulatory mapping into structured "
    "clarification questions for HR professionals.\n\n"
    + GROUNDING_INSTRUCTION
    + "\n\n"
    + JSON_FORMAT_INSTRUCTION
    + "\n\n"
    "RULES:\n"
    "1. Create one clarification question per unknown value.\n"
    "2. question_type:\n"
    "   - 'single_choice': exactly one answer from a fixed list\n"
    "   - 'multi_choice': one or more answers from a fixed list\n"
    "   - 'free_text': open-ended (use only when no fixed set applies)\n"
    "3. For employee classification questions, always use 'multi_choice' with "
    "options from the fixed set: all, full_time_exempt, full_time_nonexempt, "
    "part_time, seasonal, temporary, contractor, intern.\n"
    "4. options: Pre-populate with choices from the document and HCM defaults. "
    "Leave [] only for free_text questions.\n"
    "5. context_excerpt: Exact quote from the document that surfaced the ambiguity.\n"
    "6. Every question is skippable (skippable is always true).\n\n"
    "Return a JSON object:\n"
    "{\n"
    '  "clarifications": [\n'
    "    {\n"
    '      "parameter": "<name of the missing value, e.g. applies_to.classifications>",\n'
    '      "context_excerpt": "<exact quote from document>",\n'
    '      "source_identifier": "<filename or URL>",\n'
    '      "page": <integer or null>,\n'
    '      "section": "<section identifier or null>",\n'
    '      "question_type": "<single_choice|multi_choice|free_text>",\n'
    '      "options": ["<option>"],\n'
    '      "skippable": true\n'
    "    }\n"
    "  ]\n"
    "}"
)


def clarification_system_prompt() -> str:
    """Return the Clarification agent system prompt."""
    return _SYSTEM


def clarification_user_prompt(
    *,
    unknowns: list[str],
    source_identifier: str,
    mappings: list[dict],
) -> str:
    """Return the Clarification agent user prompt.

    Args:
        unknowns: Unknown/ambiguous value descriptions collected by the Interpreter.
        source_identifier: Source document filename or URL.
        mappings: Interpreter mappings (for context).

    Returns:
        Formatted user prompt string.
    """
    if unknowns:
        unknowns_text = "\n".join(f"- {u}" for u in unknowns)
    else:
        unknowns_text = "(none — no clarification questions needed)"

    mapping_summary = "\n".join(
        f"- {m.get('requirement', '')} → "
        f"{m.get('object_class', '')} {m.get('operation_type', '')}"
        for m in mappings
    )
    if not mapping_summary:
        mapping_summary = "(no mappings)"

    return (
        f"Source document: {source_identifier}\n\n"
        f"Unknown or ambiguous values requiring clarification:\n{unknowns_text}\n\n"
        f"Interpreter mapping context:\n{mapping_summary}"
    )
