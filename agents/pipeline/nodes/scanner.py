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
