"""Risk agent prompt templates.

The Risk agent compares regulatory mappings against the baseline policy
(and optional company policy) to identify conflicts, gaps, and risks.
"""
from __future__ import annotations

import json as _json

from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION

_SYSTEM_TEMPLATE = (
    "You are a compliance risk analyst. Your role is to compare regulatory mappings "
    "against the provided policy rules and identify conflicts, gaps, and risks.\n\n"
    "{grounding_instruction}\n\n"
    "{json_format_instruction}\n\n"
    "BASELINE POLICY RULES:\n{baseline_policy}\n\n"
    "CONFLICT SEVERITY LEVELS:\n"
    "- 'blocking': Regulation directly contradicts existing policy in a way that "
    "requires resolution before implementation.\n"
    "- 'warning': Potential conflict or gap that should be reviewed but does not "
    "block implementation.\n"
    "- 'informational': A difference to be aware of; no action required.\n\n"
    "For each conflict, provide citations from BOTH the regulation AND the policy "
    "rule it conflicts with. If there are no conflicts, return {{\"conflicts\": []}}.\n\n"
    "Return a JSON object:\n"
    "{{\n"
    '  "conflicts": [\n'
    "    {{\n"
    '      "rule": "<the policy rule being violated>",\n'
    '      "conflict_description": "<plain English description>",\n'
    '      "severity": "<blocking|warning|informational>",\n'
    '      "citations": [\n'
    "        {{\n"
    '          "source_identifier": "<filename or URL>",\n'
    '          "page": <integer or null>,\n'
    '          "section": "<section identifier or null>",\n'
    '          "excerpt": "<exact supporting text>"\n'
    "        }}\n"
    "      ]\n"
    "    }}\n"
    "  ]\n"
    "}}"
)


def risk_system_prompt(*, baseline_policy: str) -> str:
    """Return the Risk agent system prompt with baseline policy injected.

    Args:
        baseline_policy: Full contents of agents/policies/baseline.yaml.

    Returns:
        Formatted system prompt string.
    """
    return _SYSTEM_TEMPLATE.format(
        grounding_instruction=GROUNDING_INSTRUCTION,
        json_format_instruction=JSON_FORMAT_INSTRUCTION,
        baseline_policy=baseline_policy,
    )


def risk_user_prompt(
    *,
    mappings: list[dict],
    source_identifier: str,
    document_metadata: dict,
) -> str:
    """Return the Risk agent user prompt.

    Args:
        mappings: Mappings produced by the Interpreter agent.
        source_identifier: Source document filename or URL.
        document_metadata: Scanner agent output.

    Returns:
        Formatted user prompt string.
    """
    return (
        f"Source document: {source_identifier}\n"
        f"Jurisdiction: {document_metadata.get('jurisdiction', 'unknown')}\n\n"
        f"Regulatory mappings to check for policy conflicts:\n"
        f"{_json.dumps(mappings, indent=2)}"
    )
