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
        part1: StateGraph = StateGraph(PipelineState)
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
        part2: StateGraph = StateGraph(PipelineState)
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
