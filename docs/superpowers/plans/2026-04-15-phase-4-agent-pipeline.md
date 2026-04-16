# Phase 4: Agent Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire the full LangGraph agent pipeline (Scanner → Interpreter → Clarification → Risk → Reviewer) with per-node callbacks, clarification pause/resume, and canonical JSON output.

**Architecture:** Two sequential LangGraph StateGraphs share a `PipelineState` TypedDict. Part 1 (Scanner + Interpreter + Clarification) runs after ingestion; if clarification questions are generated the runner saves state and returns, posting an `awaiting_clarification` callback. Part 2 (Risk + Reviewer) runs after clarification answers arrive via a `/resume/{job_id}` endpoint. Each node is a factory-produced async closure that captures its deps (LLM adapter, ChromaDB store, callback URL). The backend gains two new endpoints for serving/submitting clarification questions.

**Tech Stack:** Python 3.11, FastAPI 0.111, LangGraph 0.2.27, langchain-core (pulled by langgraph), httpx 0.27, existing LLM adapters + prompt templates from Phase 3, TypeScript 5.5 (backend additions).

---

## File Map

```
agents/pipeline/
  __init__.py               empty package marker
  state.py                  PipelineState TypedDict + initial_state()
  callbacks.py              post_node_callback() async helper
  resources.py              load_taxonomy_yaml(), load_baseline_policy() cached loaders
  utils.py                  parse_llm_json() — strip fences + json.loads
  nodes/
    __init__.py             empty package marker
    scanner.py              make_scanner_node() factory
    interpreter.py          make_interpreter_node() factory
    clarification.py        make_clarification_node() factory
    risk.py                 make_risk_node() factory
    reviewer.py             make_reviewer_node() factory
  runner.py                 PipelineRunner — build part1/part2 graphs, run_part1(), run_part2()

agents/api/routes.py        modified — replace _run_scanner with full pipeline; add /resume/{job_id}

agents/tests/
  test_pipeline_state.py    PipelineState creation and field defaults
  test_pipeline_utils.py    parse_llm_json edge cases
  test_pipeline_callbacks.py post_node_callback payload + headers
  test_pipeline_nodes.py    each node: correct prompt args, state updates, callback shape
  test_pipeline_runner.py   part1/part2 integration with all deps mocked

backend/src/jobs/
  jobStore.ts               modified — add clarificationQuestions field to Job
  jobRouter.ts              modified — add GET/POST /api/jobs/:id/clarifications + handle awaiting_clarification callback

backend/tests/
  clarification.test.ts     GET questions, POST answers, 404 handling

agents/requirements.txt     modified — add langgraph==0.2.27
```

---

### Task 1: Add LangGraph dependency

**Files:**
- Modify: `agents/requirements.txt`

- [ ] Add `langgraph==0.2.27` to the end of `agents/requirements.txt`:

```
fastapi==0.111.0
uvicorn[standard]==0.29.0
python-dotenv==1.0.1
pydantic==2.7.1
pydantic-settings==2.3.0
httpx==0.27.0
pytest==8.2.2
pytest-asyncio==0.23.7
pdfplumber==0.11.1
tiktoken==0.7.0
chromadb==0.5.3
sentence-transformers==3.0.1
kuzu==0.5.0
fpdf2==2.7.9
anthropic==0.28.0
openai==1.35.3
google-generativeai==0.5.4
langgraph==0.2.27
```

- [ ] Verify the import works inside the existing container (run in repo root):

```bash
docker run --rm -e LLM_API_KEY=test -e INTERNAL_CALLBACK_SECRET=test \
  $(docker build -q agents/ -f agents/Dockerfile) \
  python -c "from langgraph.graph import StateGraph, END; print('langgraph ok')"
```

Expected: `langgraph ok`

- [ ] Commit:

```bash
git add agents/requirements.txt
git commit -m "feat(agents): add langgraph==0.2.27 dependency"
```

---

### Task 2: Pipeline state

**Files:**
- Create: `agents/pipeline/__init__.py`
- Create: `agents/pipeline/state.py`
- Create: `agents/tests/test_pipeline_state.py`

- [ ] Write the failing test first (`agents/tests/test_pipeline_state.py`):

```python
"""Tests for PipelineState TypedDict and initial_state() factory."""
from agents.pipeline.state import PipelineState, initial_state


def test_initial_state_has_required_keys():
    state = initial_state(
        job_id="job-1",
        source_identifier="test.pdf",
        chunk_ids=["job-1-0001", "job-1-0002"],
    )
    assert state["job_id"] == "job-1"
    assert state["source_identifier"] == "test.pdf"
    assert state["chunk_ids"] == ["job-1-0001", "job-1-0002"]


def test_initial_state_defaults_are_empty():
    state = initial_state(job_id="x", source_identifier="x.pdf", chunk_ids=[])
    assert state["document_metadata"] == {}
    assert state["mappings"] == []
    assert state["unknowns"] == []
    assert state["clarification_questions"] == []
    assert state["clarifications"] == []
    assert state["conflicts"] == []
    assert state["canonical_output"] == {}
    assert state["errors"] == []


def test_initial_state_status_is_running():
    state = initial_state(job_id="x", source_identifier="x.pdf", chunk_ids=[])
    assert state["status"] == "running"


def test_pipeline_state_is_dict_subclass():
    state = initial_state(job_id="x", source_identifier="x.pdf", chunk_ids=[])
    # TypedDict instances are plain dicts — serialisable as-is
    assert isinstance(state, dict)
    assert "job_id" in state
```

- [ ] Run tests — verify they fail:

```bash
cd agents && LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test \
  pytest tests/test_pipeline_state.py -v
```

Expected: `ModuleNotFoundError: No module named 'agents.pipeline'`

- [ ] Create `agents/pipeline/__init__.py` (empty):

```bash
mkdir -p agents/pipeline/nodes
touch agents/pipeline/__init__.py agents/pipeline/nodes/__init__.py
```

- [ ] Create `agents/pipeline/state.py`:

```python
"""Shared pipeline state TypedDict that flows through every LangGraph node."""
from __future__ import annotations

from typing import TypedDict


class PipelineState(TypedDict):
    """Mutable state carried through the full agent pipeline.

    Populated incrementally: chunk_ids arrive from ingestion; each subsequent
    node adds its own outputs.  All list/dict fields default to empty via
    initial_state() — never leave them unset.
    """

    job_id: str
    source_identifier: str
    chunk_ids: list[str]

    # --- Scanner outputs ---
    document_metadata: dict  # jurisdiction, effective_dates, is_amendment, …

    # --- Interpreter outputs ---
    mappings: list[dict]   # [{requirement, object_class, operation_type, …}]
    unknowns: list[str]    # collected from mappings[*].unknowns

    # --- Clarification outputs ---
    clarification_questions: list[dict]  # generated questions pending HR input
    clarifications: list[dict]           # answered/skipped questions from resume

    # --- Risk outputs ---
    conflicts: list[dict]  # [{rule, conflict_description, severity, citations}]

    # --- Reviewer outputs ---
    canonical_output: dict  # full canonical task specification

    # --- Control ---
    status: str        # "running" | "awaiting_clarification" | "complete" | "error"
    errors: list[str]  # accumulated error messages


def initial_state(
    *,
    job_id: str,
    source_identifier: str,
    chunk_ids: list[str],
) -> PipelineState:
    """Return a fresh PipelineState with all optional fields initialised to empty."""
    return PipelineState(
        job_id=job_id,
        source_identifier=source_identifier,
        chunk_ids=chunk_ids,
        document_metadata={},
        mappings=[],
        unknowns=[],
        clarification_questions=[],
        clarifications=[],
        conflicts=[],
        canonical_output={},
        status="running",
        errors=[],
    )
```

