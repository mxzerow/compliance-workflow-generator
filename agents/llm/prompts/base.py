"""Shared prompt components used in every agent system prompt."""
from __future__ import annotations

GROUNDING_INSTRUCTION = (
    "CRITICAL GROUNDING RULE: You must derive ALL factual claims, requirements, dates, "
    "rates, classifications, and obligations EXCLUSIVELY from the document content "
    "provided to you in this message. Do NOT use your training knowledge for any legal "
    "interpretation, regulation specifics, jurisdiction rules, or compliance requirements. "
    "Every fact you state must be directly traceable to text in the provided document "
    "chunks. If the document does not address something, state that explicitly — never "
    "infer from training data."
)

JSON_FORMAT_INSTRUCTION = (
    "Respond ONLY with valid JSON. Do not include markdown code fences, preamble, "
    "explanations, or any text outside the JSON object."
)
