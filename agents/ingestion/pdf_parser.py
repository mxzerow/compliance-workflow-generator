"""
PDF parser using pdfplumber.

Extracts per-page text and detects section headings by looking for
lines that start with common legal section markers (§, numbered headings).
"""
from __future__ import annotations

import re
from pathlib import Path

import pdfplumber  # type: ignore[import]

from agents.ingestion.models import ParsedDocument, ParsedPage

# Patterns that suggest a line is a section heading
_HEADING_PATTERNS = [
    re.compile(r"^§\s*\d"),           # §1, § 1
    re.compile(r"^\d+\.\s+[A-Z]"),    # 1. Foo
    re.compile(r"^(SECTION|ARTICLE|PART|CHAPTER)\s+\d", re.IGNORECASE),
    re.compile(r"^[A-Z][A-Z\s]{4,}$"),  # ALL-CAPS headings (≥5 chars)
]


def _detect_heading(text: str) -> str | None:
    """Return the first heading-like line found in *text*, or None."""
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if any(p.match(stripped) for p in _HEADING_PATTERNS):
            return stripped
    return None


def parse_pdf(path: Path, *, source_identifier: str) -> ParsedDocument:
    """Parse a PDF file and return a ParsedDocument.

    Args:
        path: Filesystem path to the PDF.
        source_identifier: Filename or URL to carry on every citation.

    Returns:
        ParsedDocument with one ParsedPage per PDF page.

    Raises:
        FileNotFoundError: If the file does not exist.
    """
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {path}")

    pages: list[ParsedPage] = []

    with pdfplumber.open(str(path)) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            raw_text: str = page.extract_text() or ""
            # Normalise whitespace: collapse runs of spaces/tabs, keep newlines
            text = re.sub(r"[ \t]{2,}", " ", raw_text).strip()
            heading = _detect_heading(text)
            pages.append(ParsedPage(page_number=i, text=text, section_heading=heading))

    return ParsedDocument(source_identifier=source_identifier, pages=pages)
