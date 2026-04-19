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
