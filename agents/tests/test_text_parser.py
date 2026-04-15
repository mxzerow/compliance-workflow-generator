"""Tests for plain-text parser."""
from __future__ import annotations

from pathlib import Path

import pytest

from agents.ingestion.text_parser import parse_text
from agents.ingestion.models import ParsedDocument


def test_parse_text_returns_parsed_document(sample_txt_path: Path) -> None:
    doc = parse_text(sample_txt_path, source_identifier="sample_regulation.txt")
    assert isinstance(doc, ParsedDocument)
    assert doc.source_identifier == "sample_regulation.txt"


def test_parse_text_splits_on_form_feed(sample_txt_path: Path) -> None:
    """Form-feed character (\f) separates logical pages."""
    doc = parse_text(sample_txt_path, source_identifier="sample_regulation.txt")
    assert doc.page_count == 2


def test_parse_text_page_numbers_are_one_based(sample_txt_path: Path) -> None:
    doc = parse_text(sample_txt_path, source_identifier="sample_regulation.txt")
    assert doc.pages[0].page_number == 1
    assert doc.pages[1].page_number == 2


def test_parse_text_extracts_content_from_each_page(sample_txt_path: Path) -> None:
    doc = parse_text(sample_txt_path, source_identifier="sample_regulation.txt")
    assert "Employment Provisions" in doc.pages[0].text
    assert "Notice Requirements" in doc.pages[1].text


def test_parse_text_detects_section_headings(sample_txt_path: Path) -> None:
    doc = parse_text(sample_txt_path, source_identifier="sample_regulation.txt")
    assert doc.pages[0].section_heading is not None
    assert "Employment" in doc.pages[0].section_heading


def test_parse_text_single_page_when_no_form_feed(tmp_path: Path) -> None:
    """A file without form-feed should produce a single page."""
    f = tmp_path / "reg.txt"
    f.write_text("§1. Some Rule\n\nText here with no page break.\n", encoding="utf-8")
    doc = parse_text(f, source_identifier="reg.txt")
    assert doc.page_count == 1


def test_parse_text_full_text_contains_all_content(sample_txt_path: Path) -> None:
    doc = parse_text(sample_txt_path, source_identifier="sample_regulation.txt")
    full = doc.full_text
    assert "Employment Provisions" in full
    assert "Notice Requirements" in full


def test_parse_text_raises_on_missing_file() -> None:
    with pytest.raises(FileNotFoundError):
        parse_text(Path("/nonexistent/file.txt"), source_identifier="missing.txt")
