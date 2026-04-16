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
