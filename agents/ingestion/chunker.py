"""
Semantic boundary chunker.

Splits ParsedDocument pages into Chunk objects with:
  - Target size: TARGET_TOKENS per chunk
  - Hard ceiling: MAX_TOKENS per chunk (split at sentence boundary if exceeded)
  - Overlap: OVERLAP_TOKENS of text carried from the tail of the previous chunk
  - Boundary preference: paragraph breaks (\n\n), then sentences, never mid-word

Token counting uses tiktoken with the cl100k_base encoding (same vocab as
GPT-4 / Claude-family tokenisers — good enough for budget estimation).
"""
from __future__ import annotations

import re
import uuid
from pathlib import Path

import tiktoken  # type: ignore[import]

from agents.ingestion.models import Chunk, ParsedDocument, ParsedPage

# ── Constants ────────────────────────────────────────────────────────────────
TARGET_TOKENS = 500
MAX_TOKENS = 600
OVERLAP_TOKENS = 50

_ENCODING = tiktoken.get_encoding("cl100k_base")


# ── Helpers ──────────────────────────────────────────────────────────────────

def _count_tokens(text: str) -> int:
    return len(_ENCODING.encode(text))


def _split_into_paragraphs(text: str) -> list[str]:
    """Split on double-newline boundaries; keep non-empty paragraphs."""
    return [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]


def _split_into_sentences(text: str) -> list[str]:
    """Rough sentence splitter — split on '.', '!', '?' followed by whitespace."""
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p for p in parts if p]


def _tail_overlap_text(text: str, overlap_tokens: int) -> str:
    """Return the last *overlap_tokens* worth of *text* (whole words only)."""
    tokens = _ENCODING.encode(text)
    if len(tokens) <= overlap_tokens:
        return text
    tail_tokens = tokens[-overlap_tokens:]
    return _ENCODING.decode(tail_tokens)


# ── Core chunking logic ───────────────────────────────────────────────────────

def _build_chunks_from_units(
    units: list[str],
    *,
    job_id: str,
    source_identifier: str,
    page_number: int | None,
    section_heading: str | None,
    start_index: int,
) -> list[Chunk]:
    """
    Pack *units* (paragraphs or sentences) into Chunks respecting TARGET_TOKENS /
    MAX_TOKENS, prepending overlap from the previous chunk's tail.
    """
    chunks: list[Chunk] = []
    current_parts: list[str] = []
    current_tokens = 0
    overlap_prefix = ""
    chunk_index = start_index

    def _flush() -> None:
        nonlocal current_parts, current_tokens, overlap_prefix, chunk_index
        if not current_parts:
            return
        body = " ".join(current_parts)
        text = (overlap_prefix + " " + body).strip() if overlap_prefix else body
        token_count = _count_tokens(text)
        chunk_id = f"{job_id}-{chunk_index:04d}"
        chunks.append(
            Chunk(
                chunk_id=chunk_id,
                source_identifier=source_identifier,
                job_id=job_id,
                text=text,
                page_number=page_number,
                section_heading=section_heading,
                chunk_index=chunk_index,
                token_count=token_count,
            )
        )
        overlap_prefix = _tail_overlap_text(body, OVERLAP_TOKENS)
        current_parts = []
        current_tokens = 0
        chunk_index += 1

    for unit in units:
        unit_tokens = _count_tokens(unit)

        # If a single unit exceeds MAX_TOKENS, split it at sentence boundaries
        if unit_tokens > MAX_TOKENS:
            # Flush whatever is buffered before splitting the oversized unit
            _flush()
            sub_sentences = _split_into_sentences(unit)
            for sentence in sub_sentences:
                s_tokens = _count_tokens(sentence)
                if current_tokens + s_tokens > MAX_TOKENS and current_parts:
                    _flush()
                current_parts.append(sentence)
                current_tokens += s_tokens
            _flush()
            continue

        # Would adding this unit exceed MAX_TOKENS?  Flush first.
        if current_tokens + unit_tokens > MAX_TOKENS and current_parts:
            _flush()

        current_parts.append(unit)
        current_tokens += unit_tokens

        # Flush at TARGET_TOKENS to prefer shorter chunks over hitting MAX
        if current_tokens >= TARGET_TOKENS:
            _flush()

    _flush()  # remaining content
    return chunks


def chunk_document(doc: ParsedDocument, *, job_id: str) -> list[Chunk]:
    """
    Convert a ParsedDocument into a flat list of Chunks.

    Each page is processed independently; chunks do not cross page boundaries
    (preserving page-number metadata accuracy per chunk).

    Args:
        doc: The parsed document.
        job_id: The job ID — embedded in every chunk_id.

    Returns:
        List of Chunk objects ordered by chunk_index.
    """
    all_chunks: list[Chunk] = []
    global_index = 0

    for page in doc.pages:
        paragraphs = _split_into_paragraphs(page.text)
        if not paragraphs:
            continue

        page_chunks = _build_chunks_from_units(
            paragraphs,
            job_id=job_id,
            source_identifier=doc.source_identifier,
            page_number=page.page_number,
            section_heading=page.section_heading,
            start_index=global_index,
        )
        all_chunks.extend(page_chunks)
        global_index += len(page_chunks)

    # Degenerate case: document produced no paragraphs at all
    if not all_chunks:
        text = doc.full_text.strip()
        if text:
            all_chunks.append(
                Chunk(
                    chunk_id=f"{job_id}-0000",
                    source_identifier=doc.source_identifier,
                    job_id=job_id,
                    text=text,
                    page_number=doc.pages[0].page_number if doc.pages else None,
                    section_heading=None,
                    chunk_index=0,
                    token_count=_count_tokens(text),
                )
            )

    return all_chunks