- [ ] Run tests — verify they pass:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_pipeline_state.py -v
```

Expected: `4 passed`

- [ ] Commit:

```bash
git add agents/pipeline/ agents/tests/test_pipeline_state.py
git commit -m "feat(agents): PipelineState TypedDict with initial_state() factory"
```

---

### Task 3: JSON parser utility

**Files:**
- Create: `agents/pipeline/utils.py`
- Create: `agents/tests/test_pipeline_utils.py`

- [ ] Write the failing test (`agents/tests/test_pipeline_utils.py`):

```python
"""Tests for parse_llm_json — strips markdown fences and parses JSON."""
import json
import pytest
from agents.pipeline.utils import parse_llm_json


def test_parses_plain_json():
    text = '{"key": "value", "n": 42}'
    result = parse_llm_json(text)
    assert result == {"key": "value", "n": 42}


def test_strips_json_code_fence():
    text = '```json\n{"mappings": []}\n```'
    assert parse_llm_json(text) == {"mappings": []}


def test_strips_bare_code_fence():
    text = '```\n{"conflicts": []}\n```'
    assert parse_llm_json(text) == {"conflicts": []}


def test_strips_leading_trailing_whitespace():
    text = '  \n  {"a": 1}  \n  '
    assert parse_llm_json(text) == {"a": 1}


def test_raises_on_malformed_json():
    with pytest.raises(json.JSONDecodeError):
        parse_llm_json('{"unclosed": ')


def test_raises_on_empty_string():
    with pytest.raises((json.JSONDecodeError, ValueError)):
        parse_llm_json("")


def test_parses_nested_object():
    payload = {
        "task_steps": [
            {"step_number": 1, "title": "Create Deduction", "evals": []}
        ]
    }
    text = json.dumps(payload)
    assert parse_llm_json(text) == payload
```

- [ ] Run — verify fail:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_pipeline_utils.py -v
```

Expected: `ModuleNotFoundError: No module named 'agents.pipeline.utils'`

- [ ] Create `agents/pipeline/utils.py`:

```python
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
```

- [ ] Run tests — verify pass:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_pipeline_utils.py -v
```

Expected: `7 passed`

- [ ] Commit:

```bash
git add agents/pipeline/utils.py agents/tests/test_pipeline_utils.py
git commit -m "feat(agents): parse_llm_json utility — strips markdown fences before parsing"
```

---

### Task 4: Callback helper

**Files:**
- Create: `agents/pipeline/callbacks.py`
- Create: `agents/tests/test_pipeline_callbacks.py`

- [ ] Write the failing test (`agents/tests/test_pipeline_callbacks.py`):

```python
"""Tests for post_node_callback — correct payload, headers, and silent failure."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, patch, call

from agents.pipeline.callbacks import post_node_callback


@pytest.mark.asyncio
async def test_posts_to_correct_url():
    mock_post = AsyncMock()
    mock_post.return_value.status_code = 200
    with patch("agents.pipeline.callbacks.httpx.AsyncClient") as MockClient:
        instance = MockClient.return_value.__aenter__.return_value
        instance.post = mock_post
        await post_node_callback(
            job_id="job-1",
            node="scanner",
            status="complete",
            summary="2 chunks",
            backend_url="http://backend:3001",
            callback_secret="secret123",
        )
    mock_post.assert_awaited_once()
    args, kwargs = mock_post.call_args
    assert args[0] == "http://backend:3001/api/jobs/job-1/callback"


@pytest.mark.asyncio
async def test_sends_correct_header():
    mock_post = AsyncMock()
    with patch("agents.pipeline.callbacks.httpx.AsyncClient") as MockClient:
        instance = MockClient.return_value.__aenter__.return_value
        instance.post = mock_post
        await post_node_callback(
            job_id="j",
            node="interpreter",
            status="complete",
            summary="ok",
            backend_url="http://backend:3001",
            callback_secret="mysecret",
        )
    _, kwargs = mock_post.call_args
    assert kwargs["headers"]["X-Callback-Secret"] == "mysecret"


@pytest.mark.asyncio
async def test_payload_contains_node_status_summary():
    mock_post = AsyncMock()
    with patch("agents.pipeline.callbacks.httpx.AsyncClient") as MockClient:
        instance = MockClient.return_value.__aenter__.return_value
        instance.post = mock_post
        await post_node_callback(
            job_id="j",
            node="risk",
            status="complete",
            summary="1 conflict found",
            backend_url="http://backend:3001",
            callback_secret="s",
        )
    _, kwargs = mock_post.call_args
    payload = kwargs["json"]
    assert payload["node"] == "risk"
    assert payload["status"] == "complete"
    assert payload["summary"] == "1 conflict found"


@pytest.mark.asyncio
async def test_extra_fields_merged_into_payload():
    mock_post = AsyncMock()
    with patch("agents.pipeline.callbacks.httpx.AsyncClient") as MockClient:
        instance = MockClient.return_value.__aenter__.return_value
        instance.post = mock_post
        await post_node_callback(
            job_id="j",
            node="scanner",
            status="complete",
            summary="ok",
            backend_url="http://backend:3001",
            callback_secret="s",
            extra={"document_metadata": {"jurisdiction": "MN"}},
        )
    _, kwargs = mock_post.call_args
    assert kwargs["json"]["document_metadata"] == {"jurisdiction": "MN"}


@pytest.mark.asyncio
async def test_http_error_does_not_raise():
    """Callback failures must never crash the pipeline."""
    with patch("agents.pipeline.callbacks.httpx.AsyncClient") as MockClient:
        instance = MockClient.return_value.__aenter__.return_value
        instance.post = AsyncMock(side_effect=Exception("connection refused"))
        # Should not raise
        await post_node_callback(
            job_id="j",
            node="scanner",
            status="error",
            summary="fail",
            backend_url="http://backend:3001",
            callback_secret="s",
        )
```

- [ ] Run — verify fail:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_pipeline_callbacks.py -v
```

Expected: `ModuleNotFoundError: No module named 'agents.pipeline.callbacks'`

- [ ] Create `agents/pipeline/callbacks.py`:

```python
"""Callback helper for posting node status updates to the Node.js backend."""
from __future__ import annotations

import logging

import httpx

logger = logging.getLogger(__name__)


async def post_node_callback(
    *,
    job_id: str,
    node: str,
    status: str,
    summary: str,
    backend_url: str,
    callback_secret: str,
    extra: dict | None = None,
) -> None:
    """POST a node status update to the backend callback endpoint.

    Failures are logged and swallowed — a callback failure must never crash
    the pipeline.  The job may appear stale in the UI but will still complete.

    Args:
        job_id: Job being updated.
        node: Name of the pipeline node (e.g. "scanner", "reviewer").
        status: Node status string (e.g. "complete", "error", "awaiting_clarification").
        summary: One-line human-readable summary shown in the Progress View.
        backend_url: Base URL for the backend (e.g. "http://backend:3001").
        callback_secret: Value for the X-Callback-Secret header.
        extra: Additional fields merged into the payload (e.g. {"document_metadata": {...}}).
    """
    payload: dict = {"node": node, "status": status, "summary": summary}
    if extra:
        payload.update(extra)

    try:
        async with httpx.AsyncClient() as client:
            await client.post(
                f"{backend_url}/api/jobs/{job_id}/callback",
                json=payload,
                headers={"X-Callback-Secret": callback_secret},
                timeout=10.0,
            )
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "[callback] job=%s node=%s failed to POST callback: %s",
            job_id,
            node,
            exc,
        )
```

- [ ] Run tests — verify pass:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_pipeline_callbacks.py -v
```

Expected: `5 passed`

- [ ] Commit:

```bash
git add agents/pipeline/callbacks.py agents/tests/test_pipeline_callbacks.py
git commit -m "feat(agents): post_node_callback helper with silent failure on HTTP errors"
```

---

### Task 5: Resource loaders

**Files:**
- Create: `agents/pipeline/resources.py`

No separate test file needed — resources are tested implicitly via node tests. But add a smoke-test to the node test file in Task 6.

- [ ] Create `agents/pipeline/resources.py`:

```python
"""Cached loaders for YAML configuration files injected into agent prompts."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

