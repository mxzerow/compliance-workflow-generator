"""Tests for ChromaDB vector store."""
from __future__ import annotations

from pathlib import Path

import pytest

from agents.ingestion.chromadb_store import ChromaDBStore
from agents.ingestion.models import Chunk


def _make_chunks(job_id: str = "job-001", n: int = 3) -> list[Chunk]:
    return [
        Chunk(
            chunk_id=f"{job_id}-{i:04d}",
            source_identifier="law.pdf",
            job_id=job_id,
            text=f"§{i+1}. Employers shall comply with requirement number {i+1} of the regulation.",
            page_number=i + 1,
            section_heading=f"§{i+1}",
            chunk_index=i,
            token_count=20,
        )
        for i in range(n)
    ]


# ---------------------------------------------------------------------------
# Initialization
# ---------------------------------------------------------------------------

def test_chromadb_store_initialises(tmp_data_dir: Path) -> None:
    store = ChromaDBStore(data_dir=tmp_data_dir)
    assert store is not None


# ---------------------------------------------------------------------------
# Add chunks
# ---------------------------------------------------------------------------

def test_add_chunks_does_not_raise(tmp_data_dir: Path) -> None:
    store = ChromaDBStore(data_dir=tmp_data_dir)
    chunks = _make_chunks()
    store.add_chunks(chunks)  # must not raise


def test_add_chunks_stores_correct_count(tmp_data_dir: Path) -> None:
    store = ChromaDBStore(data_dir=tmp_data_dir)
    chunks = _make_chunks(n=3)
    store.add_chunks(chunks)
    assert store.count() == 3


def test_add_empty_chunks_is_noop(tmp_data_dir: Path) -> None:
    store = ChromaDBStore(data_dir=tmp_data_dir)
    store.add_chunks([])
    assert store.count() == 0


def test_add_chunks_idempotent_on_same_ids(tmp_data_dir: Path) -> None:
    """Adding the same chunk IDs twice should not duplicate."""
    store = ChromaDBStore(data_dir=tmp_data_dir)
    chunks = _make_chunks(n=2)
    store.add_chunks(chunks)
    store.add_chunks(chunks)  # second add — same IDs
    assert store.count() == 2


# ---------------------------------------------------------------------------
# Query
# ---------------------------------------------------------------------------

def test_query_returns_results(tmp_data_dir: Path) -> None:
    store = ChromaDBStore(data_dir=tmp_data_dir)
    chunks = _make_chunks(n=3)
    store.add_chunks(chunks)
    results = store.query("employer payroll requirement", n_results=2)
    assert len(results) <= 2
    assert all("chunk_id" in r for r in results)


def test_query_result_contains_text(tmp_data_dir: Path) -> None:
    store = ChromaDBStore(data_dir=tmp_data_dir)
    store.add_chunks(_make_chunks(n=2))
    results = store.query("employer", n_results=1)
    assert results
    assert "text" in results[0]
    assert len(results[0]["text"]) > 0


def test_query_result_contains_metadata(tmp_data_dir: Path) -> None:
    store = ChromaDBStore(data_dir=tmp_data_dir)
    store.add_chunks(_make_chunks(n=2))
    results = store.query("employer", n_results=1)
    assert results
    meta = results[0]
    assert "source_identifier" in meta
    assert "page_number" in meta


def test_query_empty_store_returns_empty(tmp_data_dir: Path) -> None:
    store = ChromaDBStore(data_dir=tmp_data_dir)
    results = store.query("anything", n_results=3)
    assert results == []


# ---------------------------------------------------------------------------
# get_by_ids
# ---------------------------------------------------------------------------

def test_get_by_ids_returns_chunks(tmp_data_dir: Path) -> None:
    store = ChromaDBStore(data_dir=tmp_data_dir)
    chunks = _make_chunks(n=3)
    store.add_chunks(chunks)
    fetched = store.get_by_ids(["job-001-0000", "job-001-0002"])
    assert len(fetched) == 2


def test_get_by_ids_returns_correct_text(tmp_data_dir: Path) -> None:
    store = ChromaDBStore(data_dir=tmp_data_dir)
    chunks = _make_chunks(n=2)
    store.add_chunks(chunks)
    fetched = store.get_by_ids(["job-001-0001"])
    assert fetched[0]["chunk_id"] == "job-001-0001"
