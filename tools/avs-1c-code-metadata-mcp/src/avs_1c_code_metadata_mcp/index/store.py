"""SQLite storage with FTS5 for metadata objects."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from avs_1c_code_metadata_mcp.index.db import open_index_db
from avs_1c_code_metadata_mcp.mdo.paths import object_type_matches_filter
from avs_1c_code_metadata_mcp.mdo.types import MetadataObject

SCHEMA_VERSION = 1

_DDL = """
CREATE TABLE IF NOT EXISTS schema_info (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS metadata_objects (
    id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL UNIQUE,
    object_type TEXT NOT NULL,
    object_type_plural TEXT NOT NULL,
    name TEXT NOT NULL,
    synonym TEXT,
    comment TEXT,
    explanation TEXT,
    mdo_path TEXT NOT NULL,
    details_json TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS metadata_fts USING fts5(
    full_name,
    name,
    synonym,
    comment,
    explanation,
    object_type,
    object_type_plural,
    content='metadata_objects',
    content_rowid='id',
    tokenize='unicode61'
);

CREATE TRIGGER IF NOT EXISTS metadata_objects_ai AFTER INSERT ON metadata_objects BEGIN
    INSERT INTO metadata_fts(rowid, full_name, name, synonym, comment, explanation,
        object_type, object_type_plural)
    VALUES (new.id, new.full_name, new.name, new.synonym, new.comment, new.explanation,
        new.object_type, new.object_type_plural);
END;

CREATE TRIGGER IF NOT EXISTS metadata_objects_ad AFTER DELETE ON metadata_objects BEGIN
    INSERT INTO metadata_fts(metadata_fts, rowid, full_name, name, synonym, comment,
        explanation, object_type, object_type_plural)
    VALUES ('delete', old.id, old.full_name, old.name, old.synonym, old.comment,
        old.explanation, old.object_type, old.object_type_plural);
END;

CREATE TRIGGER IF NOT EXISTS metadata_objects_au AFTER UPDATE ON metadata_objects BEGIN
    INSERT INTO metadata_fts(metadata_fts, rowid, full_name, name, synonym, comment,
        explanation, object_type, object_type_plural)
    VALUES ('delete', old.id, old.full_name, old.name, old.synonym, old.comment,
        old.explanation, old.object_type, old.object_type_plural);
    INSERT INTO metadata_fts(rowid, full_name, name, synonym, comment, explanation,
        object_type, object_type_plural)
    VALUES (new.id, new.full_name, new.name, new.synonym, new.comment, new.explanation,
        new.object_type, new.object_type_plural);
END;
"""


class MetadataStore:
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
        self._conn.executescript(_DDL)
        self._conn.execute(
            "INSERT OR IGNORE INTO schema_info (key, value) VALUES ('version', ?)",
            (str(SCHEMA_VERSION),),
        )
        self._conn.commit()

    def clear(self) -> None:
        self._conn.execute("DELETE FROM metadata_objects")
        self._conn.commit()

    def delete_by_mdo_path(self, mdo_path: str) -> int:
        cur = self._conn.execute(
            "DELETE FROM metadata_objects WHERE mdo_path = ?",
            (mdo_path,),
        )
        return cur.rowcount

    def get_full_name_by_mdo_path(self, mdo_path: str) -> str | None:
        row = self._conn.execute(
            "SELECT full_name FROM metadata_objects WHERE mdo_path = ?",
            (mdo_path,),
        ).fetchone()
        return row["full_name"] if row else None

    def object_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS c FROM metadata_objects").fetchone()
        return int(row["c"]) if row else 0

    def upsert_object(self, obj: MetadataObject) -> None:
        details_json = json.dumps(obj.to_details_dict(), ensure_ascii=False)
        self._conn.execute(
            """
            INSERT INTO metadata_objects (
                full_name, object_type, object_type_plural, name,
                synonym, comment, explanation, mdo_path, details_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(full_name) DO UPDATE SET
                object_type = excluded.object_type,
                object_type_plural = excluded.object_type_plural,
                name = excluded.name,
                synonym = excluded.synonym,
                comment = excluded.comment,
                explanation = excluded.explanation,
                mdo_path = excluded.mdo_path,
                details_json = excluded.details_json
            """,
            (
                obj.full_name,
                obj.object_type,
                obj.object_type_plural,
                obj.name,
                obj.synonym,
                obj.comment,
                obj.explanation,
                obj.mdo_path,
                details_json,
            ),
        )

    def commit(self) -> None:
        self._conn.commit()

    def get_by_full_name(self, full_name: str) -> dict | None:
        row = self._conn.execute(
            "SELECT details_json FROM metadata_objects WHERE full_name = ?",
            (full_name,),
        ).fetchone()
        if row:
            return json.loads(row["details_json"])
        return None

    def resolve_object_name(self, object_name: str) -> str | None:
        """
        Resolve user input to full_name: Документ.X, X, or partial match.
        """
        name = object_name.strip()
        if not name:
            return None

        row = self._conn.execute(
            "SELECT full_name FROM metadata_objects WHERE full_name = ?",
            (name,),
        ).fetchone()
        if row:
            return row["full_name"]

        if "." not in name:
            rows = self._conn.execute(
                "SELECT full_name FROM metadata_objects WHERE name = ?",
                (name,),
            ).fetchall()
            if len(rows) == 1:
                return rows[0]["full_name"]

        suffix = f".{name}"
        rows = self._conn.execute(
            "SELECT full_name FROM metadata_objects WHERE full_name LIKE ?",
            (f"%{suffix}",),
        ).fetchall()
        if len(rows) == 1:
            return rows[0]["full_name"]
        return None

    def search_fts(
        self,
        query: str,
        limit: int = 5,
        object_type: str = "",
    ) -> list[dict]:
        fts_query = _build_fts_query(query)
        if not fts_query:
            return []

        sql = """
            SELECT m.full_name, m.object_type, m.object_type_plural,
                   m.name, m.synonym, m.mdo_path, m.details_json,
                   bm25(metadata_fts) AS rank
            FROM metadata_fts f
            JOIN metadata_objects m ON m.id = f.rowid
            WHERE metadata_fts MATCH ?
        """
        params: list[object] = [fts_query]

        if object_type.strip():
            # Filter in Python after fetch — FTS cannot easily filter object_type_plural
            fetch_limit = max(limit * 20, 100)
        else:
            fetch_limit = limit

        sql += " ORDER BY rank LIMIT ?"
        params.append(fetch_limit)

        rows = self._conn.execute(sql, params).fetchall()
        results: list[dict] = []
        for row in rows:
            if object_type.strip() and not object_type_matches_filter(
                row["object_type_plural"],
                row["object_type"],
                object_type,
            ):
                continue
            results.append(_row_to_hit(row))
            if len(results) >= limit:
                break
        return results

    def search_grep(
        self,
        query: str,
        limit: int = 5,
        object_type: str = "",
    ) -> list[dict]:
        pattern = f"%{query}%"
        sql = """
            SELECT full_name, object_type, object_type_plural,
                   name, synonym, mdo_path, details_json
            FROM metadata_objects
            WHERE full_name LIKE ? OR name LIKE ? OR synonym LIKE ?
               OR comment LIKE ? OR explanation LIKE ?
            LIMIT ?
        """
        fetch_limit = max(limit * 20, 100) if object_type.strip() else limit
        rows = self._conn.execute(
            sql,
            (pattern, pattern, pattern, pattern, pattern, fetch_limit),
        ).fetchall()

        results: list[dict] = []
        for row in rows:
            if object_type.strip() and not object_type_matches_filter(
                row["object_type_plural"],
                row["object_type"],
                object_type,
            ):
                continue
            results.append(_row_to_hit(row))
            if len(results) >= limit:
                break
        return results

    def list_for_embedding(self) -> list[dict]:
        """Rows for vector index: full_name, text, object_type, mdo_path."""
        from avs_1c_code_metadata_mcp.embeddings.text import metadata_embed_text

        rows = self._conn.execute(
            """
            SELECT full_name, name, synonym, comment, explanation,
                   object_type, mdo_path
            FROM metadata_objects
            ORDER BY full_name
            """
        ).fetchall()
        out: list[dict] = []
        for row in rows:
            text = metadata_embed_text(
                full_name=row["full_name"],
                name=row["name"],
                synonym=row["synonym"] or "",
                comment=row["comment"] or "",
                explanation=row["explanation"] or "",
            )
            out.append(
                {
                    "full_name": row["full_name"],
                    "text": text,
                    "object_type": row["object_type"],
                    "mdo_path": row["mdo_path"],
                }
            )
        return out


def _row_to_hit(row: sqlite3.Row) -> dict:
    hit = {
        "full_name": row["full_name"],
        "object_type": row["object_type"],
        "synonym": row["synonym"] or "",
        "name": row["name"],
        "mdo_path": row["mdo_path"],
    }
    if "rank" in row.keys():
        hit["rank"] = row["rank"]
    return hit


def _build_fts_query(query: str) -> str:
    """
    Build FTS5 query: token prefix match, AND between tokens.
    Qualified names like РегистрНакопления.ТоварыОрганизаций stay as one token.
    """
    text = query.strip()
    if not text:
        return ""

    tokens: list[str] = []
    for part in re.split(r"\s+", text):
        part = part.strip()
        if not part:
            continue
        # Escape FTS special chars except dot inside qualified names
        if "." in part:
            escaped = part.replace('"', '""')
            tokens.append(f'"{escaped}"*')
        else:
            cleaned = re.sub(r'["*]', "", part)
            if cleaned:
                tokens.append(f"{cleaned}*")

    if not tokens:
        return ""
    return " ".join(tokens)