# Canonical paths relative to the agents package root
_AGENTS_ROOT = Path(__file__).parent.parent  # agents/
_TAXONOMY_PATH = _AGENTS_ROOT / "hr_taxonomy.yaml"
_POLICY_PATH = _AGENTS_ROOT / "policies" / "baseline.yaml"


@lru_cache(maxsize=1)
def load_taxonomy_yaml() -> str:
    """Return the full contents of agents/hr_taxonomy.yaml as a string.

    Cached after first call — file is read once per process lifetime.

    Raises:
        FileNotFoundError: If hr_taxonomy.yaml is missing.
    """
    if not _TAXONOMY_PATH.exists():
        raise FileNotFoundError(f"HR taxonomy not found: {_TAXONOMY_PATH}")
    return _TAXONOMY_PATH.read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def load_baseline_policy() -> str:
    """Return the full contents of agents/policies/baseline.yaml as a string.

    Cached after first call — file is read once per process lifetime.

    Raises:
        FileNotFoundError: If baseline.yaml is missing.
    """
    if not _POLICY_PATH.exists():
        raise FileNotFoundError(f"Baseline policy not found: {_POLICY_PATH}")
    return _POLICY_PATH.read_text(encoding="utf-8")
```

- [ ] Commit:

```bash
git add agents/pipeline/resources.py
git commit -m "feat(agents): cached resource loaders for HR taxonomy and baseline policy YAML"
```

---

### Task 6: Scanner and Interpreter nodes

**Files:**
- Create: `agents/pipeline/nodes/scanner.py`
- Create: `agents/pipeline/nodes/interpreter.py`
- Create: `agents/tests/test_pipeline_nodes.py` (first two node tests)

- [ ] Write the failing scanner + interpreter tests (`agents/tests/test_pipeline_nodes.py`):

```python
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
```

- [ ] Run — verify fail:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_pipeline_nodes.py -v
```

Expected: `ModuleNotFoundError: No module named 'agents.pipeline.nodes.scanner'`

- [ ] Create `agents/pipeline/nodes/scanner.py`:

```python
"""Scanner node factory.

Retrieves document chunks, calls the Scanner LLM, and parses document metadata
(jurisdiction, effective dates, is_amendment, etc.).
"""
from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Callable, Awaitable

from agents.llm.prompts.scanner import scanner_system_prompt, scanner_user_prompt
from agents.pipeline.callbacks import post_node_callback
from agents.pipeline.state import PipelineState
from agents.pipeline.utils import parse_llm_json

if TYPE_CHECKING:
    from agents.ingestion.chromadb_store import ChromaDBStore
    from agents.llm.adapter import LLMAdapter

logger = logging.getLogger(__name__)


def make_scanner_node(
    *,
    llm: "LLMAdapter",
    store: "ChromaDBStore",
    backend_url: str,
    callback_secret: str,
) -> Callable[[PipelineState], Awaitable[dict]]:
    """Return an async LangGraph node that runs the Scanner agent."""

    async def scanner_node(state: PipelineState) -> dict:
        job_id = state["job_id"]
        source_identifier = state["source_identifier"]
        chunk_ids = state["chunk_ids"]

        logger.info("[scanner] job=%s chunks=%d", job_id, len(chunk_ids))

        # Retrieve chunk texts from ChromaDB
        chunks = await asyncio.to_thread(store.get_by_ids, chunk_ids)
        texts = [c["text"] for c in chunks]

        # Build prompts and call LLM
        system = scanner_system_prompt()
        user = scanner_user_prompt(chunks=texts, source_identifier=source_identifier)
        response_text = await asyncio.to_thread(llm.complete, system=system, user=user)

        # Parse JSON response
        metadata = parse_llm_json(response_text)

        summary = (
            f"Jurisdiction: {metadata.get('jurisdiction', 'unknown')} | "
            f"Effective: {metadata.get('effective_dates', [])} | "
            f"Amendment: {metadata.get('is_amendment', False)}"
        )
        logger.info("[scanner] job=%s %s", job_id, summary)

        await post_node_callback(
            job_id=job_id,
            node="scanner",
            status="complete",
            summary=summary,
            backend_url=backend_url,
            callback_secret=callback_secret,
            extra={"document_metadata": metadata},
        )

        return {"document_metadata": metadata}

    return scanner_node
```

- [ ] Create `agents/pipeline/nodes/interpreter.py`:

