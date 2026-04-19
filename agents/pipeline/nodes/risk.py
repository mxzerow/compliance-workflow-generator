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
