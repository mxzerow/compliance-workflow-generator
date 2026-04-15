"""
ChromaDB vector store for document chunks.

Uses the all-MiniLM-L6-v2 sentence-transformer model (pre-downloaded in the
Docker image) as the embedding function — no external API calls required.

All chunks for all jobs share a single persistent ChromaDB collection named
"document_chunks".  Chunk IDs are globally unique (job_id is embedded in each
chunk_id), so there is no inter-job collision.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import chromadb  # type: ignore[import]
from chromadb.utils.embedding_functions import (  # type: ignore[import]
    SentenceTransformerEmbeddingFunction,
)

from agents.ingestion.models import Chunk

_COLLECTION_NAME = "document_chunks"
_MODEL_NAME = "all-MiniLM-L6-v2"


class ChromaDBStore:
    """Persistent ChromaDB collection backed by the local sentence-transformer model."""

    def __init__(self, data_dir: Path) -> None:
        persist_dir = data_dir / "chromadb"
        persist_dir.mkdir(parents=True, exist_ok=True)

        self._client = chromadb.PersistentClient(path=str(persist_dir))
        self._ef = SentenceTransformerEmbeddingFunction(model_name=_MODEL_NAME)
        self._collection = self._client.get_or_create_collection(
            name=_COLLECTION_NAME,
            embedding_function=self._ef,
            metadata={"hnsw:space": "cosine"},
        )

    # ── Write ─────────────────────────────────────────────────────────────────

    def add_chunks(self, chunks: list[Chunk]) -> None:
        """Upsert chunks into the collection (idempotent on chunk_id)."""
        if not chunks:
            return

        ids = [c.chunk_id for c in chunks]
        documents = [c.text for c in chunks]
        metadatas: list[dict[str, Any]] = [
            {
                "chunk_id": c.chunk_id,
                "source_identifier": c.source_identifier,
                "job_id": c.job_id,
                "page_number": c.page_number if c.page_number is not None else -1,
                "section_heading": c.section_heading or "",
                "chunk_index": c.chunk_index,
                "token_count": c.token_count,
            }
            for c in chunks
        ]

        # ChromaDB upsert: add new, update existing
        self._collection.upsert(ids=ids, documents=documents, metadatas=metadatas)

    # ── Read ──────────────────────────────────────────────────────────────────

    def count(self) -> int:
        """Return the number of chunks stored in the collection."""
        return self._collection.count()

    def query(self, query_text: str, *, n_results: int = 5) -> list[dict[str, Any]]:
        """Semantic similarity search.

        Returns a list of result dicts, each containing:
          chunk_id, text, source_identifier, page_number, section_heading,
          job_id, chunk_index, token_count, distance
        """
        if self.count() == 0:
            return []

        effective_n = min(n_results, self.count())
        results = self._collection.query(
            query_texts=[query_text],
            n_results=effective_n,
            include=["documents", "metadatas", "distances"],
        )

        output: list[dict[str, Any]] = []
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            output.append(
                {
                    "chunk_id": meta["chunk_id"],
                    "text": doc,
                    "source_identifier": meta["source_identifier"],
                    "job_id": meta["job_id"],
                    "page_number": meta["page_number"] if meta["page_number"] != -1 else None,
                    "section_heading": meta["section_heading"] or None,
                    "chunk_index": meta["chunk_index"],
                    "token_count": meta["token_count"],
                    "distance": dist,
                }
            )
        return output

    def get_by_ids(self, chunk_ids: list[str]) -> list[dict[str, Any]]:
        """Fetch specific chunks by their IDs.

        Returns same shape as query() results, without a distance field.
        """
        if not chunk_ids:
            return []

        results = self._collection.get(
            ids=chunk_ids,
            include=["documents", "metadatas"],
        )

        output: list[dict[str, Any]] = []
        for doc, meta in zip(results["documents"], results["metadatas"]):
            output.append(
                {
                    "chunk_id": meta["chunk_id"],
                    "text": doc,
                    "source_identifier": meta["source_identifier"],
                    "job_id": meta["job_id"],
                    "page_number": meta["page_number"] if meta["page_number"] != -1 else None,
                    "section_heading": meta["section_heading"] or None,
                    "chunk_index": meta["chunk_index"],
                    "token_count": meta["token_count"],
                }
            )
        return output