```python
"""Interpreter node factory.

Maps each legal requirement to HR object classes and operations from the taxonomy.
Extracts unknowns (missing rates, ambiguous dates, etc.) for the Clarification node.
"""
from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Callable, Awaitable

from agents.llm.prompts.interpreter import interpreter_system_prompt, interpreter_user_prompt
from agents.pipeline.callbacks import post_node_callback
from agents.pipeline.state import PipelineState
from agents.pipeline.utils import parse_llm_json

if TYPE_CHECKING:
    from agents.ingestion.chromadb_store import ChromaDBStore
    from agents.llm.adapter import LLMAdapter

logger = logging.getLogger(__name__)


def make_interpreter_node(
    *,
    llm: "LLMAdapter",
    store: "ChromaDBStore",
    taxonomy_yaml: str,
    backend_url: str,
    callback_secret: str,
) -> Callable[[PipelineState], Awaitable[dict]]:
    """Return an async LangGraph node that runs the Interpreter agent."""

    async def interpreter_node(state: PipelineState) -> dict:
        job_id = state["job_id"]
        source_identifier = state["source_identifier"]
        chunk_ids = state["chunk_ids"]
        document_metadata = state["document_metadata"]

        logger.info("[interpreter] job=%s chunks=%d", job_id, len(chunk_ids))

        # Retrieve chunk texts from ChromaDB
        chunks = await asyncio.to_thread(store.get_by_ids, chunk_ids)
        texts = [c["text"] for c in chunks]

        # Build prompts and call LLM
        system = interpreter_system_prompt(taxonomy_yaml=taxonomy_yaml)
        user = interpreter_user_prompt(
            chunks=texts,
            source_identifier=source_identifier,
            document_metadata=document_metadata,
        )
        response_text = await asyncio.to_thread(llm.complete, system=system, user=user)

        # Parse JSON response
        parsed = parse_llm_json(response_text)
        mappings: list[dict] = parsed.get("mappings", [])

        # Flatten unknowns from all mappings
        unknowns: list[str] = [
            unknown
            for mapping in mappings
            for unknown in mapping.get("unknowns", [])
        ]

        summary = f"{len(mappings)} requirement(s) mapped, {len(unknowns)} unknown(s)"
        logger.info("[interpreter] job=%s %s", job_id, summary)

        await post_node_callback(
            job_id=job_id,
            node="interpreter",
            status="complete",
            summary=summary,
            backend_url=backend_url,
            callback_secret=callback_secret,
            extra={"mappings": mappings},
        )

        return {"mappings": mappings, "unknowns": unknowns}

    return interpreter_node
```

- [ ] Run node tests — verify the scanner + interpreter tests pass:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_pipeline_nodes.py -v
```

Expected: `7 passed`

- [ ] Commit:

```bash
git add agents/pipeline/nodes/scanner.py agents/pipeline/nodes/interpreter.py \
  agents/tests/test_pipeline_nodes.py
git commit -m "feat(agents): Scanner and Interpreter node factories"
```

---

### Task 7: Clarification, Risk, and Reviewer nodes

**Files:**
- Create: `agents/pipeline/nodes/clarification.py`
- Create: `agents/pipeline/nodes/risk.py`
- Create: `agents/pipeline/nodes/reviewer.py`
- Modify: `agents/tests/test_pipeline_nodes.py` (append tests)

- [ ] Append clarification, risk, and reviewer tests to `agents/tests/test_pipeline_nodes.py`:

```python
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
```

- [ ] Run — verify fail on the new tests:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_pipeline_nodes.py -v
```

Expected: `ModuleNotFoundError: No module named 'agents.pipeline.nodes.clarification'`

- [ ] Create `agents/pipeline/nodes/clarification.py`:

```python
"""Clarification node factory.

Converts Interpreter unknowns into structured clarification questions.
If there are no unknowns, skips the LLM call and posts a complete callback.
If questions are generated, posts an awaiting_clarification callback.
"""
from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Callable, Awaitable

from agents.llm.prompts.clarification import (
    clarification_system_prompt,
    clarification_user_prompt,
)
from agents.pipeline.callbacks import post_node_callback
from agents.pipeline.state import PipelineState
from agents.pipeline.utils import parse_llm_json

if TYPE_CHECKING:
    from agents.llm.adapter import LLMAdapter

logger = logging.getLogger(__name__)


def make_clarification_node(
    *,
    llm: "LLMAdapter",
    backend_url: str,
    callback_secret: str,
) -> Callable[[PipelineState], Awaitable[dict]]:
    """Return an async LangGraph node that runs the Clarification agent."""

    async def clarification_node(state: PipelineState) -> dict:
        job_id = state["job_id"]
        unknowns = state["unknowns"]

        if not unknowns:
            logger.info("[clarification] job=%s no unknowns — skipping", job_id)
            await post_node_callback(
                job_id=job_id,
                node="clarification",
                status="complete",
                summary="No clarification questions needed.",
                backend_url=backend_url,
                callback_secret=callback_secret,
            )
            return {"clarification_questions": []}

        logger.info("[clarification] job=%s unknowns=%d", job_id, len(unknowns))

        system = clarification_system_prompt()
        user = clarification_user_prompt(
            unknowns=unknowns,
            source_identifier=state["source_identifier"],
            mappings=state["mappings"],
        )
        response_text = await asyncio.to_thread(llm.complete, system=system, user=user)

        parsed = parse_llm_json(response_text)
        questions: list[dict] = parsed.get("clarifications", [])

        summary = f"{len(questions)} clarification question(s) generated."
        logger.info("[clarification] job=%s %s", job_id, summary)

        await post_node_callback(
            job_id=job_id,
            node="clarification",
            status="awaiting_clarification",
            summary=summary,
            backend_url=backend_url,
            callback_secret=callback_secret,
            extra={"clarification_questions": questions},
        )

        return {"clarification_questions": questions}

    return clarification_node
```

- [ ] Create `agents/pipeline/nodes/risk.py`:

```python
"""Risk node factory.

Compares regulatory mappings against the baseline policy to identify conflicts.
"""
from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Callable, Awaitable

from agents.llm.prompts.risk import risk_system_prompt, risk_user_prompt
from agents.pipeline.callbacks import post_node_callback
from agents.pipeline.state import PipelineState
from agents.pipeline.utils import parse_llm_json

if TYPE_CHECKING:
    from agents.llm.adapter import LLMAdapter

logger = logging.getLogger(__name__)


def make_risk_node(
    *,
    llm: "LLMAdapter",
    baseline_policy: str,
    backend_url: str,
    callback_secret: str,
) -> Callable[[PipelineState], Awaitable[dict]]:
    """Return an async LangGraph node that runs the Risk agent."""

    async def risk_node(state: PipelineState) -> dict:
        job_id = state["job_id"]
        mappings = state["mappings"]
        document_metadata = state["document_metadata"]

        logger.info("[risk] job=%s mappings=%d", job_id, len(mappings))

        system = risk_system_prompt(baseline_policy=baseline_policy)
        user = risk_user_prompt(
            mappings=mappings,
            source_identifier=state["source_identifier"],
            document_metadata=document_metadata,
        )
        response_text = await asyncio.to_thread(llm.complete, system=system, user=user)

        parsed = parse_llm_json(response_text)
        conflicts: list[dict] = parsed.get("conflicts", [])

        blocking = sum(1 for c in conflicts if c.get("severity") == "blocking")
        summary = f"{len(conflicts)} conflict(s) found ({blocking} blocking)."
        logger.info("[risk] job=%s %s", job_id, summary)

        await post_node_callback(
            job_id=job_id,
            node="risk",
            status="complete",
            summary=summary,
            backend_url=backend_url,
            callback_secret=callback_secret,
            extra={"conflicts": conflicts},
        )

        return {"conflicts": conflicts}

    return risk_node
```

- [ ] Create `agents/pipeline/nodes/reviewer.py`:

