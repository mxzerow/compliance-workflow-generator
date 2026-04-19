"""
Document ingestion pipeline.

Entry point: ingest_document()

Flow:
  1. Route to the correct parser based on file extension (.pdf → pdf_parser, .txt → text_parser)
  2. Chunk the parsed document using the semantic boundary chunker
  3. Store chunks in ChromaDB (vector index)
  4. Create Document node and Chunk nodes in Kuzu (graph DB)
  5. Return IngestResult with chunk_ids for inclusion in the shared pipeline state

All heavy I/O (embedding model inference, Kuzu writes) is synchronous — callers
that need async behaviour should wrap with asyncio.to_thread().
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from agents.ingestion.chunker import chunk_document
from agents.ingestion.chromadb_store import ChromaDBStore
from agents.ingestion.kuzu_store import KuzuStore
from agents.ingestion.models import Chunk
from agents.ingestion.pdf_parser import parse_pdf
from agents.ingestion.text_parser import parse_text

_SUPPORTED_EXTENSIONS = {".pdf", ".txt"}


@dataclass
class IngestResult:
    """Summary of a completed ingestion pass."""

    job_id: str
    source_identifier: str
    chunk_ids: list[str] = field(default_factory=list)
    page_count: int = 0


def ingest_document(
    *,
    file_path: Path,
    job_id: str,
    source_identifier: str,
    data_dir: Path,
    is_amendment: bool = False,
    amends_regulation: str | None = None,
) -> IngestResult:
    """Parse, chunk, and store a regulation document.

    Args:
        file_path: Path to the uploaded file (PDF or TXT).
        job_id: Unique job identifier — embedded in all chunk IDs.
        source_identifier: Filename or URL to carry on every citation.
        data_dir: Root data directory (shared Docker volume). ChromaDB and
                  Kuzu will create sub-directories here.
        is_amendment: True if this document is an amendment to another regulation.
        amends_regulation: source_identifier of the base regulation (if amendment).

    Returns:
        IngestResult with chunk_ids and page_count.

    Raises:
        FileNotFoundError: If file_path does not exist.
        ValueError: If the file extension is not supported.
    """
    ext = file_path.suffix.lower()
    if ext not in _SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type: '{ext}'. Supported: {sorted(_SUPPORTED_EXTENSIONS)}"
        )

    # ── 1. Parse ─────────────────────────────────────────────────────────────
    if ext == ".pdf":
        doc = parse_pdf(file_path, source_identifier=source_identifier)
    else:  # .txt
        doc = parse_text(file_path, source_identifier=source_identifier)

    # ── 2. Chunk ──────────────────────────────────────────────────────────────
    chunks: list[Chunk] = chunk_document(doc, job_id=job_id)

    # ── 3. ChromaDB ───────────────────────────────────────────────────────────
    chroma = ChromaDBStore(data_dir=data_dir)
    chroma.add_chunks(chunks)

    # ── 4. Kuzu ───────────────────────────────────────────────────────────────
    kuzu_store = KuzuStore(data_dir=data_dir)
    kuzu_store.create_document_node(
        job_id=job_id,
        source_identifier=source_identifier,
        is_amendment=is_amendment,
        amends_regulation=amends_regulation,
    )
    kuzu_store.add_chunks(chunks)

    # ── 5. Result ─────────────────────────────────────────────────────────────
    return IngestResult(
        job_id=job_id,
        source_identifier=source_identifier,
        chunk_ids=[c.chunk_id for c in chunks],
        page_count=doc.page_count,
    )
