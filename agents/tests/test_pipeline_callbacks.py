"""Tests for post_node_callback — correct payload, headers, and silent failure."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, patch

from agents.pipeline.callbacks import post_node_callback


@pytest.mark.asyncio
async def test_posts_to_correct_url():
    mock_post = AsyncMock()
    mock_post.return_value.status_code = 200
    with patch("agents.pipeline.callbacks.httpx.AsyncClient") as MockClient:
        instance = MockClient.return_value.__aenter__.return_value
        instance.post = mock_post
        await post_node_callback(
            job_id="job-1",
            node="scanner",
            status="complete",
            summary="2 chunks",
            backend_url="http://backend:3001",
            callback_secret="secret123",
        )
    mock_post.assert_awaited_once()
    args, kwargs = mock_post.call_args
    assert args[0] == "http://backend:3001/api/jobs/job-1/callback"


@pytest.mark.asyncio
async def test_sends_correct_header():
    mock_post = AsyncMock()
    with patch("agents.pipeline.callbacks.httpx.AsyncClient") as MockClient:
        instance = MockClient.return_value.__aenter__.return_value
        instance.post = mock_post
        await post_node_callback(
            job_id="j",
            node="interpreter",
            status="complete",
            summary="ok",
            backend_url="http://backend:3001",
            callback_secret="mysecret",
        )
    _, kwargs = mock_post.call_args
    assert kwargs["headers"]["X-Callback-Secret"] == "mysecret"


@pytest.mark.asyncio
async def test_payload_contains_node_status_summary():
    mock_post = AsyncMock()
    with patch("agents.pipeline.callbacks.httpx.AsyncClient") as MockClient:
        instance = MockClient.return_value.__aenter__.return_value
        instance.post = mock_post
        await post_node_callback(
            job_id="j",
            node="risk",
            status="complete",
            summary="1 conflict found",
            backend_url="http://backend:3001",
            callback_secret="s",
        )
    _, kwargs = mock_post.call_args
    payload = kwargs["json"]
    assert payload["node"] == "risk"
    assert payload["status"] == "complete"
    assert payload["summary"] == "1 conflict found"


@pytest.mark.asyncio
async def test_extra_fields_merged_into_payload():
    mock_post = AsyncMock()
    with patch("agents.pipeline.callbacks.httpx.AsyncClient") as MockClient:
        instance = MockClient.return_value.__aenter__.return_value
        instance.post = mock_post
        await post_node_callback(
            job_id="j",
            node="scanner",
            status="complete",
            summary="ok",
            backend_url="http://backend:3001",
            callback_secret="s",
            extra={"document_metadata": {"jurisdiction": "MN"}},
        )
    _, kwargs = mock_post.call_args
    assert kwargs["json"]["document_metadata"] == {"jurisdiction": "MN"}


@pytest.mark.asyncio
async def test_http_error_does_not_raise():
    """Callback failures must never crash the pipeline."""
    with patch("agents.pipeline.callbacks.httpx.AsyncClient") as MockClient:
        instance = MockClient.return_value.__aenter__.return_value
        instance.post = AsyncMock(side_effect=Exception("connection refused"))
        # Should not raise
        await post_node_callback(
            job_id="j",
            node="scanner",
            status="error",
            summary="fail",
            backend_url="http://backend:3001",
            callback_secret="s",
        )
