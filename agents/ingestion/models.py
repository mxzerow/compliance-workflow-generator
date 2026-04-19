"""
Data models for document ingestion pipeline.

ParsedPage and ParsedDocument carry raw text extracted from source documents.
Chunk is the unit of storage — what goes into ChromaDB and Kuzu.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ParsedPage:
    """One page of text extracted from a document."""

    page_number: int  # 1-based
    text: str
    section_heading: str | None = None  # best-effort heading detected on this page


@dataclass
class ParsedDocument:
    """Full document after parsing. Source can be PDF, TXT, or scraped URL text."""

    source_identifier: str  # filename or URL
    pages: list[ParsedPage] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(p.text for p in self.pages)

    @property
    def page_count(self) -> int:
        return len(self.pages)


@dataclass
class Chunk:
    """A retrievable segment of a document stored in ChromaDB and referenced in Kuzu."""

    chunk_id: str          # e.g. "jobId-docSlug-0042"
    source_identifier: str  # filename or URL
    job_id: str
    text: str
    page_number: int | None  # None for plain-text sources that have no page structure
    section_heading: str | None
    chunk_index: int        # 0-based position in the document's chunk sequence
    token_count: int        # approximate token count for this chunk
