"""Scanner agent prompt templates.

The Scanner extracts document metadata:
  effective_dates, jurisdiction, issuing_authority, is_draft, is_amendment,
  amends_regulation, cross_references, warnings
"""
from __future__ import annotations

from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION

_SYSTEM = (
    "You are a regulatory document scanner. Your role is to extract structured "
    "metadata from regulatory document text.\n\n"
    + GROUNDING_INSTRUCTION
    + "\n\n"
    + JSON_FORMAT_INSTRUCTION
    + "\n\n"
    "Return a JSON object with this exact schema:\n"
    "{\n"
    '  "effective_dates": [\n'
    '    {"sections": "<section range or \'all\'>", "date": "<YYYY-MM-DD>"}\n'
    "  ],\n"
    '  "jurisdiction": "<state abbreviation, country code, or \'federal\'>",\n'
    '  "issuing_authority": "<name of the issuing agency or body>",\n'
    '  "is_draft": <true|false>,\n'
    '  "is_amendment": <true|false>,\n'
    '  "amends_regulation": "<name/number of amended regulation, or null>",\n'
    '  "cross_references": ["<citation text of each external regulation referenced>"],\n'
    '  "warnings": ["<anomaly description: past date, missing authority, draft, etc.>"]\n'
    "}\n\n"
    "Rules:\n"
    "- effective_dates: List every date that governs when requirements take effect. "
    "Use YYYY-MM-DD. If a section has its own date, list it separately.\n"
    "- jurisdiction: Use standard abbreviations (e.g., MN, CA, federal).\n"
    "- is_draft: true if document contains 'DRAFT', 'PROPOSED', or 'FOR COMMENT'.\n"
    "- is_amendment: true if document modifies an existing regulation "
    "('amends', 'replaces section', 'adds subsection').\n"
    "- cross_references: Only external regulations, not sections within this document.\n"
    "- warnings: Flag past effective dates, missing authority, draft status, "
    "or any structural anomaly."
)


def scanner_system_prompt() -> str:
    """Return the Scanner agent system prompt."""
    return _SYSTEM


def scanner_user_prompt(*, chunks: list[str], source_identifier: str) -> str:
    """Return the Scanner agent user prompt with document chunks embedded.

    Args:
        chunks: Document text chunks to analyse.
        source_identifier: Filename or URL of the source document.

    Returns:
        Formatted user prompt string.
    """
    if chunks:
        chunks_text = "\n\n---\n\n".join(
            f"[Chunk {i + 1}]\n{chunk}" for i, chunk in enumerate(chunks)
        )
    else:
        chunks_text = "(no chunks provided)"

    return (
        f"Source document: {source_identifier}\n\n"
        f"Document chunks to analyse:\n\n{chunks_text}"
    )
