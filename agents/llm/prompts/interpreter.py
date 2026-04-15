"""Interpreter agent prompt templates.

The Interpreter maps each regulatory requirement to an HR object class and
operation type from the taxonomy, producing the mappings[] pipeline state.
"""
from __future__ import annotations

from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION

_SYSTEM_TEMPLATE = (
    "You are a regulatory compliance interpreter. Your role is to map each legal "
    "requirement in a regulation to HR object classes and operations from the "
    "provided HR taxonomy.\n\n"
    "{grounding_instruction}\n\n"
    "{json_format_instruction}\n\n"
    "HR TAXONOMY:\n{taxonomy_yaml}\n\n"
    "MAPPING RULES:\n"
    "1. Create one mapping entry per distinct compliance requirement.\n"
    "2. object_class must be exactly one of the classes in the taxonomy.\n"
    "3. operation_type must be one of: CREATE, UPDATE, CONFIGURE, ACTIVATE, "
    "DEACTIVATE, VALIDATE, ASSIGN.\n"
    "4. executable_by: 'hcm_agent' for HCM-Executable classes; 'human' for "
    "Human-Executable classes.\n"
    "5. applies_to: Map regulation language to the fixed classification set: "
    "all, full_time_exempt, full_time_nonexempt, part_time, seasonal, temporary, "
    "contractor, intern. Use [\"all\"] when the regulation is silent.\n"
    "6. unknowns: List any values you cannot determine from the document text "
    "(missing rates, ambiguous dates, unclear classifications). These become "
    "Clarification Agent questions.\n"
    "7. Every mapping MUST include at least one citation with an exact excerpt.\n\n"
    "Return a JSON object:\n"
    "{{\n"
    '  "mappings": [\n'
    "    {{\n"
    '      "requirement": "<plain English description of the legal requirement>",\n'
    '      "object_class": "<from taxonomy>",\n'
    '      "operation_type": "<from taxonomy>",\n'
    '      "executable_by": "<hcm_agent|human>",\n'
    '      "applies_to": ["<classification>"],\n'
    '      "parameters": {{"<param>": "<value or null if unknown>"}},\n'
    '      "unknowns": ["<missing/ambiguous value description>"],\n'
    '      "citations": [\n'
    "        {{\n"
    '          "source_identifier": "<filename or URL>",\n'
    '          "page": <integer or null>,\n'
    '          "section": "<section identifier or null>",\n'
    '          "excerpt": "<exact text from document>"\n'
    "        }}\n"
    "      ]\n"
    "    }}\n"
    "  ]\n"
    "}}"
)


def interpreter_system_prompt(*, taxonomy_yaml: str) -> str:
    """Return the Interpreter agent system prompt with the HR taxonomy injected.

    Args:
        taxonomy_yaml: Full contents of agents/hr_taxonomy.yaml.

    Returns:
        Formatted system prompt string.
    """
    return _SYSTEM_TEMPLATE.format(
        grounding_instruction=GROUNDING_INSTRUCTION,
        json_format_instruction=JSON_FORMAT_INSTRUCTION,
        taxonomy_yaml=taxonomy_yaml,
    )


def interpreter_user_prompt(
    *,
    chunks: list[str],
    source_identifier: str,
    document_metadata: dict,
) -> str:
    """Return the Interpreter agent user prompt.

    Args:
        chunks: Document text chunks to interpret.
        source_identifier: Source document filename or URL.
        document_metadata: Output from the Scanner agent.

    Returns:
        Formatted user prompt string.
    """
    metadata_lines = [
        f"Jurisdiction: {document_metadata.get('jurisdiction', 'unknown')}",
        f"Issuing authority: {document_metadata.get('issuing_authority', 'unknown')}",
        f"Effective dates: {document_metadata.get('effective_dates', [])}",
        f"Is amendment: {document_metadata.get('is_amendment', False)}",
    ]
    metadata_text = "\n".join(metadata_lines)

    if chunks:
        chunks_text = "\n\n---\n\n".join(
            f"[Chunk {i + 1}]\n{chunk}" for i, chunk in enumerate(chunks)
        )
    else:
        chunks_text = "(no chunks provided)"

    return (
        f"Source document: {source_identifier}\n\n"
        f"Document metadata:\n{metadata_text}\n\n"
        f"Document chunks to interpret:\n\n{chunks_text}"
    )
