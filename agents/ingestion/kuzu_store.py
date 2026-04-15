"""
Kuzu embedded graph database store.

Schema (Phase 2 scope — Document and Chunk nodes only):

  (Document { id, job_id, source_identifier, ingested_at, is_amendment, amends_regulation })
  (Chunk    { id, chunk_id, job_id, source_identifier, page_number, section_heading,
               chunk_index, token_count })
  (Document)-[:HAS_CHUNK]->(Chunk)

Additional node types (Section, Requirement, Mapping, SOPStep, Citation,
PolicyConflict) are added in Phase 5 when the agent pipeline is wired up.
"""
from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any

import kuzu  # type: ignore[import]

from agents.ingestion.models import Chunk


class KuzuStore:
    """Kuzu graph store for document and chunk metadata."""

    def __init__(self, data_dir: Path) -> None:
        graph_dir = data_dir / "graph"
        graph_dir.mkdir(parents=True, exist_ok=True)
        self._db = kuzu.Database(str(graph_dir))
        self._conn = kuzu.Connection(self._db)
        self._init_schema()

    # ── Schema ────────────────────────────────────────────────────────────────

    def _init_schema(self) -> None:
        """Create node/edge tables if they do not already exist."""
        self._conn.execute(
            """
            CREATE NODE TABLE IF NOT EXISTS Document (
                id              STRING,
                job_id          STRING,
                source_identifier STRING,
                ingested_at     STRING,
                is_amendment    BOOLEAN,
                amends_regulation STRING,
                PRIMARY KEY (id)
            )
            """
        )
        self._conn.execute(
            """
            CREATE NODE TABLE IF NOT EXISTS Chunk (
                id              STRING,
                chunk_id        STRING,
                job_id          STRING,
                source_identifier STRING,
                page_number     INT64,
                section_heading STRING,
                chunk_index     INT64,
                token_count     INT64,
                PRIMARY KEY (id)
            )
            """
        )
        self._conn.execute(
            """
            CREATE REL TABLE IF NOT EXISTS HAS_CHUNK (
                FROM Document TO Chunk
            )
            """
        )

    # ── Document nodes ────────────────────────────────────────────────────────

    def create_document_node(
        self,
        *,
        job_id: str,
        source_identifier: str,
        is_amendment: bool = False,
        amends_regulation: str | None = None,
    ) -> None:
        """Insert a Document node (idempotent — skips if job_id already exists)."""
        existing = self.get_document(job_id=job_id)
        if existing:
            return

        self._conn.execute(
            """
            CREATE (d:Document {
                id: $id,
                job_id: $job_id,
                source_identifier: $source_identifier,
                ingested_at: $ingested_at,
                is_amendment: $is_amendment,
                amends_regulation: $amends_regulation
            })
            """,
            {
                "id": job_id,
                "job_id": job_id,
                "source_identifier": source_identifier,
                "ingested_at": datetime.datetime.utcnow().isoformat(),
                "is_amendment": is_amendment,
                "amends_regulation": amends_regulation or "",
            },
        )

    def get_document(self, *, job_id: str) -> dict[str, Any] | None:
        """Return the Document node for *job_id*, or None if not found."""
        result = self._conn.execute(
            "MATCH (d:Document {job_id: $job_id}) RETURN d",
            {"job_id": job_id},
        )
        rows = result.get_as_df()
        if rows.empty:
            return None
        row = rows.iloc[0]["d"]
        return dict(row)

    # ── Chunk nodes ───────────────────────────────────────────────────────────

    def add_chunks(self, chunks: list[Chunk]) -> None:
        """Insert Chunk nodes and HAS_CHUNK edges from the parent Document."""
        if not chunks:
            return

        for chunk in chunks:
            # Insert Chunk node
            self._conn.execute(
                """
                CREATE (c:Chunk {
                    id: $id,
                    chunk_id: $chunk_id,
                    job_id: $job_id,
                    source_identifier: $source_identifier,
                    page_number: $page_number,
                    section_heading: $section_heading,
                    chunk_index: $chunk_index,
                    token_count: $token_count
                })
                """,
                {
                    "id": chunk.chunk_id,
                    "chunk_id": chunk.chunk_id,
                    "job_id": chunk.job_id,
                    "source_identifier": chunk.source_identifier,
                    "page_number": chunk.page_number if chunk.page_number is not None else -1,
                    "section_heading": chunk.section_heading or "",
                    "chunk_index": chunk.chunk_index,
                    "token_count": chunk.token_count,
                },
            )
            # Create HAS_CHUNK edge from Document to Chunk
            self._conn.execute(
                """
                MATCH (d:Document {job_id: $job_id}), (c:Chunk {chunk_id: $chunk_id})
                CREATE (d)-[:HAS_CHUNK]->(c)
                """,
                {"job_id": chunk.job_id, "chunk_id": chunk.chunk_id},
            )

    def get_chunk(self, *, chunk_id: str) -> dict[str, Any] | None:
        """Return a single Chunk node by chunk_id, or None if not found."""
        result = self._conn.execute(
            "MATCH (c:Chunk {chunk_id: $chunk_id}) RETURN c",
            {"chunk_id": chunk_id},
        )
        rows = result.get_as_df()
        if rows.empty:
            return None
        row = rows.iloc[0]["c"]
        d = dict(row)
        # Normalise sentinel values
        if d.get("page_number") == -1:
            d["page_number"] = None
        if d.get("section_heading") == "":
            d["section_heading"] = None
        return d

    def chunk_count(self, *, job_id: str) -> int:
        """Return the number of chunks associated with *job_id*."""
        result = self._conn.execute(
            "MATCH (d:Document {job_id: $job_id})-[:HAS_CHUNK]->(c:Chunk) RETURN count(c) AS n",
            {"job_id": job_id},
        )
        rows = result.get_as_df()
        if rows.empty:
            return 0
        return int(rows.iloc[0]["n"])

    def get_chunk_ids(self, *, job_id: str) -> list[str]:
        """Return all chunk_ids associated with *job_id*."""
        result = self._conn.execute(
            "MATCH (d:Document {job_id: $job_id})-[:HAS_CHUNK]->(c:Chunk) RETURN c.chunk_id AS chunk_id",
            {"job_id": job_id},
        )
        rows = result.get_as_df()
        if rows.empty:
            return []
        return rows["chunk_id"].tolist()
