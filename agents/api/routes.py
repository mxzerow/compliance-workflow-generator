"""
FastAPI routes for the compliance-workflow agents service.

Phase 2: /analyze now runs real document ingestion (Scanner stub — parse,
chunk, ChromaDB, Kuzu) and posts a callback with chunk_ids.

Phases 3-6 will replace the single scanner callback with the full
LangGraph pipeline (Interpreter → Clarification → Risk → Reviewer → Verifier).
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel

from agents.config import Settings, get_settings
from agents.ingestion.pipeline import ingest_document

logger = logging.getLogger(__name__)

router = APIRouter()


class JobManifest(BaseModel):
    job_id: str
    file_path: str
    source_identifier: str
    output_formats: list[str]


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "agents"}


@router.post("/analyze", status_code=202)
async def analyze(
    manifest: JobManifest,
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    """Accept a job manifest and kick off the ingestion pipeline in the background."""
    background_tasks.add_task(_run_scanner, manifest, settings)
    return {"job_id": manifest.job_id, "status": "queued"}


# ── Background task ───────────────────────────────────────────────────────────

async def _run_scanner(manifest: JobManifest, settings: Settings) -> None:
    """
    Phase 2 Scanner stub:
      1. Ingest the document (parse → chunk → ChromaDB + Kuzu)
      2. POST a 'scanner' callback to the backend with chunk_ids and a summary
    """
    callback_url = (
        f"http://backend:{settings.backend_port}"
        f"/api/jobs/{manifest.job_id}/callback"
    )
    data_dir = Path(settings.data_dir)

    try:
        # Run blocking I/O (embedding model, disk writes) in a thread pool
        result = await asyncio.to_thread(
            ingest_document,
            file_path=Path(manifest.file_path),
            job_id=manifest.job_id,
            source_identifier=manifest.source_identifier,
            data_dir=data_dir,
        )

        payload = {
            "node": "scanner",
            "status": "complete",
            "summary": (
                f"Ingested {result.page_count} page(s), "
                f"{len(result.chunk_ids)} chunk(s) stored."
            ),
            # chunk_ids are included so downstream agents (Interpreter etc.)
            # can retrieve document content from ChromaDB by ID.
            "chunk_ids": result.chunk_ids,
        }
        logger.info(
            "[scanner] job=%s pages=%d chunks=%d",
            manifest.job_id,
            result.page_count,
            len(result.chunk_ids),
        )

    except FileNotFoundError as exc:
        logger.error("[scanner] job=%s file not found: %s", manifest.job_id, exc)
        payload = {
            "node": "scanner",
            "status": "error",
            "summary": f"File not found: {manifest.file_path}",
        }

    except ValueError as exc:
        logger.error("[scanner] job=%s unsupported file: %s", manifest.job_id, exc)
        payload = {
            "node": "scanner",
            "status": "error",
            "summary": str(exc),
        }

    except Exception as exc:  # noqa: BLE001
        logger.exception("[scanner] job=%s unexpected error", manifest.job_id)
        payload = {
            "node": "scanner",
            "status": "error",
            "summary": f"Ingestion failed: {exc}",
        }

    # Post callback regardless of success/failure
    try:
        async with httpx.AsyncClient() as client:
            await client.post(
                callback_url,
                json=payload,
                headers={"X-Callback-Secret": settings.internal_callback_secret},
                timeout=10.0,
            )
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "[scanner] job=%s callback POST failed: %s", manifest.job_id, exc
        )