```python
"""Reviewer node factory.

Assembles the canonical agent-executable task specification from mappings,
conflicts, and clarifications.  The canonical output is posted to the backend
as the job's final result.
"""
from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Callable, Awaitable

from agents.llm.prompts.reviewer import reviewer_system_prompt, reviewer_user_prompt
from agents.pipeline.callbacks import post_node_callback
from agents.pipeline.state import PipelineState
from agents.pipeline.utils import parse_llm_json

if TYPE_CHECKING:
    from agents.llm.adapter import LLMAdapter

logger = logging.getLogger(__name__)


def make_reviewer_node(
    *,
    llm: "LLMAdapter",
    taxonomy_yaml: str,
    backend_url: str,
    callback_secret: str,
) -> Callable[[PipelineState], Awaitable[dict]]:
    """Return an async LangGraph node that runs the Reviewer agent."""

    async def reviewer_node(state: PipelineState) -> dict:
        job_id = state["job_id"]
        mappings = state["mappings"]
        conflicts = state["conflicts"]
        clarifications = state["clarifications"]
        document_metadata = state["document_metadata"]

        logger.info(
            "[reviewer] job=%s mappings=%d conflicts=%d clarifications=%d",
            job_id,
            len(mappings),
            len(conflicts),
            len(clarifications),
        )

        system = reviewer_system_prompt(taxonomy_yaml=taxonomy_yaml)
        user = reviewer_user_prompt(
            mappings=mappings,
            conflicts=conflicts,
            clarifications=clarifications,
            source_identifier=state["source_identifier"],
            document_metadata=document_metadata,
        )
        response_text = await asyncio.to_thread(llm.complete, system=system, user=user)

        canonical_output = parse_llm_json(response_text)
        step_count = len(canonical_output.get("task_steps", []))
        summary = f"{step_count} task step(s) generated."
        logger.info("[reviewer] job=%s %s", job_id, summary)

        await post_node_callback(
            job_id=job_id,
            node="reviewer",
            status="complete",
            summary=summary,
            backend_url=backend_url,
            callback_secret=callback_secret,
            extra={"canonicalOutput": canonical_output},
        )

        return {"canonical_output": canonical_output, "status": "complete"}

    return reviewer_node
```

- [ ] Run all node tests — verify all pass:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_pipeline_nodes.py -v
```

Expected: `19 passed`

- [ ] Commit:

```bash
git add agents/pipeline/nodes/ agents/tests/test_pipeline_nodes.py
git commit -m "feat(agents): Clarification, Risk, and Reviewer node factories"
```

---

### Task 8: Pipeline runner

**Files:**
- Create: `agents/pipeline/runner.py`
- Create: `agents/tests/test_pipeline_runner.py`

- [ ] Write the failing tests (`agents/tests/test_pipeline_runner.py`):

```python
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
```

- [ ] Run — verify fail:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_pipeline_runner.py -v
```

Expected: `ModuleNotFoundError: No module named 'agents.pipeline.runner'`

- [ ] Create `agents/pipeline/runner.py`:

```python
"""Pipeline runner — orchestrates part1 (Scanner + Interpreter + Clarification)
and part2 (Risk + Reviewer) LangGraph sub-graphs.

Clarification pause/resume:
  - After part1, if clarification_questions is non-empty the caller is responsible
    for saving state and waiting for user answers.
  - run_part2() accepts optional clarification_answers to merge before running.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from langgraph.graph import StateGraph, END

from agents.pipeline.nodes.clarification import make_clarification_node
from agents.pipeline.nodes.interpreter import make_interpreter_node
from agents.pipeline.nodes.reviewer import make_reviewer_node
from agents.pipeline.nodes.risk import make_risk_node
from agents.pipeline.nodes.scanner import make_scanner_node
from agents.pipeline.state import PipelineState

if TYPE_CHECKING:
    from agents.ingestion.chromadb_store import ChromaDBStore
    from agents.llm.adapter import LLMAdapter

logger = logging.getLogger(__name__)


class PipelineRunner:
    """Manages the two-phase LangGraph pipeline for a single job.

    Args:
        llm: Instantiated LLM adapter (from get_llm(settings)).
        store: ChromaDB store for chunk retrieval.
        taxonomy_yaml: Contents of hr_taxonomy.yaml.
        baseline_policy: Contents of policies/baseline.yaml.
        backend_url: Backend callback base URL (e.g. "http://backend:3001").
        callback_secret: Shared secret for X-Callback-Secret header.
    """

    def __init__(
        self,
        *,
        llm: "LLMAdapter",
        store: "ChromaDBStore",
        taxonomy_yaml: str,
        baseline_policy: str,
        backend_url: str,
        callback_secret: str,
    ) -> None:
        self._llm = llm
        self._store = store
        self._taxonomy_yaml = taxonomy_yaml
        self._baseline_policy = baseline_policy
        self._backend_url = backend_url
        self._callback_secret = callback_secret

        node_kwargs = dict(
            backend_url=backend_url,
            callback_secret=callback_secret,
        )

        # ── Part 1: Scanner → Interpreter → Clarification ────────────────────
        part1 = StateGraph(PipelineState)
        part1.add_node("scanner", make_scanner_node(llm=llm, store=store, **node_kwargs))
        part1.add_node(
            "interpreter",
            make_interpreter_node(llm=llm, store=store, taxonomy_yaml=taxonomy_yaml, **node_kwargs),
        )
        part1.add_node("clarification", make_clarification_node(llm=llm, **node_kwargs))
        part1.set_entry_point("scanner")
        part1.add_edge("scanner", "interpreter")
        part1.add_edge("interpreter", "clarification")
        part1.add_edge("clarification", END)
        self._part1 = part1.compile()

        # ── Part 2: Risk → Reviewer ───────────────────────────────────────────
        part2 = StateGraph(PipelineState)
        part2.add_node(
            "risk",
            make_risk_node(llm=llm, baseline_policy=baseline_policy, **node_kwargs),
        )
        part2.add_node(
            "reviewer",
            make_reviewer_node(llm=llm, taxonomy_yaml=taxonomy_yaml, **node_kwargs),
        )
        part2.set_entry_point("risk")
        part2.add_edge("risk", "reviewer")
        part2.add_edge("reviewer", END)
        self._part2 = part2.compile()

    async def run_part1(self, state: PipelineState) -> PipelineState:
        """Run Scanner → Interpreter → Clarification.

        Returns the updated state.  If state["clarification_questions"] is
        non-empty afterwards, the caller should pause and wait for answers
        (state["status"] will be "awaiting_clarification").
        """
        result: PipelineState = await self._part1.ainvoke(state)
        if result.get("clarification_questions"):
            result["status"] = "awaiting_clarification"
        return result

    async def run_part2(
        self,
        state: PipelineState,
        clarification_answers: list[dict] | None = None,
    ) -> PipelineState:
        """Run Risk → Reviewer, optionally merging clarification answers first.

        Args:
            state: State from a completed or resumed part1 run.
            clarification_answers: User-submitted answers/skips from the backend.
                                   Merged into state["clarifications"] before running.

        Returns:
            Updated state with canonical_output populated.
        """
        if clarification_answers is not None:
            state = dict(state)  # type: ignore[assignment]
            state["clarifications"] = clarification_answers  # type: ignore[index]

        result: PipelineState = await self._part2.ainvoke(state)
        return result
```

