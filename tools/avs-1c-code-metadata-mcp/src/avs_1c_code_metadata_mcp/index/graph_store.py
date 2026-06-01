"""SQLite storage for metadata type reference graph (lite)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from avs_1c_code_metadata_mcp.index.db import open_index_db
from avs_1c_code_metadata_mcp.mdo.type_refs import TypeRefEdge, extract_type_refs
from avs_1c_code_metadata_mcp.mdo.types import MetadataObject

GRAPH_SCHEMA_VERSION = 1

_GRAPH_DDL = """
CREATE TABLE IF NOT EXISTS graph_schema_info (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS metadata_type_refs (
    id INTEGER PRIMARY KEY,
    source_object TEXT NOT NULL,
    target_object TEXT NOT NULL,
    field_path TEXT NOT NULL,
    field_kind TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_type_refs_source ON metadata_type_refs(source_object);
CREATE INDEX IF NOT EXISTS idx_type_refs_target ON metadata_type_refs(target_object);
"""


class GraphStore:
    def __init__(
        self,
        db_path: Path,
        *,
        conn: sqlite3.Connection | None = None,
        owns_conn: bool = False,
    ) -> None:
        self.db_path = db_path
        self._owns_conn = owns_conn
        if conn is not None:
            self._conn = conn
        else:
            self._conn = open_index_db(db_path)
            self._owns_conn = True
        self._init_schema()

    def close(self) -> None:
        if self._owns_conn:
            self._conn.close()

    def _init_schema(self) -> None:
        self._conn.executescript(_GRAPH_DDL)
        self._conn.execute(
            "INSERT OR IGNORE INTO graph_schema_info (key, value) VALUES ('version', ?)",
            (str(GRAPH_SCHEMA_VERSION),),
        )
        self._conn.commit()

    def clear_type_refs(self) -> None:
        self._conn.execute("DELETE FROM metadata_type_refs")
        self._conn.commit()

    def type_ref_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS c FROM metadata_type_refs").fetchone()
        return int(row["c"]) if row else 0

    def delete_type_refs_for_source(self, source_object: str) -> int:
        cur = self._conn.execute(
            "DELETE FROM metadata_type_refs WHERE source_object = ?",
            (source_object,),
        )
        return cur.rowcount

    def replace_refs_for_object(self, obj: MetadataObject) -> int:
        self.delete_type_refs_for_source(obj.full_name)
        edges = extract_type_refs(obj)
        for edge in edges:
            self._conn.execute(
                """
                INSERT INTO metadata_type_refs (
                    source_object, target_object, field_path, field_kind
                ) VALUES (?, ?, ?, ?)
                """,
                (edge.source_object, edge.target_object, edge.field_path, edge.field_kind),
            )
        self._conn.commit()
        return len(edges)

    def graph_dependencies(
        self,
        object_name: str,
        *,
        direction: str = "forward",
        limit: int = 50,
    ) -> dict:
        resolved = self._resolve_object_name(object_name)
        if not resolved:
            return {
                "object_name": object_name,
                "resolved": None,
                "direction": direction,
                "edges": [],
                "count": 0,
            }

        direction = (direction or "forward").strip().lower()
        limit = max(1, min(200, limit))

        if direction == "reverse":
            rows = self._conn.execute(
                """
                SELECT source_object, target_object, field_path, field_kind
                FROM metadata_type_refs
                WHERE target_object = ?
                ORDER BY source_object, field_path
                LIMIT ?
                """,
                (resolved, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT source_object, target_object, field_path, field_kind
                FROM metadata_type_refs
                WHERE source_object = ?
                ORDER BY field_path
                LIMIT ?
                """,
                (resolved, limit),
            ).fetchall()

        edges = [
            {
                "source_object": row["source_object"],
                "target_object": row["target_object"],
                "field_path": row["field_path"],
                "field_kind": row["field_kind"],
            }
            for row in rows
        ]

        return {
            "object_name": object_name,
            "resolved": resolved,
            "direction": direction,
            "edges": edges,
            "count": len(edges),
            "limitations": [
                "lite graph from .mdo field types only",
                "does not replace 1c-graph-metadata-mcp trace_impact",
            ],
        }

    def _resolve_object_name(self, object_name: str) -> str | None:
        name = object_name.strip()
        if not name:
            return None

        for column in ("source_object", "target_object"):
            row = self._conn.execute(
                f"SELECT DISTINCT {column} AS obj FROM metadata_type_refs WHERE {column} = ?",
                (name,),
            ).fetchone()
            if row:
                return row["obj"]

        if "." not in name:
            pattern = f"%.{name}"
            rows = self._conn.execute(
                """
                SELECT DISTINCT source_object AS obj FROM metadata_type_refs
                WHERE source_object LIKE ?
                UNION
                SELECT DISTINCT target_object AS obj FROM metadata_type_refs
                WHERE target_object LIKE ?
                LIMIT 5
                """,
                (pattern, pattern),
            ).fetchall()
            if len(rows) == 1:
                return rows[0]["obj"]

        return name if self._object_has_refs(name) else None

    def _object_has_refs(self, name: str) -> bool:
        row = self._conn.execute(
            """
            SELECT 1 FROM metadata_type_refs
            WHERE source_object = ? OR target_object = ?
            LIMIT 1
            """,
            (name, name),
        ).fetchone()
        return row is not None

    def commit(self) -> None:
        self._conn.commit()
