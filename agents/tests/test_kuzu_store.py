"""Tests for Kuzu graph store."""
from __future__ import annotations

from pathlib import Path

import pytest

from agents.ingestion.kuzu_store import KuzuStore
from agents.ingestion.models import Chunk, ParsedDocument


def _make_chunks(job_id: str = "job-001", n: int = 3) -> list[Chunk]:
    return [
        Chunk(
            chunk_id=f"{job_id}-{i:04d}",
            source_identifier="law.pdf",
            job_id=job_id,
            text=f"Requirement {i+1}: employers shall comply.",
            page_number=i + 1,
            section_heading=f"§{i+1}",
            chunk_index=i,
            token_count=15,
        )
        for i in range(n)
    ]


# ---------------------------------------------------------------------------
# Initialization
# ---------------------------------------------------------------------------

def test_kuzu_store_initialises(tmp_data_dir: Path) -> None:
    store = KuzuStore(data_dir=tmp_data_dir)
    assert store is not None


# ---------------------------------------------------------------------------
# Document nodes
# ---------------------------------------------------------------------------

def test_create_document_node_does_not_raise(tmp_data_dir: Path) -> None:
    store = KuzuStore(data_dir=tmp_data_dir)
    store.create_document_node(
        job_id="job-001",
        source_identifier="law.pdf",
        is_amendment=False,
        amends_regulation=None,
    )


def test_create_document_node_is_retrievable(tmp_data_dir: Path) -> None:
    store = KuzuStore(data_dir=tmp_data_dir)
    store.create_document_node(
        job_id="job-001",
        source_identifier="law.pdf",
        is_amendment=False,
        amends_regulation=None,
    )
    doc = store.get_document(job_id="job-001")
    assert doc is not None
    assert doc["source_identifier"] == "law.pdf"
    assert doc["job_id"] == "job-001"


def test_create_document_node_amendment_fields(tmp_data_dir: Path) -> None:
    store = KuzuStore(data_dir=tmp_data_dir)
    store.create_document_node(
        job_id="job-002",
        source_identifier="amendment.pdf",
        is_amendment=True,
        amends_regulation="original-law.pdf",
    )
    doc = store.get_document(job_id="job-002")
    assert doc["is_amendment"] is True
    assert doc["amends_regulation"] == "original-law.pdf"


# ---------------------------------------------------------------------------
# Chunk nodes and edges
# ---------------------------------------------------------------------------

def test_add_chunks_does_not_raise(tmp_data_dir: Path) -> None:
    store = KuzuStore(data_dir=tmp_data_dir)
    store.create_document_node(job_id="job-001", source_identifier="law.pdf")
    chunks = _make_chunks()
    store.add_chunks(chunks)


def test_add_chunks_stores_correct_count(tmp_data_dir: Path) -> None:
    store = KuzuStore(data_dir=tmp_data_dir)
    store.create_document_node(job_id="job-001", source_identifier="law.pdf")
    chunks = _make_chunks(n=4)
    store.add_chunks(chunks)
    assert store.chunk_count(job_id="job-001") == 4


def test_add_empty_chunks_is_noop(tmp_data_dir: Path) -> None:
    store = KuzuStore(data_dir=tmp_data_dir)
    store.create_document_node(job_id="job-001", source_identifier="law.pdf")
    store.add_chunks([])
    assert store.chunk_count(job_id="job-001") == 0


def test_chunk_has_correct_fields(tmp_data_dir: Path) -> None:
    store = KuzuStore(data_dir=tmp_data_dir)
    store.create_document_node(job_id="job-001", source_identifier="law.pdf")
    chunks = _make_chunks(n=1)
    store.add_chunks(chunks)
    fetched = store.get_chunk(chunk_id="job-001-0000")
    assert fetched is not None
    assert fetched["chunk_id"] == "job-001-0000"
    assert fetched["source_identifier"] == "law.pdf"
    assert fetched["page_number"] == 1


def test_get_chunk_ids_for_job(tmp_data_dir: Path) -> None:
    store = KuzuStore(data_dir=tmp_data_dir)
    store.create_document_node(job_id="job-001", source_identifier="law.pdf")
    store.add_chunks(_make_chunks(n=3))
    ids = store.get_chunk_ids(job_id="job-001")
    assert sorted(ids) == ["job-001-0000", "job-001-0001", "job-001-0002"]


def test_get_chunk_returns_none_for_missing(tmp_data_dir: Path) -> None:
    store = KuzuStore(data_dir=tmp_data_dir)
    result = store.get_chunk(chunk_id="nonexistent-0000")
    assert result is None
