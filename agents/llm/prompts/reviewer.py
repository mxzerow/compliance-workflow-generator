"""Reviewer agent prompt templates.

The Reviewer assembles the canonical, agent-executable task specification from
mappings and conflicts — generating title, intent, insight, operation, evals,
and output_gate for each step.
"""
from __future__ import annotations

import json as _json

from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION

_SYSTEM_TEMPLATE = (
    "You are a compliance workflow reviewer. Your role is to assemble a canonical, "
    "agent-executable task specification from regulatory mappings and conflict findings.\n\n"
    "{grounding_instruction}\n\n"
    "{json_format_instruction}\n\n"
    "HR TAXONOMY (use for execution_owner lookup by object_class):\n{taxonomy_yaml}\n\n"
    "TASK SPECIFICATION RULES:\n"
    "1. title: Short imperative label (e.g., 'Create Minnesota Payroll Tax Deduction').\n"
    "2. intent: Plain-English explanation of why the step exists. Cite from document "
    "where possible. Set inferred: true if derived from taxonomy context only.\n"
    "3. insight: Compliance consequence — what risk arises if the step is wrong or "
    "skipped. Cite penalties or requirements where stated.\n"
    "4. operation.parameters: Values must come from the document. Do not invent values.\n"
    "5. execution_owner.recommended_role: Look up from the taxonomy by object_class. "
    "Do not generate freeform roles.\n"
    "6. evals: One eval per critical parameter + one per postcondition. "
    "check_target is platform-agnostic (object_class + field + expected_value).\n"
    "7. output_gate.on_failure: 'halt_and_escalate' if other steps depend on this one; "
    "'continue_with_flag' if it has no dependents.\n"
    "8. clarification_status: 'resolved' if all parameters known; 'skipped' if any "
    "clarification was skipped.\n"
    "9. known_ambiguities: Populate from skipped clarifications affecting this step.\n"
    "10. Every step MUST have at least one citation. Steps with inferred: true are exempt.\n\n"
    "Return a JSON object:\n"
    "{{\n"
    '  "task_steps": [\n'
    "    {{\n"
    '      "step_number": <integer>,\n'
    '      "executable_by": "<hcm_agent|human|both>",\n'
    '      "execution_owner": {{\n'
    '        "recommended_role": "<role from taxonomy>",\n'
    '        "rationale": "<one sentence>",\n'
    '        "executable_by": "<hcm_agent|human|both>"\n'
    "      }},\n"
    '      "title": "<imperative label>",\n'
    '      "intent": "<plain English why>",\n'
    '      "insight": "<compliance consequence>",\n'
    '      "operation": {{\n'
    '        "type": "<operation_type>",\n'
    '        "object_class": "<from taxonomy>",\n'
    '        "parameters": {{}},\n'
    '        "constraints": {{}}\n'
    "      }},\n"
    '      "preconditions": ["<condition>"],\n'
    '      "postconditions": ["<condition>"],\n'
    '      "inferred": <true|false>,\n'
    '      "clarification_status": "<resolved|skipped|pending>",\n'
    '      "known_ambiguities": [],\n'
    '      "citations": [\n'
    "        {{\n"
    '          "source_identifier": "<filename or URL>",\n'
    '          "page": <integer or null>,\n'
    '          "section": "<section or null>",\n'
    '          "excerpt": "<exact text>"\n'
    "        }}\n"
    "      ],\n"
    '      "evals": [\n'
    "        {{\n"
    '          "eval_id": "<step_N_eval_M>",\n'
    '          "check": "<human-readable check description>",\n'
    '          "check_target": {{\n'
    '            "object_class": "<from taxonomy>",\n'
    '            "object_identifier": "<value or null>",\n'
    '            "field": "<field name>",\n'
    '            "expected_value": "<value>"\n'
    "          }},\n"
    '          "citation": {{"source_identifier": "<>", "page": null, "section": null}},\n'
    '          "on_failure": {{\n'
    '            "action": "<retry|halt_and_escalate|continue_with_flag>",\n'
    '            "max_retries": 3,\n'
    '            "retry_instruction": "<specific retry guidance>"\n'
    "          }}\n"
    "        }}\n"
    "      ],\n"
    '      "output_gate": {{\n'
    '        "condition": "all_evals_pass",\n'
    '        "on_failure": "<halt_and_escalate|continue_with_flag>",\n'
    '        "escalation_message": "<message for human reviewer>"\n'
    "      }}\n"
    "    }}\n"
    "  ],\n"
    '  "risk_flags": [\n'
    "    {{\n"
    '      "severity": "<blocking|warning|informational>",\n'
    '      "description": "<description>",\n'
    '      "citations": [],\n'
    '      "acknowledged": false\n'
    "    }}\n"
    "  ]\n"
    "}}"
)


def reviewer_system_prompt(*, taxonomy_yaml: str) -> str:
    """Return the Reviewer agent system prompt with taxonomy injected.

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


def reviewer_user_prompt(
    *,
    mappings: list[dict],
    conflicts: list[dict],
    clarifications: list[dict],
    source_identifier: str,
    document_metadata: dict,
) -> str:
    """Return the Reviewer agent user prompt.

    Args:
        mappings: Interpreter mappings.
        conflicts: Risk agent conflict findings.
        clarifications: Clarification answers/skips.
        source_identifier: Source document filename or URL.
        document_metadata: Scanner agent output.

    Returns:
        Formatted user prompt string.
    """
    return (
        f"Source document: {source_identifier}\n"
        f"Jurisdiction: {document_metadata.get('jurisdiction', 'unknown')}\n"
        f"Effective dates: {document_metadata.get('effective_dates', [])}\n\n"
        f"Mappings:\n{_json.dumps(mappings, indent=2)}\n\n"
        f"Conflicts:\n{_json.dumps(conflicts, indent=2)}\n\n"
        f"Clarification answers:\n{_json.dumps(clarifications, indent=2)}"
    )
