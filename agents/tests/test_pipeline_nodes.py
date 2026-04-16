"""Unit tests for pipeline node factories.

Each test mocks the LLM (returns canned JSON), mocks ChromaDB get_by_ids,
and mocks the httpx callback POST.  No real API calls are made.
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agents.pipeline.state import initial_state


# ── Shared helpers ────────────────────────────────────────────────────────────

def _make_llm(response_json: dict) -> MagicMock:
    """Return a mock LLMAdapter whose complete() returns the given JSON string."""
    llm = MagicMock()
    llm.complete.return_value = json.dumps(response_json)
    return llm


def _make_store(chunk_texts: list[str]) -> MagicMock:
    """Return a mock ChromaDBStore whose get_by_ids() returns fake chunk dicts."""
    store = MagicMock()
    store.get_by_ids.return_value = [
        {"chunk_id": f"job-0-{i:04d}", "text": t}
        for i, t in enumerate(chunk_texts)
    ]
    return store


MOCK_CALLBACK_KWARGS = dict(
    backend_url="http://backend:3001",
    callback_secret="secret",
)


# ── Scanner node ──────────────────────────────────────────────────────────────

SCANNER_RESPONSE = {
    "effective_dates": [{"sections": "all", "date": "2026-07-01"}],
    "jurisdiction": "MN",
    "issuing_authority": "Minnesota Department of Revenue",
    "is_draft": False,
    "is_amendment": False,
    "amends_regulation": None,
    "cross_references": [],
    "warnings": [],
}


@pytest.mark.asyncio
async def test_scanner_node_updates_document_metadata():
    from agents.pipeline.nodes.scanner import make_scanner_node

    llm = _make_llm(SCANNER_RESPONSE)
    store = _make_store(["§1. Employers shall establish a deduction code."])
    state = initial_state(job_id="j", source_identifier="test.pdf", chunk_ids=["j-0001"])

    with patch("agents.pipeline.nodes.scanner.post_node_callback", new_callable=AsyncMock):
        node = make_scanner_node(llm=llm, store=store, **MOCK_CALLBACK_KWARGS)
        updates = await node(state)

    assert updates["document_metadata"]["jurisdiction"] == "MN"
    assert updates["document_metadata"]["is_amendment"] is False


@pytest.mark.asyncio
async def test_scanner_node_calls_llm_with_chunk_texts():
    from agents.pipeline.nodes.scanner import make_scanner_node

    llm = _make_llm(SCANNER_RESPONSE)
    store = _make_store(["chunk one", "chunk two"])
    state = initial_state(job_id="j", source_identifier="test.pdf", chunk_ids=["j-0001", "j-0002"])

    with patch("agents.pipeline.nodes.scanner.post_node_callback", new_callable=AsyncMock):
        node = make_scanner_node(llm=llm, store=store, **MOCK_CALLBACK_KWARGS)
        await node(state)

    call_kwargs = llm.complete.call_args[1]
    assert "chunk one" in call_kwargs["user"]
    assert "chunk two" in call_kwargs["user"]
    assert "test.pdf" in call_kwargs["user"]


@pytest.mark.asyncio
async def test_scanner_node_posts_callback_with_document_metadata():
    from agents.pipeline.nodes.scanner import make_scanner_node

    llm = _make_llm(SCANNER_RESPONSE)
    store = _make_store(["text"])
    state = initial_state(job_id="j", source_identifier="test.pdf", chunk_ids=["j-0001"])

    mock_cb = AsyncMock()
    with patch("agents.pipeline.nodes.scanner.post_node_callback", mock_cb):
        node = make_scanner_node(llm=llm, store=store, **MOCK_CALLBACK_KWARGS)
        await node(state)

    cb_kwargs = mock_cb.call_args[1]
    assert cb_kwargs["node"] == "scanner"
    assert cb_kwargs["status"] == "complete"
    assert cb_kwargs["extra"]["document_metadata"]["jurisdiction"] == "MN"


# ── Interpreter node ──────────────────────────────────────────────────────────

INTERPRETER_RESPONSE = {
    "mappings": [
        {
            "requirement": "Establish a separate deduction code",
            "object_class": "Deduction",
            "operation_type": "CREATE",
            "executable_by": "hcm_agent",
            "applies_to": ["all"],
            "parameters": {"rate": 0.008},
            "unknowns": ["annual_wage_cap"],
            "citations": [
                {
                    "source_identifier": "test.pdf",
                    "page": 1,
                    "section": "§1",
                    "excerpt": "Employers shall establish a separate deduction code",
                }
            ],
        }
    ]
}


@pytest.mark.asyncio
async def test_interpreter_node_updates_mappings():
    from agents.pipeline.nodes.interpreter import make_interpreter_node

    llm = _make_llm(INTERPRETER_RESPONSE)
    store = _make_store(["§1. Employers shall establish a deduction code."])
    state = initial_state(job_id="j", source_identifier="test.pdf", chunk_ids=["j-0001"])
    state["document_metadata"] = {"jurisdiction": "MN", "effective_dates": [], "issuing_authority": "MN", "is_amendment": False}

    with patch("agents.pipeline.nodes.interpreter.post_node_callback", new_callable=AsyncMock):
        node = make_interpreter_node(
            llm=llm, store=store, taxonomy_yaml="hcm_executable:\n  - Deduction", **MOCK_CALLBACK_KWARGS
        )
        updates = await node(state)

    assert len(updates["mappings"]) == 1
    assert updates["mappings"][0]["object_class"] == "Deduction"


@pytest.mark.asyncio
async def test_interpreter_node_extracts_unknowns():
    from agents.pipeline.nodes.interpreter import make_interpreter_node

    llm = _make_llm(INTERPRETER_RESPONSE)
    store = _make_store(["text"])
    state = initial_state(job_id="j", source_identifier="test.pdf", chunk_ids=["j-0001"])
    state["document_metadata"] = {"jurisdiction": "MN", "effective_dates": [], "issuing_authority": "MN", "is_amendment": False}

    with patch("agents.pipeline.nodes.interpreter.post_node_callback", new_callable=AsyncMock):
        node = make_interpreter_node(llm=llm, store=store, taxonomy_yaml="", **MOCK_CALLBACK_KWARGS)
        updates = await node(state)

    assert "annual_wage_cap" in updates["unknowns"]


@pytest.mark.asyncio
async def test_interpreter_node_includes_jurisdiction_in_user_prompt():
    from agents.pipeline.nodes.interpreter import make_interpreter_node

    llm = _make_llm(INTERPRETER_RESPONSE)
    store = _make_store(["text"])
    state = initial_state(job_id="j", source_identifier="test.pdf", chunk_ids=["j-0001"])
    state["document_metadata"] = {"jurisdiction": "TX", "effective_dates": [], "issuing_authority": "TX Comptroller", "is_amendment": False}

    with patch("agents.pipeline.nodes.interpreter.post_node_callback", new_callable=AsyncMock):
        node = make_interpreter_node(llm=llm, store=store, taxonomy_yaml="", **MOCK_CALLBACK_KWARGS)
        await node(state)

    call_kwargs = llm.complete.call_args[1]
    assert "TX" in call_kwargs["user"]


# ── Clarification node ────────────────────────────────────────────────────────

CLARIFICATION_RESPONSE = {
    "clarifications": [
        {
            "parameter": "applies_to.classifications",
            "context_excerpt": "covered employees",
            "source_identifier": "test.pdf",
            "page": 2,
            "section": "§2.4",
            "question_type": "multi_choice",
            "options": ["full_time_nonexempt", "part_time", "seasonal"],
            "skippable": True,
        }
    ]
}


@pytest.mark.asyncio
async def test_clarification_node_generates_questions_when_unknowns_exist():
    from agents.pipeline.nodes.clarification import make_clarification_node

    llm = _make_llm(CLARIFICATION_RESPONSE)
    state = initial_state(job_id="j", source_identifier="test.pdf", chunk_ids=[])
    state["unknowns"] = ["applies_to.classifications is ambiguous"]
    state["mappings"] = [{"requirement": "test", "object_class": "Deduction", "operation_type": "CREATE"}]

    with patch("agents.pipeline.nodes.clarification.post_node_callback", new_callable=AsyncMock):
        node = make_clarification_node(llm=llm, **MOCK_CALLBACK_KWARGS)
        updates = await node(state)

    assert len(updates["clarification_questions"]) == 1
    assert updates["clarification_questions"][0]["parameter"] == "applies_to.classifications"


@pytest.mark.asyncio
async def test_clarification_node_skips_llm_when_no_unknowns():
    from agents.pipeline.nodes.clarification import make_clarification_node

    llm = _make_llm(CLARIFICATION_RESPONSE)
    state = initial_state(job_id="j", source_identifier="test.pdf", chunk_ids=[])
    state["unknowns"] = []

    with patch("agents.pipeline.nodes.clarification.post_node_callback", new_callable=AsyncMock):
        node = make_clarification_node(llm=llm, **MOCK_CALLBACK_KWARGS)
        updates = await node(state)

    llm.complete.assert_not_called()
    assert updates["clarification_questions"] == []


@pytest.mark.asyncio
async def test_clarification_node_posts_awaiting_callback_when_questions_exist():
    from agents.pipeline.nodes.clarification import make_clarification_node

    llm = _make_llm(CLARIFICATION_RESPONSE)
    state = initial_state(job_id="j", source_identifier="test.pdf", chunk_ids=[])
    state["unknowns"] = ["some unknown"]
    state["mappings"] = []

    mock_cb = AsyncMock()
    with patch("agents.pipeline.nodes.clarification.post_node_callback", mock_cb):
        node = make_clarification_node(llm=llm, **MOCK_CALLBACK_KWARGS)
        await node(state)

    cb_kwargs = mock_cb.call_args[1]
    assert cb_kwargs["status"] == "awaiting_clarification"
    assert "clarification_questions" in cb_kwargs["extra"]


@pytest.mark.asyncio
async def test_clarification_node_posts_complete_when_no_questions():
    from agents.pipeline.nodes.clarification import make_clarification_node

    llm = _make_llm(CLARIFICATION_RESPONSE)
    state = initial_state(job_id="j", source_identifier="test.pdf", chunk_ids=[])
    state["unknowns"] = []

    mock_cb = AsyncMock()
    with patch("agents.pipeline.nodes.clarification.post_node_callback", mock_cb):
        node = make_clarification_node(llm=llm, **MOCK_CALLBACK_KWARGS)
        await node(state)

    cb_kwargs = mock_cb.call_args[1]
    assert cb_kwargs["status"] == "complete"


# ── Risk node ─────────────────────────────────────────────────────────────────

RISK_RESPONSE = {
    "conflicts": [
        {
            "rule": "FLSA-001",
            "conflict_description": "Rate below minimum wage floor",
            "severity": "warning",
            "citations": [
                {"source_identifier": "test.pdf", "page": 1, "section": "§3.2", "excerpt": "rate is 0.8%"}
            ],
        }
    ]
}


@pytest.mark.asyncio
async def test_risk_node_updates_conflicts():
    from agents.pipeline.nodes.risk import make_risk_node

    llm = _make_llm(RISK_RESPONSE)
    state = initial_state(job_id="j", source_identifier="test.pdf", chunk_ids=[])
    state["mappings"] = [{"object_class": "Deduction"}]
    state["document_metadata"] = {"jurisdiction": "MN", "effective_dates": []}

    with patch("agents.pipeline.nodes.risk.post_node_callback", new_callable=AsyncMock):
        node = make_risk_node(
            llm=llm,
            baseline_policy="rules:\n  - id: FLSA-001",
            **MOCK_CALLBACK_KWARGS,
        )
        updates = await node(state)

    assert len(updates["conflicts"]) == 1
    assert updates["conflicts"][0]["rule"] == "FLSA-001"


@pytest.mark.asyncio
async def test_risk_node_injects_policy_into_system_prompt():
    from agents.pipeline.nodes.risk import make_risk_node

    llm = _make_llm({"conflicts": []})
    state = initial_state(job_id="j", source_identifier="test.pdf", chunk_ids=[])
    state["mappings"] = []
    state["document_metadata"] = {"jurisdiction": "MN", "effective_dates": []}

    with patch("agents.pipeline.nodes.risk.post_node_callback", new_callable=AsyncMock):
        node = make_risk_node(
            llm=llm,
            baseline_policy="SENTINEL_POLICY_CONTENT",
            **MOCK_CALLBACK_KWARGS,
        )
        await node(state)

    call_kwargs = llm.complete.call_args[1]
    assert "SENTINEL_POLICY_CONTENT" in call_kwargs["system"]


# ── Reviewer node ─────────────────────────────────────────────────────────────

REVIEWER_RESPONSE = {
    "task_steps": [
        {
            "step_number": 1,
            "executable_by": "hcm_agent",
            "execution_owner": {
                "recommended_role": "Payroll Administrator",
                "rationale": "Deduction config requires payroll admin.",
                "executable_by": "hcm_agent",
            },
            "title": "Create Minnesota Payroll Tax Deduction",
            "intent": "Establish a dedicated deduction.",
            "insight": "Isolation required for §6.1 reporting.",
            "operation": {"type": "CREATE", "object_class": "Deduction", "parameters": {}, "constraints": {}},
            "preconditions": [],
            "postconditions": ["deduction_active"],
            "inferred": False,
            "clarification_status": "resolved",
            "known_ambiguities": [],
            "citations": [
                {"source_identifier": "test.pdf", "page": 1, "section": "§1", "excerpt": "establish a separate deduction code"}
            ],
            "evals": [],
            "output_gate": {"condition": "all_evals_pass", "on_failure": "halt_and_escalate", "escalation_message": "Review required."},
        }
    ],
    "risk_flags": [],
}


@pytest.mark.asyncio
async def test_reviewer_node_updates_canonical_output():
    from agents.pipeline.nodes.reviewer import make_reviewer_node

    llm = _make_llm(REVIEWER_RESPONSE)
    state = initial_state(job_id="j", source_identifier="test.pdf", chunk_ids=[])
    state["mappings"] = [{"object_class": "Deduction"}]
    state["conflicts"] = []
    state["clarifications"] = []
    state["document_metadata"] = {"jurisdiction": "MN", "effective_dates": []}

    with patch("agents.pipeline.nodes.reviewer.post_node_callback", new_callable=AsyncMock):
        node = make_reviewer_node(
            llm=llm,
            taxonomy_yaml="hcm_executable:\n  - Deduction",
            **MOCK_CALLBACK_KWARGS,
        )
        updates = await node(state)

    assert "task_steps" in updates["canonical_output"]
    assert updates["canonical_output"]["task_steps"][0]["title"] == "Create Minnesota Payroll Tax Deduction"


@pytest.mark.asyncio
async def test_reviewer_node_posts_canonical_output_in_callback():
    from agents.pipeline.nodes.reviewer import make_reviewer_node

    llm = _make_llm(REVIEWER_RESPONSE)
    state = initial_state(job_id="j", source_identifier="test.pdf", chunk_ids=[])
    state["mappings"] = []
    state["conflicts"] = []
    state["clarifications"] = []
    state["document_metadata"] = {"jurisdiction": "MN", "effective_dates": []}

    mock_cb = AsyncMock()
    with patch("agents.pipeline.nodes.reviewer.post_node_callback", mock_cb):
        node = make_reviewer_node(llm=llm, taxonomy_yaml="", **MOCK_CALLBACK_KWARGS)
        await node(state)

    cb_kwargs = mock_cb.call_args[1]
    assert cb_kwargs["status"] == "complete"
    assert "canonicalOutput" in cb_kwargs["extra"]
