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
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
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
        raise HTTPException(
            status_code=404,
            detail=f"No paused pipeline for job {job_id!r}",
        )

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
