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
