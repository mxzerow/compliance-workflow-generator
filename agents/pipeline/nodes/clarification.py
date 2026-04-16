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
