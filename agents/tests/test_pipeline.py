"""Tests for the full document ingestion pipeline."""
from __future__ import annotations

import shutil
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from agents.ingestion.pipeline import ingest_document, IngestResult


# ---------------------------------------------------------------------------
# PDF ingestion
# ---------------------------------------------------------------------------

def test_ingest_pdf_returns_ingest_result(sample_pdf_path: Path, tmp_data_dir: Path) -> None:
    result = ingest_document(
        file_path=sample_pdf_path,
        job_id="job-001",
        source_identifier="sample_regulation.pdf",
        data_dir=tmp_data_dir,
    )
    assert isinstance(result, IngestResult)


def test_ingest_pdf_produces_chunk_ids(sample_pdf_path: Path, tmp_data_dir: Path) -> None:
    result = ingest_document(
        file_path=sample_pdf_path,
        job_id="job-001",
        source_identifier="sample_regulation.pdf",
        data_dir=tmp_data_dir,
    )
    assert len(result.chunk_ids) >= 1
    assert all(isinstance(cid, str) for cid in result.chunk_ids)


def test_ingest_pdf_chunk_ids_contain_job_id(sample_pdf_path: Path, tmp_data_dir: Path) -> None:
    result = ingest_document(
        file_path=sample_pdf_path,
        job_id="job-abc",
        source_identifier="sample_regulation.pdf",
        data_dir=tmp_data_dir,
    )
    assert all("job-abc" in cid for cid in result.chunk_ids)


def test_ingest_pdf_source_identifier_matches(sample_pdf_path: Path, tmp_data_dir: Path) -> None:
    result = ingest_document(
        file_path=sample_pdf_path,
        job_id="job-001",
        source_identifier="my-law.pdf",
        data_dir=tmp_data_dir,
    )
    assert result.source_identifier == "my-law.pdf"


def test_ingest_pdf_document_metadata_has_page_count(sample_pdf_path: Path, tmp_data_dir: Path) -> None:
    result = ingest_document(
        file_path=sample_pdf_path,
        job_id="job-001",
        source_identifier="sample_regulation.pdf",
        data_dir=tmp_data_dir,
    )
    assert result.page_count >= 1


def test_ingest_pdf_chunk_ids_unique(sample_pdf_path: Path, tmp_data_dir: Path) -> None:
    result = ingest_document(
        file_path=sample_pdf_path,
        job_id="job-001",
        source_identifier="sample_regulation.pdf",
        data_dir=tmp_data_dir,
    )
    assert len(result.chunk_ids) == len(set(result.chunk_ids))


# ---------------------------------------------------------------------------
# TXT ingestion
# ---------------------------------------------------------------------------

def test_ingest_txt_returns_ingest_result(sample_txt_path: Path, tmp_data_dir: Path) -> None:
    result = ingest_document(
        file_path=sample_txt_path,
        job_id="job-002",
        source_identifier="sample_regulation.txt",
        data_dir=tmp_data_dir,
    )
    assert isinstance(result, IngestResult)
    assert len(result.chunk_ids) >= 1


def test_ingest_txt_chunk_ids_contain_job_id(sample_txt_path: Path, tmp_data_dir: Path) -> None:
    result = ingest_document(
        file_path=sample_txt_path,
        job_id="job-txt",
        source_identifier="law.txt",
        data_dir=tmp_data_dir,
    )
    assert all("job-txt" in cid for cid in result.chunk_ids)


# ---------------------------------------------------------------------------
# Unsupported extension
# ---------------------------------------------------------------------------

def test_ingest_unsupported_extension_raises(tmp_data_dir: Path, tmp_path: Path) -> None:
    bad_file = tmp_path / "file.docx"
    bad_file.write_text("some content")
    with pytest.raises(ValueError, match="Unsupported file type"):
        ingest_document(
            file_path=bad_file,
            job_id="job-003",
            source_identifier="file.docx",
            data_dir=tmp_data_dir,
        )


# ---------------------------------------------------------------------------
# Missing file
# ---------------------------------------------------------------------------

def test_ingest_missing_file_raises(tmp_data_dir: Path) -> None:
    with pytest.raises(FileNotFoundError):
        ingest_document(
            file_path=Path("/nonexistent/file.pdf"),
            job_id="job-004",
            source_identifier="missing.pdf",
            data_dir=tmp_data_dir,
        )


# ---------------------------------------------------------------------------
# Graph and vector stores are populated
# ---------------------------------------------------------------------------

def test_ingest_pdf_creates_document_node_in_kuzu(sample_pdf_path: Path, tmp_data_dir: Path) -> None:
    from agents.ingestion.kuzu_store import KuzuStore

    ingest_document(
        file_path=sample_pdf_path,
        job_id="job-kuzu",
        source_identifier="sample.pdf",
        data_dir=tmp_data_dir,
    )
    store = KuzuStore(data_dir=tmp_data_dir)
    doc = store.get_document(job_id="job-kuzu")
    assert doc is not None
    assert doc["source_identifier"] == "sample.pdf"


def test_ingest_pdf_chunks_retrievable_from_chromadb(sample_pdf_path: Path, tmp_data_dir: Path) -> None:
    from agents.ingestion.chromadb_store import ChromaDBStore

    result = ingest_document(
        file_path=sample_pdf_path,
        job_id="job-chroma",
        source_identifier="sample.pdf",
        data_dir=tmp_data_dir,
    )
    store = ChromaDBStore(data_dir=tmp_data_dir)
    fetched = store.get_by_ids(result.chunk_ids[:1])
    assert len(fetched) == 1
    assert fetched[0]["chunk_id"] == result.chunk_ids[0]
