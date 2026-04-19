"""Tests for PDF parser."""
from __future__ import annotations

from pathlib import Path

import pytest

from agents.ingestion.pdf_parser import parse_pdf
from agents.ingestion.models import ParsedDocument


def test_parse_pdf_returns_parsed_document(sample_pdf_path: Path) -> None:
    doc = parse_pdf(sample_pdf_path, source_identifier="sample_regulation.pdf")
    assert isinstance(doc, ParsedDocument)
    assert doc.source_identifier == "sample_regulation.pdf"


def test_parse_pdf_extracts_two_pages(sample_pdf_path: Path) -> None:
    doc = parse_pdf(sample_pdf_path, source_identifier="sample_regulation.pdf")
    assert doc.page_count == 2


def test_parse_pdf_page_numbers_are_one_based(sample_pdf_path: Path) -> None:
    doc = parse_pdf(sample_pdf_path, source_identifier="sample_regulation.pdf")
    assert doc.pages[0].page_number == 1
    assert doc.pages[1].page_number == 2


def test_parse_pdf_extracts_text_from_each_page(sample_pdf_path: Path) -> None:
    doc = parse_pdf(sample_pdf_path, source_identifier="sample_regulation.pdf")
    assert "Employment Provisions" in doc.pages[0].text
    assert "Notice Requirements" in doc.pages[1].text


def test_parse_pdf_detects_section_heading_on_page_1(sample_pdf_path: Path) -> None:
    doc = parse_pdf(sample_pdf_path, source_identifier="sample_regulation.pdf")
    # The heading "§1. Employment Provisions" should be detected on page 1
    assert doc.pages[0].section_heading is not None
    assert "Employment" in doc.pages[0].section_heading


def test_parse_pdf_full_text_joins_pages(sample_pdf_path: Path) -> None:
    doc = parse_pdf(sample_pdf_path, source_identifier="sample_regulation.pdf")
    full = doc.full_text
    assert "Employment Provisions" in full
    assert "Notice Requirements" in full


def test_parse_pdf_raises_on_missing_file() -> None:
    with pytest.raises(FileNotFoundError):
        parse_pdf(Path("/nonexistent/file.pdf"), source_identifier="missing.pdf")
