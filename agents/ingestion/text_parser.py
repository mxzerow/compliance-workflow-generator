"""
Plain-text document parser.

Splits on form-feed characters (\\f) to produce logical pages, mirroring how
pdfplumber gives us one ParsedPage per physical PDF page.  Documents without
any form-feed characters are treated as a single page.

Section headings are detected using the same heuristics as the PDF parser.
"""
from __future__ import annotations

import re
from pathlib import Path

from agents.ingestion.models import ParsedDocument, ParsedPage
from agents.ingestion.pdf_parser import _detect_heading  # reuse heading logic


def parse_text(path: Path, *, source_identifier: str) -> ParsedDocument:
    """Parse a plain-text file and return a ParsedDocument.

    Args:
        path: Filesystem path to the .txt file.
        source_identifier: Filename or URL to carry on every citation.

    Returns:
        ParsedDocument with one ParsedPage per form-feed-delimited section.

    Raises:
        FileNotFoundError: If the file does not exist.
    """
    if not path.exists():
        raise FileNotFoundError(f"Text file not found: {path}")

    raw = path.read_text(encoding="utf-8")

    # Split on form-feed; filter out empty segments
    segments = [seg.strip() for seg in raw.split("\f")]
    segments = [seg for seg in segments if seg]

    if not segments:
        segments = [""]  # degenerate case: empty file → one empty page

    pages: list[ParsedPage] = []
    for i, segment in enumerate(segments, start=1):
        # Normalise whitespace within the segment
        text = re.sub(r"[ \t]{2,}", " ", segment)
        heading = _detect_heading(text)
        pages.append(ParsedPage(page_number=i, text=text, section_heading=heading))

    return ParsedDocument(source_identifier=source_identifier, pages=pages)