- [ ] Run runner tests — verify all pass:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_pipeline_runner.py -v
```

Expected: `4 passed`

- [ ] Commit:

```bash
git add agents/pipeline/runner.py agents/tests/test_pipeline_runner.py
git commit -m "feat(agents): PipelineRunner with two-phase LangGraph part1/part2 graphs"
```

---

### Task 9: Wire pipeline into routes.py

**Files:**
- Modify: `agents/api/routes.py`

Replace the current `_run_scanner()` background task with the full pipeline. Add `/resume/{job_id}` endpoint. The existing test (`test_health.py`) must still pass.

- [ ] Replace `agents/api/routes.py` entirely with the following:

```python
"""FastAPI routes for the compliance-workflow agents service.

Phase 4: /analyze runs the full two-phase pipeline
(Scanner → Interpreter → Clarification → Risk → Reviewer).

Clarification pause/resume flow:
  1. run_part1() posts an "awaiting_clarification" callback if questions are generated
     and saves state to _paused_states.
  2. The backend serves questions to the frontend via GET /api/jobs/:id/clarifications.
  3. User submits answers via POST /api/jobs/:id/clarifications on the backend.
  4. The backend calls POST /resume/{job_id} on this service with the answers.
  5. run_part2() resumes with answers merged in and posts the final canonicalOutput.
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel

from agents.config import Settings, get_settings
from agents.ingestion.chromadb_store import ChromaDBStore
from agents.ingestion.pipeline import ingest_document
from agents.llm.adapter import get_llm
from agents.pipeline.callbacks import post_node_callback
from agents.pipeline.resources import load_baseline_policy, load_taxonomy_yaml
from agents.pipeline.runner import PipelineRunner
from agents.pipeline.state import PipelineState, initial_state

logger = logging.getLogger(__name__)

router = APIRouter()

# In-memory store for paused pipeline states (job_id → PipelineState)
# Lives for the process lifetime; cleared when a job resumes or errors.
_paused_states: dict[str, PipelineState] = {}


# ── Request / Response models ─────────────────────────────────────────────────

class JobManifest(BaseModel):
    job_id: str
    file_path: str
    source_identifier: str
    output_formats: list[str]


class ResumeRequest(BaseModel):
    clarification_answers: list[dict]


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "agents"}


@router.post("/analyze", status_code=202)
async def analyze(
    manifest: JobManifest,
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    """Accept a job manifest and start the full pipeline in the background."""
    background_tasks.add_task(_run_pipeline, manifest, settings)
    return {"job_id": manifest.job_id, "status": "queued"}


@router.post("/resume/{job_id}", status_code=202)
async def resume(
    job_id: str,
    body: ResumeRequest,
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    """Resume a paused pipeline with user-submitted clarification answers.

    Called by the backend after the user submits answers to clarification questions.
    """
    if job_id not in _paused_states:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"No paused pipeline for job {job_id!r}")

    state = _paused_states.pop(job_id)
    background_tasks.add_task(
        _run_part2, state, body.clarification_answers, settings
    )
    return {"job_id": job_id, "status": "resuming"}


# ── Background tasks ──────────────────────────────────────────────────────────

async def _run_pipeline(manifest: JobManifest, settings: Settings) -> None:
    """Full pipeline background task: ingestion → part1 → (pause?) → part2."""
    data_dir = Path(settings.data_dir)
    backend_url = f"http://backend:{settings.backend_port}"

    # ── 1. Ingestion (blocking I/O — run in thread pool) ─────────────────────
    try:
        result = await asyncio.to_thread(
            ingest_document,
            file_path=Path(manifest.file_path),
            job_id=manifest.job_id,
            source_identifier=manifest.source_identifier,
            data_dir=data_dir,
        )
    except Exception as exc:
        logger.exception("[pipeline] job=%s ingestion failed", manifest.job_id)
        await post_node_callback(
            job_id=manifest.job_id,
            node="scanner",
            status="error",
            summary=f"Ingestion failed: {exc}",
            backend_url=backend_url,
            callback_secret=settings.internal_callback_secret,
        )
        return

    # ── 2. Build runner ───────────────────────────────────────────────────────
    llm = get_llm(settings)
    store = ChromaDBStore(data_dir=data_dir)
    runner = PipelineRunner(
        llm=llm,
        store=store,
        taxonomy_yaml=load_taxonomy_yaml(),
        baseline_policy=load_baseline_policy(),
        backend_url=backend_url,
        callback_secret=settings.internal_callback_secret,
    )

    state = initial_state(
        job_id=manifest.job_id,
        source_identifier=manifest.source_identifier,
        chunk_ids=result.chunk_ids,
    )

    # ── 3. Part 1: Scanner → Interpreter → Clarification ────────────────────
    try:
        state = await runner.run_part1(state)
    except Exception as exc:
        logger.exception("[pipeline] job=%s part1 failed", manifest.job_id)
        await post_node_callback(
            job_id=manifest.job_id,
            node="pipeline",
            status="error",
            summary=f"Pipeline failed in part1: {exc}",
            backend_url=backend_url,
            callback_secret=settings.internal_callback_secret,
        )
        return

    # ── 4. Pause if clarification questions were generated ───────────────────
    if state.get("clarification_questions"):
        _paused_states[manifest.job_id] = state
        logger.info(
            "[pipeline] job=%s paused — %d clarification question(s) pending",
            manifest.job_id,
            len(state["clarification_questions"]),
        )
        return  # Part 2 will run when /resume/{job_id} is called

    # ── 5. Part 2: Risk → Reviewer ────────────────────────────────────────────
    await _run_part2(state, [], settings)


async def _run_part2(
    state: PipelineState,
    clarification_answers: list[dict],
    settings: Settings,
) -> None:
    """Run Risk → Reviewer and post the final canonicalOutput callback."""
    backend_url = f"http://backend:{settings.backend_port}"
    data_dir = Path(settings.data_dir)

    llm = get_llm(settings)
    store = ChromaDBStore(data_dir=data_dir)
    runner = PipelineRunner(
        llm=llm,
        store=store,
        taxonomy_yaml=load_taxonomy_yaml(),
        baseline_policy=load_baseline_policy(),
        backend_url=backend_url,
        callback_secret=settings.internal_callback_secret,
    )

    try:
        await runner.run_part2(state, clarification_answers=clarification_answers or None)
    except Exception as exc:
        logger.exception("[pipeline] job=%s part2 failed", state["job_id"])
        await post_node_callback(
            job_id=state["job_id"],
            node="pipeline",
            status="error",
            summary=f"Pipeline failed in part2: {exc}",
            backend_url=backend_url,
            callback_secret=settings.internal_callback_secret,
        )
```

- [ ] Run the health check test to confirm the endpoint still works:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_health.py -v
```

Expected: `1 passed`

- [ ] Commit:

```bash
git add agents/api/routes.py
git commit -m "feat(agents): wire full two-phase pipeline into /analyze; add /resume/{job_id}"
```

---

### Task 10: Backend clarification endpoints

**Files:**
- Modify: `backend/src/jobs/jobStore.ts`
- Modify: `backend/src/jobs/jobRouter.ts`
- Create: `backend/tests/clarification.test.ts`

- [ ] Write the failing backend tests (`backend/tests/clarification.test.ts`):

```typescript
import { describe, it, expect, vi } from 'vitest';
import request from 'supertest';

process.env.INTERNAL_CALLBACK_SECRET = 'test-secret';
process.env.BACKEND_PORT = '3001';

const { default: app } = await import('../src/index');
const SECRET = 'test-secret';

// Helper: create a job and inject clarification questions via callback
async function createJobWithQuestions() {
  const create = await request(app)
    .post('/api/jobs')
    .send({ sourceIdentifier: 'test.pdf', outputFormats: ['canonical-json'] });
  const jobId = create.body.id;

  // Simulate agents posting awaiting_clarification callback
  await request(app)
    .post(`/api/jobs/${jobId}/callback`)
    .set('X-Callback-Secret', SECRET)
    .send({
      node: 'clarification',
      status: 'awaiting_clarification',
      summary: '2 questions generated',
      clarification_questions: [
        { parameter: 'rate', question_type: 'free_text', options: [], skippable: true },
        { parameter: 'applies_to', question_type: 'multi_choice', options: ['full_time_nonexempt', 'part_time'], skippable: true },
      ],
    });

  return jobId;
}

describe('GET /api/jobs/:id/clarifications', () => {
  it('returns 404 for unknown job', async () => {
    const res = await request(app).get('/api/jobs/does-not-exist/clarifications');
    expect(res.status).toBe(404);
  });

  it('returns empty array when job has no clarification questions', async () => {
    const create = await request(app)
      .post('/api/jobs')
      .send({ sourceIdentifier: 'x.pdf' });
    const res = await request(app).get(`/api/jobs/${create.body.id}/clarifications`);
    expect(res.status).toBe(200);
    expect(res.body.clarificationQuestions).toEqual([]);
  });

  it('returns questions when awaiting_clarification callback received', async () => {
    const jobId = await createJobWithQuestions();
    const res = await request(app).get(`/api/jobs/${jobId}/clarifications`);
    expect(res.status).toBe(200);
    expect(res.body.clarificationQuestions).toHaveLength(2);
    expect(res.body.clarificationQuestions[0].parameter).toBe('rate');
  });

  it('sets job status to awaiting_clarification after callback', async () => {
    const jobId = await createJobWithQuestions();
    const res = await request(app).get(`/api/jobs/${jobId}`);
    expect(res.body.status).toBe('awaiting_clarification');
  });
});

describe('POST /api/jobs/:id/clarifications', () => {
  it('returns 404 for unknown job', async () => {
    const res = await request(app)
      .post('/api/jobs/does-not-exist/clarifications')
      .send({ answers: [] });
    expect(res.status).toBe(404);
  });

  it('calls agents /resume endpoint with answers', async () => {
    const jobId = await createJobWithQuestions();

    // Mock the agents fetch call
    const mockFetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ job_id: jobId, status: 'resuming' }), { status: 202 })
    );
    vi.stubGlobal('fetch', mockFetch);

    const answers = [
      { parameter: 'rate', answer: '0.008', status: 'answered' },
      { parameter: 'applies_to', status: 'skipped', skipped_at: '2026-04-15T10:00:00Z' },
    ];
    const res = await request(app)
      .post(`/api/jobs/${jobId}/clarifications`)
      .send({ answers });

    expect(res.status).toBe(202);
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining(`/resume/${jobId}`),
      expect.objectContaining({ method: 'POST' })
    );

    vi.unstubAllGlobals();
  });

  it('returns 400 if answers field is missing', async () => {
    const jobId = await createJobWithQuestions();
    const res = await request(app)
      .post(`/api/jobs/${jobId}/clarifications`)
      .send({});
    expect(res.status).toBe(400);
  });
});
```

- [ ] Run — verify fail:

```bash
cd backend && INTERNAL_CALLBACK_SECRET=test-secret npx vitest run tests/clarification.test.ts
```

Expected: failures (routes not implemented yet)

- [ ] Modify `backend/src/jobs/jobStore.ts` — add `clarificationQuestions` to the `Job` interface:

```typescript
export type JobStatus =
  | 'queued' | 'running' | 'awaiting_clarification'
  | 'complete' | 'cancelled' | 'timed_out' | 'failed';

export interface Job {
  id: string;
  status: JobStatus;
  sourceIdentifier: string;
  outputFormats: string[];
  createdAt: string;
  updatedAt: string;
  nodeStatuses: Record<string, { status: string; summary?: string }>;
  clarificationQuestions: unknown[];
  canonicalOutput?: unknown;
  error?: string;
}

const store = new Map<string, Job>();

export const jobStore = {
  create(job: Job): void { store.set(job.id, job); },
  get(id: string): Job | undefined { return store.get(id); },
  list(): Job[] { return Array.from(store.values()); },
  update(id: string, patch: Partial<Job>): Job | undefined {
    const job = store.get(id);
    if (!job) return undefined;
    const updated = { ...job, ...patch, updatedAt: new Date().toISOString() };
    store.set(id, updated);
    return updated;
  },
};
```

- [ ] Modify `backend/src/jobs/jobRouter.ts` — update to: (1) initialise `clarificationQuestions: []` on job creation, (2) handle `awaiting_clarification` status in the callback handler, (3) add GET/POST clarification endpoints.

Replace the full file:

```typescript
import { Router } from 'express';
import { v4 as uuidv4 } from 'uuid';
import { jobStore, type JobStatus } from './jobStore.js';
import { callbackAuth } from '../middleware/callbackAuth.js';
import { config } from '../config.js';

const router = Router();

// ── POST /api/jobs — Create job ───────────────────────────────────────────────
router.post('/', (req, res) => {
  const job = {
    id: uuidv4(),
    status: 'queued' as JobStatus,
    sourceIdentifier: req.body.sourceIdentifier ?? 'unknown',
    outputFormats: req.body.outputFormats ?? ['canonical-json'],
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    nodeStatuses: {},
    clarificationQuestions: [],
  };
  jobStore.create(job);
  res.status(201).json(job);
});

// ── GET /api/jobs/:id — Get job ───────────────────────────────────────────────
router.get('/:id', (req, res) => {
  const job = jobStore.get(req.params.id);
  if (!job) { res.status(404).json({ error: 'Job not found' }); return; }
  res.json(job);
});

// ── POST /api/jobs/:id/callback — Agent status update ────────────────────────
router.post('/:id/callback', callbackAuth, (req, res) => {
  const job = jobStore.get(req.params.id);
  if (!job) { res.status(404).json({ error: 'Job not found' }); return; }

  const { node, status, summary, canonicalOutput, clarification_questions } = req.body;
  const nodeStatuses = { ...job.nodeStatuses, [node]: { status, summary } };

  const patch: Parameters<typeof jobStore.update>[1] = { nodeStatuses };

  if (status === 'awaiting_clarification' && Array.isArray(clarification_questions)) {
    patch.status = 'awaiting_clarification' as JobStatus;
    patch.clarificationQuestions = clarification_questions;
  } else if (canonicalOutput) {
    patch.canonicalOutput = canonicalOutput;
    patch.status = 'complete' as JobStatus;
  }

  const updated = jobStore.update(req.params.id, patch);
  res.json(updated);
});

// ── GET /api/jobs/:id/clarifications — Get pending questions ─────────────────
router.get('/:id/clarifications', (req, res) => {
  const job = jobStore.get(req.params.id);
  if (!job) { res.status(404).json({ error: 'Job not found' }); return; }
  res.json({ clarificationQuestions: job.clarificationQuestions });
});

// ── POST /api/jobs/:id/clarifications — Submit answers ───────────────────────
router.post('/:id/clarifications', async (req, res) => {
  const job = jobStore.get(req.params.id);
  if (!job) { res.status(404).json({ error: 'Job not found' }); return; }

  const { answers } = req.body;
  if (!Array.isArray(answers)) {
    res.status(400).json({ error: 'answers must be an array' });
    return;
  }

  // Call agents /resume endpoint to continue the pipeline
  const agentsUrl = `http://${config.agentsHost}:${config.agentsPort}`;
  try {
    const response = await fetch(`${agentsUrl}/resume/${req.params.id}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ clarification_answers: answers }),
      signal: AbortSignal.timeout(10_000),
    });
    if (!response.ok) {
      throw new Error(`Agents /resume returned HTTP ${response.status}`);
    }
  } catch (err) {
    res.status(502).json({ error: `Failed to resume pipeline: ${String(err)}` });
    return;
  }

  // Update job status back to running
  jobStore.update(req.params.id, { status: 'running' as JobStatus });
  res.status(202).json({ job_id: req.params.id, status: 'resuming' });
});

export { router as jobRouter };
```

- [ ] Run all backend tests:

```bash
cd backend && INTERNAL_CALLBACK_SECRET=test-secret npx vitest run
```

Expected: all tests pass (6 original + ~7 new = ~13 passed)

- [ ] Commit:

```bash
git add backend/src/jobs/jobStore.ts backend/src/jobs/jobRouter.ts \
  backend/tests/clarification.test.ts
git commit -m "feat(backend): clarification endpoints GET/POST + awaiting_clarification callback handling"
```

---

### Task 11: Docker build and full test suite

**Files:** (no new files — build and test)

- [ ] Build the Docker test image from the repo root:

```bash
docker build -t cwg-agents-test agents/ -f agents/Dockerfile
```

Expected: `Successfully built ...` (takes ~10 min on first build due to sentence-transformers + langgraph deps)

- [ ] Run the full agents test suite in the container:

```bash
docker run --rm \
  -e LLM_API_KEY=test \
  -e INTERNAL_CALLBACK_SECRET=test \
  cwg-agents-test \
  pytest agents/tests/ -v 2>&1
```

Expected output ends with:
```
===== NNN passed, M warnings in X.XXs =====
```

All previously-passing tests (142) plus the new pipeline tests must pass. If any fail, fix before committing.

- [ ] Run all backend unit tests:

```bash
cd backend && INTERNAL_CALLBACK_SECRET=test-secret npx vitest run
```

Expected: all pass.

- [ ] Commit the test run verification:

```bash
git add .
git status  # Verify nothing unexpected is staged
git commit -m "test(agents+backend): Phase 4 full test suite passes — pipeline nodes, runner, clarification endpoints"
```

---

### Task 12: Push and create PR

- [ ] Push the branch:

```bash
git push -u origin phase/4-agent-pipeline
```

- [ ] Create the PR:

```bash
gh pr create \
  --title "Phase 4: LangGraph agent pipeline (Scanner → Interpreter → Clarification → Risk → Reviewer)" \
  --base phase/3-llm-adapter \
  --body "$(cat <<'EOF'
## Summary

- **Two-phase LangGraph pipeline** — Part 1 (Scanner + Interpreter + Clarification) and Part 2 (Risk + Reviewer) share a \`PipelineState\` TypedDict. Part 1 pauses if clarification questions are generated; Part 2 resumes via a new \`/resume/{job_id}\` endpoint after user answers arrive.
- **Five node factories** — each node is a factory-produced async closure capturing its deps (LLM adapter, ChromaDB store, taxonomy/policy, callback URL). Deps are injected at \`PipelineRunner\` construction time, keeping node functions pure and testable.
- **\`parse_llm_json\` utility** — strips markdown code fences before \`json.loads\`, handling any LLM that wraps its response in \`\`\`json ... \`\`\`.
- **Clarification pause/resume** — after Clarification node, paused state is held in-memory (\`_paused_states\`); the new backend \`GET/POST /api/jobs/:id/clarifications\` endpoints serve questions and relay answers to \`/resume/{job_id}\` on the agents service.
- **Backend job store extended** — \`clarificationQuestions\` field added to \`Job\`; callback handler sets \`status: awaiting_clarification\` and stores questions when that status arrives.

## Test coverage

- \`test_pipeline_state.py\` — 4 tests
- \`test_pipeline_utils.py\` — 7 tests
- \`test_pipeline_callbacks.py\` — 5 tests
- \`test_pipeline_nodes.py\` — 19 tests (scanner, interpreter, clarification, risk, reviewer)
- \`test_pipeline_runner.py\` — 4 tests
- \`clarification.test.ts\` — 7 backend tests
- All 142 Phase 1-3 tests continue to pass

## Test plan

- [ ] \`docker run ... pytest agents/tests/ -v\` → all pass
- [ ] \`cd backend && npx vitest run\` → all pass
- [ ] Clarification pause: run_part1() with unknowns → status == "awaiting_clarification", questions populated
- [ ] Clarification skip: run_part1() with no unknowns → proceeds directly to risk + reviewer
- [ ] Resume: run_part2() with answers → clarifications merged into state

Generated with Claude Code
EOF
)"
```

---

## Self-Review

### Spec coverage

| Spec requirement | Covered by |
|---|---|
| LangGraph pipeline Scanner → Interpreter → Clarification → Risk → Reviewer | Tasks 6-8 (nodes), Task 8 (runner), Task 9 (routes) |
| Shared state schema (job_id, chunk_ids, document_metadata, mappings, conflicts, clarifications, canonical_output) | Task 2 (state.py) |
| Per-node status callbacks to Node.js backend | Tasks 6-7 (each node calls post_node_callback) |
| Canonical task specification generation | Task 7 (reviewer node) |
| File path → ingestion → chunk_ids → agent pipeline | Task 9 (routes.py) |
| Clarification pause point (awaiting_clarification status) | Tasks 7, 8, 9, 10 |
| GET/POST /api/jobs/:id/clarifications backend endpoints | Task 10 |
| /resume/{job_id} agents endpoint | Task 9 |

### Placeholder scan

None found — all code blocks are complete.

### Type consistency

- `PipelineState` defined in `state.py` (Task 2) — referenced identically throughout Tasks 3-9
- `post_node_callback` signature defined in `callbacks.py` (Task 4) — called identically in all node factories with `job_id=`, `node=`, `status=`, `summary=`, `backend_url=`, `callback_secret=`, `extra=` keyword args
- `make_{node}_node` factory signature: `(*, llm, store?, taxonomy_yaml?, baseline_policy?, backend_url, callback_secret) -> Callable[[PipelineState], Awaitable[dict]]` — consistent across Tasks 6-7
- `PipelineRunner.__init__` takes exactly the deps its nodes need — consistent with node factory signatures
- Backend `Job.clarificationQuestions: unknown[]` initialised as `[]` in `POST /api/jobs` (Task 10) — consistent with `GET /api/jobs/:id/clarifications` response shape
