"""Integration tests for the PipelineRunner.

All LLM calls, ChromaDB calls, and HTTP callbacks are mocked.
Tests verify that nodes run in the correct order and state is accumulated.
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agents.pipeline.state import initial_state

# ── shared mock helpers ───────────────────────────────────────────────────────

def _llm(responses: list[dict]) -> MagicMock:
    """LLM mock that returns successive JSON strings on each complete() call."""
    m = MagicMock()
    m.complete.side_effect = [json.dumps(r) for r in responses]
    return m


def _store(text: str = "§1. Regulation text.") -> MagicMock:
    m = MagicMock()
    m.get_by_ids.return_value = [{"chunk_id": "j-0001", "text": text}]
    return m


SCANNER_OUT = {
    "effective_dates": [{"sections": "all", "date": "2026-07-01"}],
    "jurisdiction": "MN", "issuing_authority": "MN Dept of Revenue",
    "is_draft": False, "is_amendment": False,
    "amends_regulation": None, "cross_references": [], "warnings": [],
}
INTERPRETER_OUT = {
    "mappings": [{
        "requirement": "Create deduction",
        "object_class": "Deduction",
        "operation_type": "CREATE",
        "executable_by": "hcm_agent",
        "applies_to": ["all"],
        "parameters": {},
        "unknowns": [],
        "citations": [{"source_identifier": "t.pdf", "page": 1, "section": "§1", "excerpt": "create"}],
    }]
}
RISK_OUT = {"conflicts": []}
REVIEWER_OUT = {"task_steps": [], "risk_flags": []}


@pytest.mark.asyncio
async def test_run_part1_returns_state_with_mappings():
    from agents.pipeline.runner import PipelineRunner

    llm = _llm([SCANNER_OUT, INTERPRETER_OUT])
    store = _store()

    runner = PipelineRunner(
        llm=llm, store=store,
        taxonomy_yaml="", baseline_policy="",
        backend_url="http://backend:3001", callback_secret="s",
    )

    state = initial_state(job_id="j", source_identifier="t.pdf", chunk_ids=["j-0001"])

    with patch("agents.pipeline.nodes.scanner.post_node_callback", new_callable=AsyncMock), \
         patch("agents.pipeline.nodes.interpreter.post_node_callback", new_callable=AsyncMock), \
         patch("agents.pipeline.nodes.clarification.post_node_callback", new_callable=AsyncMock):
        result = await runner.run_part1(state)

    assert result["document_metadata"]["jurisdiction"] == "MN"
    assert len(result["mappings"]) == 1
    assert result["clarification_questions"] == []


@pytest.mark.asyncio
async def test_run_part1_pauses_when_clarification_questions_exist():
    from agents.pipeline.runner import PipelineRunner

    clarification_response = {
        "clarifications": [{
            "parameter": "rate",
            "context_excerpt": "unclear",
            "source_identifier": "t.pdf",
            "page": None, "section": None,
            "question_type": "free_text",
            "options": [],
            "skippable": True,
        }]
    }
    interpreter_with_unknowns = {
        "mappings": [{
            "requirement": "Create deduction",
            "object_class": "Deduction",
            "operation_type": "CREATE",
            "executable_by": "hcm_agent",
            "applies_to": ["all"],
            "parameters": {},
            "unknowns": ["rate is not specified"],
            "citations": [{"source_identifier": "t.pdf", "page": 1, "section": "§1", "excerpt": "create"}],
        }]
    }

    llm = _llm([SCANNER_OUT, interpreter_with_unknowns, clarification_response])
    store = _store()

    runner = PipelineRunner(
        llm=llm, store=store,
        taxonomy_yaml="", baseline_policy="",
        backend_url="http://backend:3001", callback_secret="s",
    )

    state = initial_state(job_id="j", source_identifier="t.pdf", chunk_ids=["j-0001"])

    with patch("agents.pipeline.nodes.scanner.post_node_callback", new_callable=AsyncMock), \
         patch("agents.pipeline.nodes.interpreter.post_node_callback", new_callable=AsyncMock), \
         patch("agents.pipeline.nodes.clarification.post_node_callback", new_callable=AsyncMock):
        result = await runner.run_part1(state)

    assert len(result["clarification_questions"]) == 1
    assert result["status"] == "awaiting_clarification"


@pytest.mark.asyncio
async def test_run_part2_returns_canonical_output():
    from agents.pipeline.runner import PipelineRunner

    llm = _llm([RISK_OUT, REVIEWER_OUT])
    store = _store()

    runner = PipelineRunner(
        llm=llm, store=store,
        taxonomy_yaml="", baseline_policy="",
        backend_url="http://backend:3001", callback_secret="s",
    )

    state = initial_state(job_id="j", source_identifier="t.pdf", chunk_ids=["j-0001"])
    state["document_metadata"] = {"jurisdiction": "MN", "effective_dates": []}
    state["mappings"] = [{"object_class": "Deduction"}]
    state["clarifications"] = []

    with patch("agents.pipeline.nodes.risk.post_node_callback", new_callable=AsyncMock), \
         patch("agents.pipeline.nodes.reviewer.post_node_callback", new_callable=AsyncMock):
        result = await runner.run_part2(state)

    assert "task_steps" in result["canonical_output"]
    assert result["status"] == "complete"


@pytest.mark.asyncio
async def test_run_part2_merges_clarification_answers():
    from agents.pipeline.runner import PipelineRunner

    llm = _llm([RISK_OUT, REVIEWER_OUT])
    store = _store()

    runner = PipelineRunner(
        llm=llm, store=store,
        taxonomy_yaml="", baseline_policy="",
        backend_url="http://backend:3001", callback_secret="s",
    )

    state = initial_state(job_id="j", source_identifier="t.pdf", chunk_ids=["j-0001"])
    state["document_metadata"] = {"jurisdiction": "MN", "effective_dates": []}
    state["mappings"] = []
    state["clarification_questions"] = [{"parameter": "rate"}]

    answers = [{"parameter": "rate", "answer": "0.008", "status": "answered"}]

    with patch("agents.pipeline.nodes.risk.post_node_callback", new_callable=AsyncMock), \
         patch("agents.pipeline.nodes.reviewer.post_node_callback", new_callable=AsyncMock):
        result = await runner.run_part2(state, clarification_answers=answers)

    assert result["clarifications"] == answers
