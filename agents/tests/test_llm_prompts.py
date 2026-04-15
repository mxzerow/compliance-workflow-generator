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


# ── Interpreter ───────────────────────────────────────────────────────────────

from agents.llm.prompts.interpreter import interpreter_system_prompt, interpreter_user_prompt


def test_interpreter_system_prompt_is_string():
    assert isinstance(interpreter_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY), str)


def test_interpreter_system_prompt_contains_grounding_instruction():
    assert GROUNDING_INSTRUCTION in interpreter_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_interpreter_system_prompt_contains_taxonomy():
    prompt = interpreter_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)
    assert "Deduction" in prompt


def test_interpreter_system_prompt_contains_object_class_field():
    assert "object_class" in interpreter_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_interpreter_system_prompt_contains_operation_type_field():
    assert "operation_type" in interpreter_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_interpreter_system_prompt_contains_executable_by_field():
    assert "executable_by" in interpreter_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_interpreter_system_prompt_contains_citations_field():
    assert "citations" in interpreter_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_interpreter_user_prompt_contains_source_identifier():
    prompt = interpreter_user_prompt(
        chunks=SAMPLE_CHUNKS,
        source_identifier="mn-payroll-tax.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "mn-payroll-tax.pdf" in prompt


def test_interpreter_user_prompt_contains_jurisdiction():
    prompt = interpreter_user_prompt(
        chunks=SAMPLE_CHUNKS,
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "MN" in prompt


def test_interpreter_user_prompt_contains_chunk_text():
    prompt = interpreter_user_prompt(
        chunks=SAMPLE_CHUNKS,
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "separate deduction code" in prompt


def test_interpreter_user_prompt_empty_chunks_does_not_raise():
    prompt = interpreter_user_prompt(
        chunks=[],
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert isinstance(prompt, str)


# ── Clarification ─────────────────────────────────────────────────────────────

from agents.llm.prompts.clarification import clarification_system_prompt, clarification_user_prompt


def test_clarification_system_prompt_is_string():
    assert isinstance(clarification_system_prompt(), str)


def test_clarification_system_prompt_contains_grounding_instruction():
    assert GROUNDING_INSTRUCTION in clarification_system_prompt()


def test_clarification_system_prompt_contains_question_types():
    prompt = clarification_system_prompt()
    assert "single_choice" in prompt
    assert "multi_choice" in prompt
    assert "free_text" in prompt


def test_clarification_system_prompt_contains_classification_set():
    prompt = clarification_system_prompt()
    assert "full_time_nonexempt" in prompt
    assert "part_time" in prompt


def test_clarification_system_prompt_contains_skippable_field():
    assert "skippable" in clarification_system_prompt()


def test_clarification_user_prompt_contains_unknown():
    prompt = clarification_user_prompt(
        unknowns=["Missing rate value in §3.2"],
        source_identifier="test.pdf",
        mappings=SAMPLE_MAPPINGS,
    )
    assert "Missing rate value" in prompt


def test_clarification_user_prompt_contains_source_identifier():
    prompt = clarification_user_prompt(
        unknowns=["Some unknown"],
        source_identifier="mn-payroll-tax.pdf",
        mappings=SAMPLE_MAPPINGS,
    )
    assert "mn-payroll-tax.pdf" in prompt


def test_clarification_user_prompt_empty_unknowns_does_not_raise():
    prompt = clarification_user_prompt(
        unknowns=[],
        source_identifier="test.pdf",
        mappings=[],
    )
    assert isinstance(prompt, str)


# ── Risk ──────────────────────────────────────────────────────────────────────

from agents.llm.prompts.risk import risk_system_prompt, risk_user_prompt


def test_risk_system_prompt_is_string():
    assert isinstance(risk_system_prompt(baseline_policy=SAMPLE_POLICY), str)


def test_risk_system_prompt_contains_grounding_instruction():
    assert GROUNDING_INSTRUCTION in risk_system_prompt(baseline_policy=SAMPLE_POLICY)


def test_risk_system_prompt_contains_baseline_policy():
    prompt = risk_system_prompt(baseline_policy=SAMPLE_POLICY)
    assert "FLSA minimum wage" in prompt


def test_risk_system_prompt_contains_severity_levels():
    prompt = risk_system_prompt(baseline_policy=SAMPLE_POLICY)
    assert "blocking" in prompt
    assert "warning" in prompt
    assert "informational" in prompt


def test_risk_system_prompt_contains_conflict_schema():
    prompt = risk_system_prompt(baseline_policy=SAMPLE_POLICY)
    assert "conflicts" in prompt
    assert "conflict_description" in prompt


def test_risk_user_prompt_contains_source_identifier():
    prompt = risk_user_prompt(
        mappings=SAMPLE_MAPPINGS,
        source_identifier="mn-payroll-tax.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "mn-payroll-tax.pdf" in prompt


def test_risk_user_prompt_contains_jurisdiction():
    prompt = risk_user_prompt(
        mappings=SAMPLE_MAPPINGS,
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "MN" in prompt


def test_risk_user_prompt_contains_mapping_object_class():
    prompt = risk_user_prompt(
        mappings=SAMPLE_MAPPINGS,
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "Deduction" in prompt


def test_risk_user_prompt_empty_mappings_does_not_raise():
    prompt = risk_user_prompt(
        mappings=[],
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert isinstance(prompt, str)


# ── Reviewer ──────────────────────────────────────────────────────────────────

from agents.llm.prompts.reviewer import reviewer_system_prompt, reviewer_user_prompt


def test_reviewer_system_prompt_is_string():
    assert isinstance(reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY), str)


def test_reviewer_system_prompt_contains_grounding_instruction():
    assert GROUNDING_INSTRUCTION in reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_reviewer_system_prompt_contains_taxonomy():
    prompt = reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)
    assert "Deduction" in prompt


def test_reviewer_system_prompt_contains_evals_field():
    assert "evals" in reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_reviewer_system_prompt_contains_output_gate_field():
    assert "output_gate" in reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_reviewer_system_prompt_contains_execution_owner_field():
    assert "execution_owner" in reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_reviewer_system_prompt_contains_intent_field():
    assert "intent" in reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_reviewer_system_prompt_contains_insight_field():
    assert "insight" in reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_reviewer_user_prompt_contains_source_identifier():
    prompt = reviewer_user_prompt(
        mappings=SAMPLE_MAPPINGS,
        conflicts=[],
        clarifications=[],
        source_identifier="mn-payroll-tax.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "mn-payroll-tax.pdf" in prompt


def test_reviewer_user_prompt_contains_mappings():
    prompt = reviewer_user_prompt(
        mappings=SAMPLE_MAPPINGS,
        conflicts=[],
        clarifications=[],
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "Deduction" in prompt


def test_reviewer_user_prompt_empty_inputs_does_not_raise():
    prompt = reviewer_user_prompt(
        mappings=[],
        conflicts=[],
        clarifications=[],
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert isinstance(prompt, str)
