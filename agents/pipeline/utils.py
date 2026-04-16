"""Utility helpers for the agent pipeline."""
from __future__ import annotations

import json
import re


def parse_llm_json(text: str) -> dict:
    """Parse JSON from an LLM response, stripping markdown code fences if present.

    Args:
        text: Raw LLM response text.

    Returns:
        Parsed dict.

    Raises:
        json.JSONDecodeError: If the text (after fence stripping) is not valid JSON.
    """
    text = text.strip()
    # Strip ```json ... ``` or ``` ... ``` fences
    fence_match = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```\s*$", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1).strip()
    return json.loads(text)
