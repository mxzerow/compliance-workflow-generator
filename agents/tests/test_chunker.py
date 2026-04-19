"""Tests for semantic boundary chunker."""
from __future__ import annotations

import pytest

from agents.ingestion.chunker import chunk_document, TARGET_TOKENS, MAX_TOKENS, OVERLAP_TOKENS
from agents.ingestion.models import Chunk, ParsedDocument, ParsedPage


def _make_doc(text: str, source: str = "test.txt") -> ParsedDocument:
    """Helper: single-page document from raw text."""
    return ParsedDocument(
        source_identifier=source,
        pages=[ParsedPage(page_number=1, text=text, section_heading=None)],
    )


def _long_text(n_paragraphs: int = 20, words_per_paragraph: int = 80) -> str:
    """Generate a long multi-paragraph text to force multiple chunks."""
    para = "The employer shall comply with all applicable payroll tax requirements. " * (words_per_paragraph // 10)
    return "\n\n".join(para for _ in range(n_paragraphs))


# ---------------------------------------------------------------------------
# Basic output shape
# ---------------------------------------------------------------------------

def test_chunk_returns_list_of_chunks() -> None:
    doc = _make_doc("§1. Rule\n\nEmployers must register before the effective date.")
    chunks = chunk_document(doc, job_id="job-001")
    assert isinstance(chunks, list)
    assert len(chunks) >= 1
    assert all(isinstance(c, Chunk) for c in chunks)


def test_chunk_ids_are_unique() -> None:
    doc = _make_doc(_long_text())
    chunks = chunk_document(doc, job_id="job-001")
    ids = [c.chunk_id for c in chunks]
    assert len(ids) == len(set(ids))


def test_chunk_ids_contain_job_id() -> None:
    doc = _make_doc("Short text.")
    chunks = chunk_document(doc, job_id="job-abc")
    assert all("job-abc" in c.chunk_id for c in chunks)


def test_chunk_indices_are_sequential() -> None:
    doc = _make_doc(_long_text())
    chunks = chunk_document(doc, job_id="job-001")
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_source_identifier_carried_on_chunks() -> None:
    doc = _make_doc("Some text.", source="my-law.pdf")
    chunks = chunk_document(doc, job_id="job-001")
    assert all(c.source_identifier == "my-law.pdf" for c in chunks)


def test_job_id_carried_on_chunks() -> None:
    doc = _make_doc("Some text.")
    chunks = chunk_document(doc, job_id="job-xyz")
    assert all(c.job_id == "job-xyz" for c in chunks)


# ---------------------------------------------------------------------------
# Token budgets
# ---------------------------------------------------------------------------

def test_chunk_token_count_within_max() -> None:
    doc = _make_doc(_long_text())
    chunks = chunk_document(doc, job_id="job-001")
    # No chunk should exceed MAX_TOKENS
    for chunk in chunks:
        assert chunk.token_count <= MAX_TOKENS, (
            f"Chunk {chunk.chunk_index} has {chunk.token_count} tokens > MAX_TOKENS={MAX_TOKENS}"
        )


def test_no_empty_chunks() -> None:
    doc = _make_doc(_long_text())
    chunks = chunk_document(doc, job_id="job-001")
    assert all(len(c.text.strip()) > 0 for c in chunks)


def test_long_document_produces_multiple_chunks() -> None:
    doc = _make_doc(_long_text(n_paragraphs=30))
    chunks = chunk_document(doc, job_id="job-001")
    assert len(chunks) > 1


def test_short_document_produces_single_chunk() -> None:
    doc = _make_doc("§1. Short rule.\n\nEmployers must comply.")
    chunks = chunk_document(doc, job_id="job-001")
    assert len(chunks) == 1


# ---------------------------------------------------------------------------
# Overlap and boundary preference
# ---------------------------------------------------------------------------

def test_overlap_tokens_are_non_zero_for_multi_chunk_docs() -> None:
    """Adjacent chunks should share some text (overlap)."""
    doc = _make_doc(_long_text(n_paragraphs=30))
    chunks = chunk_document(doc, job_id="job-001")
    assert len(chunks) >= 2
    # The start of chunk N+1 should appear somewhere in chunk N's text
    # (overlap means some tail of chunk[i] == some head of chunk[i+1])
    found_overlap = False
    for i in range(len(chunks) - 1):
        tail = chunks[i].text[-50:]   # last 50 chars of this chunk
        head = chunks[i + 1].text[:200]  # first 200 chars of next chunk
        if tail.strip() and any(word in head for word in tail.split() if len(word) > 4):
            found_overlap = True
            break
    assert found_overlap, "No overlap detected between adjacent chunks"


def test_chunks_cover_all_content() -> None:
    """Every significant word in the document should appear in at least one chunk."""
    text = "§1. Employment Provisions\n\nEmployers shall register before the deadline."
    doc = _make_doc(text)
    chunks = chunk_document(doc, job_id="job-001")
    combined = " ".join(c.text for c in chunks)
    for word in ["Employment", "Provisions", "Employers", "register", "deadline"]:
        assert word in combined, f"'{word}' not found in any chunk"


# ---------------------------------------------------------------------------
# Metadata propagation
# ---------------------------------------------------------------------------

def test_page_number_propagated_to_chunk() -> None:
    doc = ParsedDocument(
        source_identifier="law.pdf",
        pages=[
            ParsedPage(page_number=3, text="§1. Rule one. Employers must comply with this requirement.", section_heading="§1"),
        ],
    )
    chunks = chunk_document(doc, job_id="job-001")
    assert chunks[0].page_number == 3


def test_section_heading_propagated_to_chunk() -> None:
    doc = ParsedDocument(
        source_identifier="law.pdf",
        pages=[
            ParsedPage(page_number=1, text="§5. Reporting\n\nFilers must submit forms quarterly.", section_heading="§5. Reporting"),
        ],
    )
    chunks = chunk_document(doc, job_id="job-001")
    assert chunks[0].section_heading == "§5. Reporting"


def test_token_count_is_positive() -> None:
    doc = _make_doc("§1. Some rule.")
    chunks = chunk_document(doc, job_id="job-001")
    assert all(c.token_count > 0 for c in chunks)
