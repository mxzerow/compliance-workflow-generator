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
