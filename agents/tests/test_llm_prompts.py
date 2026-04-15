"""Tests for LLM prompt template rendering.

All tests are pure — no LLM calls, no mocking required.
Each test checks that a prompt renders without error and contains expected content.
"""
from __future__ import annotations

import pytest

# ── Shared test fixtures ──────────────────────────────────────────────────────

SAMPLE_TAXONOMY = (
    "hcm_executable:\n"
    "  - object_class: Deduction\n"
    "    execution_owner: Payroll Administrator\n"
    "  - object_class: PayRate\n"
    "    execution_owner: Payroll Administrator\n"
)

SAMPLE_POLICY = (
    "rules:\n"
    "  - id: FLSA-001\n"
    "    description: FLSA minimum wage compliance required\n"
    "    severity: blocking\n"
)

SAMPLE_CHUNKS = [
    "§1. Employers shall establish a separate deduction code for the Minnesota Payroll Tax.",
    "§3.2. The tax rate shall be 0.8% of gross wages.",
]

SAMPLE_METADATA = {
    "jurisdiction": "MN",
    "issuing_authority": "Minnesota Department of Revenue",
    "effective_dates": [{"sections": "all", "date": "2026-07-01"}],
    "is_amendment": False,
    "is_draft": False,
}

SAMPLE_MAPPINGS = [
    {
        "requirement": "Establish a separate deduction code",
        "object_class": "Deduction",
        "operation_type": "CREATE",
        "executable_by": "hcm_agent",
        "applies_to": ["all"],
        "parameters": {"rate": 0.008},
        "unknowns": [],
        "citations": [
            {
                "source_identifier": "mn-payroll-tax.pdf",
                "page": 1,
                "section": "§1",
                "excerpt": "Employers shall establish a separate deduction code...",
            }
        ],
    }
]


# ── Scanner ───────────────────────────────────────────────────────────────────

from agents.llm.prompts.base import GROUNDING_INSTRUCTION
from agents.llm.prompts.scanner import scanner_system_prompt, scanner_user_prompt


def test_scanner_system_prompt_is_string():
    assert isinstance(scanner_system_prompt(), str)


def test_scanner_system_prompt_contains_grounding_instruction():
    assert GROUNDING_INSTRUCTION in scanner_system_prompt()


def test_scanner_system_prompt_contains_effective_dates_field():
    assert "effective_dates" in scanner_system_prompt()


def test_scanner_system_prompt_contains_jurisdiction_field():
    assert "jurisdiction" in scanner_system_prompt()


def test_scanner_system_prompt_contains_is_amendment_field():
    assert "is_amendment" in scanner_system_prompt()


def test_scanner_system_prompt_contains_cross_references_field():
    assert "cross_references" in scanner_system_prompt()


def test_scanner_system_prompt_contains_warnings_field():
    assert "warnings" in scanner_system_prompt()


def test_scanner_user_prompt_contains_source_identifier():
    prompt = scanner_user_prompt(chunks=SAMPLE_CHUNKS, source_identifier="mn-payroll-tax.pdf")
    assert "mn-payroll-tax.pdf" in prompt


def test_scanner_user_prompt_contains_chunk_text():
    prompt = scanner_user_prompt(chunks=SAMPLE_CHUNKS, source_identifier="test.pdf")
    assert "separate deduction code" in prompt


def test_scanner_user_prompt_numbers_each_chunk():
    prompt = scanner_user_prompt(chunks=SAMPLE_CHUNKS, source_identifier="test.pdf")
    assert "Chunk 1" in prompt
    assert "Chunk 2" in prompt


def test_scanner_user_prompt_empty_chunks_does_not_raise():
    prompt = scanner_user_prompt(chunks=[], source_identifier="test.pdf")
    assert isinstance(prompt, str)
    assert "test.pdf" in prompt
