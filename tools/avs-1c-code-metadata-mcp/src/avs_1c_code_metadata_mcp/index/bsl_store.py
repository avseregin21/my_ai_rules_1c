"""SQLite FTS storage for BSL modules and routines."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from avs_1c_code_metadata_mcp.bsl.calls import CallEdge, extract_call_edges
from avs_1c_code_metadata_mcp.bsl.parser import ModuleStructure
from avs_1c_code_metadata_mcp.index.db import open_index_db

BSL_SCHEMA_VERSION = 1
CODE_SNIPPET_MAX = 4000
MAX_MODULE_BYTES = 5 * 1024 * 1024

_BSL_DDL = """
CREATE TABLE IF NOT EXISTS bsl_schema_info (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bsl_modules (
    id INTEGER PRIMARY KEY,
    module_path TEXT NOT NULL UNIQUE,
    rel_path TEXT NOT NULL,
    line_count INTEGER NOT NULL,
    procedure_count INTEGER NOT NULL,
    function_count INTEGER NOT NULL,
    structure_json TEXT NOT NULL,
    content TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS bsl_modules_fts USING fts5(
    module_path,
    rel_path,
    content,
    content='bsl_modules',
    content_rowid='id',
    tokenize='unicode61'
);

CREATE TABLE IF NOT EXISTS bsl_routines (
    id INTEGER PRIMARY KEY,
    module_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    line INTEGER NOT NULL,
    export INTEGER NOT NULL,
    module_path TEXT NOT NULL,
    FOREIGN KEY (module_id) REFERENCES bsl_modules(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_bsl_routines_name ON bsl_routines(name);
CREATE INDEX IF NOT EXISTS idx_bsl_routines_name_lower ON bsl_routines(name COLLATE NOCASE);

CREATE VIRTUAL TABLE IF NOT EXISTS bsl_routines_fts USING fts5(
    name,
    module_path,
    kind,
    content='bsl_routines',
    content_rowid='id',
    tokenize='unicode61'
);

CREATE TRIGGER IF NOT EXISTS bsl_modules_ai AFTER INSERT ON bsl_modules BEGIN
    INSERT INTO bsl_modules_fts(rowid, module_path, rel_path, content)
    VALUES (new.id, new.module_path, new.rel_path, new.content);
END;

CREATE TRIGGER IF NOT EXISTS bsl_modules_ad AFTER DELETE ON bsl_modules BEGIN
    INSERT INTO bsl_modules_fts(bsl_modules_fts, rowid, module_path, rel_path, content)
    VALUES ('delete', old.id, old.module_path, old.rel_path, old.content);
END;

CREATE TRIGGER IF NOT EXISTS bsl_modules_au AFTER UPDATE ON bsl_modules BEGIN
    INSERT INTO bsl_modules_fts(bsl_modules_fts, rowid, module_path, rel_path, content)
    VALUES ('delete', old.id, old.module_path, old.rel_path, old.content);
    INSERT INTO bsl_modules_fts(rowid, module_path, rel_path, content)
    VALUES (new.id, new.module_path, new.rel_path, new.content);
END;

CREATE TRIGGER IF NOT EXISTS bsl_routines_ai AFTER INSERT ON bsl_routines BEGIN
    INSERT INTO bsl_routines_fts(rowid, name, module_path, kind)
    VALUES (new.id, new.name, new.module_path, new.kind);
END;

CREATE TRIGGER IF NOT EXISTS bsl_routines_ad AFTER DELETE ON bsl_routines BEGIN
    INSERT INTO bsl_routines_fts(bsl_routines_fts, rowid, name, module_path, kind)
    VALUES ('delete', old.id, old.name, old.module_path, old.kind);
END;

CREATE TRIGGER IF NOT EXISTS bsl_routines_au AFTER UPDATE ON bsl_routines BEGIN
    INSERT INTO bsl_routines_fts(bsl_routines_fts, rowid, name, module_path, kind)
    VALUES ('delete', old.id, old.name, old.module_path, old.kind);
    INSERT INTO bsl_routines_fts(rowid, name, module_path, kind)
    VALUES (new.id, new.name, new.module_path, new.kind);
END;

CREATE TABLE IF NOT EXISTS bsl_call_edges (
    id INTEGER PRIMARY KEY,
    caller_module TEXT NOT NULL,
    caller_routine TEXT NOT NULL,
    callee_name TEXT NOT NULL,
    callee_module TEXT,
    callee_qualified TEXT NOT NULL,
    line INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_call_edges_callee_name ON bsl_call_edges(callee_name);
CREATE INDEX IF NOT EXISTS idx_call_edges_caller_routine ON bsl_call_edges(caller_routine);
CREATE INDEX IF NOT EXISTS idx_call_edges_caller_module ON bsl_call_edges(caller_module, caller_routine);
"""


class BslStore:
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
        self._conn.executescript(_BSL_DDL)
        self._conn.execute(
            "INSERT OR IGNORE INTO bsl_schema_info (key, value) VALUES ('version', ?)",
            (str(BSL_SCHEMA_VERSION),),
        )
        self._conn.commit()

    def clear(self) -> None:
        self._conn.execute("DELETE FROM bsl_call_edges")
        self._conn.execute("DELETE FROM bsl_routines")
        self._conn.execute("DELETE FROM bsl_modules")
        self._conn.commit()

    def delete_module(self, module_path: str) -> int:
        self._conn.execute(
            "DELETE FROM bsl_call_edges WHERE caller_module = ?",
            (module_path,),
        )
        cur = self._conn.execute(
            "DELETE FROM bsl_modules WHERE module_path = ?",
            (module_path,),
        )
        return cur.rowcount

    def call_edge_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS c FROM bsl_call_edges").fetchone()
        return int(row["c"]) if row else 0

    def module_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS c FROM bsl_modules").fetchone()
        return int(row["c"]) if row else 0

    def routine_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS c FROM bsl_routines").fetchone()
        return int(row["c"]) if row else 0

    def upsert_module(
        self,
        module_path: str,
        rel_path: str,
        content: str,
        structure: ModuleStructure,
    ) -> None:
        structure_json = json.dumps(structure.to_dict(), ensure_ascii=False)
        proc_count = len(structure.procedures)
        func_count = len(structure.functions)

        self._conn.execute(
            """
            INSERT INTO bsl_modules (
                module_path, rel_path, line_count, procedure_count, function_count,
                structure_json, content
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(module_path) DO UPDATE SET
                rel_path = excluded.rel_path,
                line_count = excluded.line_count,
                procedure_count = excluded.procedure_count,
                function_count = excluded.function_count,
                structure_json = excluded.structure_json,
                content = excluded.content
            """,
            (
                module_path,
                rel_path,
                structure.line_count,
                proc_count,
                func_count,
                structure_json,
                content,
            ),
        )
        row = self._conn.execute(
            "SELECT id FROM bsl_modules WHERE module_path = ?",
            (module_path,),
        ).fetchone()
        if not row:
            return
        module_id = int(row["id"])

        self._conn.execute("DELETE FROM bsl_routines WHERE module_id = ?", (module_id,))
        for routine in structure.procedures + structure.functions:
            self._conn.execute(
                """
                INSERT INTO bsl_routines (
                    module_id, name, kind, line, export, module_path
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    module_id,
                    routine.name,
                    routine.kind,
                    routine.line,
                    1 if routine.export else 0,
                    module_path,
                ),
            )

        self._replace_call_edges_for_module(module_path, content, structure)

    def rebuild_call_edges(self, module_path: str, content: str, structure: ModuleStructure) -> int:
        self._replace_call_edges_for_module(module_path, content, structure)
        return self.call_edge_count()

    def _replace_call_edges_for_module(
        self,
        module_path: str,
        content: str,
        structure: ModuleStructure,
    ) -> None:
        self._conn.execute(
            "DELETE FROM bsl_call_edges WHERE caller_module = ?",
            (module_path,),
        )
        edges = extract_call_edges(module_path, content, structure)
        for edge in edges:
            self._insert_call_edge(edge)

    def _insert_call_edge(self, edge: CallEdge) -> None:
        self._conn.execute(
            """
            INSERT INTO bsl_call_edges (
                caller_module, caller_routine, callee_name, callee_module,
                callee_qualified, line
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                edge.caller_module,
                edge.caller_routine,
                edge.callee_name,
                edge.callee_module,
                edge.callee_qualified,
                edge.line,
            ),
        )

    def get_call_hierarchy_callers(self, method_name: str, *, depth: int = 3) -> list[dict]:
        name = method_name.strip()
        if not name:
            return []

        visited: set[tuple[str, str]] = set()
        frontier = {(None, name)}
        levels: list[dict] = []

        for level in range(1, depth + 1):
            if not frontier:
                break
            rows_at_level: list[dict] = []
            next_frontier: set[tuple[str, str]] = set()

            for _module, routine in sorted(frontier, key=lambda item: item[1]):
                rows = self._conn.execute(
                    """
                    SELECT DISTINCT caller_module, caller_routine, callee_qualified, line
                    FROM bsl_call_edges
                    WHERE callee_name = ? COLLATE NOCASE
                    ORDER BY caller_module, caller_routine
                    """,
                    (routine,),
                ).fetchall()

                for row in rows:
                    key = (row["caller_module"], row["caller_routine"])
                    if key in visited:
                        continue
                    visited.add(key)
                    item = {
                        "level": level,
                        "caller_module": row["caller_module"],
                        "caller_routine": row["caller_routine"],
                        "callee_name": routine,
                        "callee_qualified": row["callee_qualified"],
                        "line": row["line"],
                    }
                    rows_at_level.append(item)
                    next_frontier.add(key)

            if rows_at_level:
                levels.append({"level": level, "nodes": rows_at_level})
            frontier = next_frontier

        return levels

    def get_call_hierarchy_callees(self, method_name: str, *, depth: int = 3) -> list[dict]:
        name = method_name.strip()
        if not name:
            return []

        starters = self._conn.execute(
            """
            SELECT DISTINCT caller_module, caller_routine
            FROM bsl_call_edges
            WHERE caller_routine = ? COLLATE NOCASE
            ORDER BY caller_module
            """,
            (name,),
        ).fetchall()

        if not starters:
            starters = self._conn.execute(
                """
                SELECT module_path AS caller_module, name AS caller_routine
                FROM bsl_routines
                WHERE name = ? COLLATE NOCASE
                ORDER BY module_path
                LIMIT 20
                """,
                (name,),
            ).fetchall()

        current = [(row["caller_module"], row["caller_routine"]) for row in starters]
        visited_edges: set[tuple[str, str, str]] = set()
        levels: list[dict] = []

        for level in range(1, depth + 1):
            if not current:
                break

            nodes: list[dict] = []
            next_current: list[tuple[str, str]] = []

            for module, routine in current:
                rows = self._conn.execute(
                    """
                    SELECT callee_name, callee_module, callee_qualified, line
                    FROM bsl_call_edges
                    WHERE caller_module = ? AND caller_routine = ?
                    ORDER BY line
                    """,
                    (module, routine),
                ).fetchall()

                for row in rows:
                    key = (module, routine, row["callee_qualified"])
                    if key in visited_edges:
                        continue
                    visited_edges.add(key)
                    nodes.append(
                        {
                            "level": level,
                            "caller_module": module,
                            "caller_routine": routine,
                            "callee_name": row["callee_name"],
                            "callee_module": row["callee_module"],
                            "callee_qualified": row["callee_qualified"],
                            "line": row["line"],
                        }
                    )
                    for child in self._routines_named(row["callee_name"]):
                        next_current.append(child)

            if nodes:
                levels.append({"level": level, "nodes": nodes})
            current = next_current

        return levels

    def _routines_named(self, routine_name: str) -> list[tuple[str, str]]:
        rows = self._conn.execute(
            """
            SELECT DISTINCT caller_module, caller_routine
            FROM bsl_call_edges
            WHERE caller_routine = ? COLLATE NOCASE
            """,
            (routine_name,),
        ).fetchall()
        if rows:
            return [(row["caller_module"], row["caller_routine"]) for row in rows]

        rows = self._conn.execute(
            """
            SELECT module_path, name
            FROM bsl_routines
            WHERE name = ? COLLATE NOCASE
            LIMIT 5
            """,
            (routine_name,),
        ).fetchall()
        return [(row["module_path"], row["name"]) for row in rows]

    def commit(self) -> None:
        self._conn.commit()

    def search_code_fts(self, query: str, limit: int = 5) -> list[dict]:
        fts_query = _build_fts_query(query)
        if not fts_query:
            return []

        rows = self._conn.execute(
            """
            SELECT m.module_path, m.rel_path, m.content, bm25(bsl_modules_fts) AS rank
            FROM bsl_modules_fts f
            JOIN bsl_modules m ON m.id = f.rowid
            WHERE bsl_modules_fts MATCH ?
            ORDER BY rank
            LIMIT ?
            """,
            (fts_query, limit),
        ).fetchall()

        return [_code_hit(row, query) for row in rows]

    def search_code_grep(self, query: str, limit: int = 5) -> list[dict]:
        pattern = f"%{query}%"
        rows = self._conn.execute(
            """
            SELECT module_path, rel_path, content
            FROM bsl_modules
            WHERE content LIKE ?
            LIMIT ?
            """,
            (pattern, limit),
        ).fetchall()
        return [_code_hit(row, query) for row in rows]

    def search_functions(
        self,
        name: str,
        *,
        exact: bool = True,
        limit: int = 10,
    ) -> list[dict]:
        name = name.strip()
        if not name:
            return []

        if exact:
            rows = self._conn.execute(
                """
                SELECT name, kind, line, export, module_path
                FROM bsl_routines
                WHERE name = ? COLLATE NOCASE
                ORDER BY module_path
                LIMIT ?
                """,
                (name, limit),
            ).fetchall()
            if rows:
                return [_routine_hit(row) for row in rows]

        fts_query = _build_fts_query(name)
        if fts_query:
            rows = self._conn.execute(
                """
                SELECT r.name, r.kind, r.line, r.export, r.module_path,
                       bm25(bsl_routines_fts) AS rank
                FROM bsl_routines_fts f
                JOIN bsl_routines r ON r.id = f.rowid
                WHERE bsl_routines_fts MATCH ?
                ORDER BY rank
                LIMIT ?
                """,
                (fts_query, limit),
            ).fetchall()
            if rows:
                return [_routine_hit(row) for row in rows]

        pattern = f"%{name}%"
        rows = self._conn.execute(
            """
            SELECT name, kind, line, export, module_path
            FROM bsl_routines
            WHERE name LIKE ? COLLATE NOCASE
            ORDER BY module_path
            LIMIT ?
            """,
            (pattern, limit),
        ).fetchall()
        return [_routine_hit(row) for row in rows]

    def get_module_structure(self, module_path: str) -> dict | None:
        resolved = self._resolve_module_path(module_path)
        if not resolved:
            return None
        row = self._conn.execute(
            """
            SELECT module_path, rel_path, line_count, procedure_count, function_count,
                   structure_json
            FROM bsl_modules WHERE module_path = ?
            """,
            (resolved,),
        ).fetchone()
        if not row:
            return None
        structure = json.loads(row["structure_json"])
        return {
            "module_path": row["module_path"],
            "rel_path": row["rel_path"],
            "line_count": row["line_count"],
            "procedure_count": row["procedure_count"],
            "function_count": row["function_count"],
            **structure,
        }

    def _resolve_module_path(self, module_path: str) -> str | None:
        path = module_path.strip().replace("\\", "/")
        if not path:
            return None

        row = self._conn.execute(
            "SELECT module_path FROM bsl_modules WHERE module_path = ?",
            (path,),
        ).fetchone()
        if row:
            return row["module_path"]

        if not path.lower().endswith(".bsl"):
            path = f"{path}/Module.bsl" if not path.endswith("/") else f"{path}Module.bsl"

        rows = self._conn.execute(
            """
            SELECT module_path FROM bsl_modules
            WHERE module_path LIKE ? OR rel_path LIKE ?
            ORDER BY length(module_path) ASC
            LIMIT 5
            """,
            (f"%{path}", f"%{path}"),
        ).fetchall()
        if len(rows) == 1:
            return rows[0]["module_path"]
        for row in rows:
            mp = row["module_path"]
            if mp.endswith(path) or path in mp:
                return mp
        return rows[0]["module_path"] if rows else None

    def list_routines_for_embedding(self) -> list[dict]:
        from avs_1c_code_metadata_mcp.bsl.routine_chunks import routines_for_embedding

        rows = self._conn.execute(
            "SELECT module_path, rel_path, content FROM bsl_modules ORDER BY module_path"
        ).fetchall()
        out: list[dict] = []
        for row in rows:
            mp = row["module_path"]
            content = row["content"] or ""
            out.extend(routines_for_embedding(mp, row["rel_path"], content))
        return out

    def list_routine_vector_ids(self, module_path: str) -> list[str]:
        from avs_1c_code_metadata_mcp.embeddings.text import routine_vector_id

        resolved = self._resolve_module_path(module_path) or module_path
        rows = self._conn.execute(
            "SELECT name, kind FROM bsl_routines WHERE module_path = ?",
            (resolved,),
        ).fetchall()
        return [routine_vector_id(resolved, row["kind"], row["name"]) for row in rows]

    def get_routine_snippet(
        self,
        module_path: str,
        routine_name: str,
        query: str = "",
        *,
        max_chars: int = CODE_SNIPPET_MAX,
    ) -> dict | None:
        from avs_1c_code_metadata_mcp.bsl.routine_body import extract_routine_body

        resolved = self._resolve_module_path(module_path)
        if not resolved:
            return None
        row = self._conn.execute(
            """
            SELECT m.module_path, m.rel_path, m.content, r.name, r.kind, r.line
            FROM bsl_modules m
            JOIN bsl_routines r ON r.module_id = m.id
            WHERE m.module_path = ? AND r.name = ? COLLATE NOCASE
            LIMIT 1
            """,
            (resolved, routine_name),
        ).fetchone()
        if not row:
            return None
        content = row["content"] or ""
        body = extract_routine_body(content, row["name"], row["line"])
        return {
            "module_path": row["module_path"],
            "rel_path": row["rel_path"],
            "path": row["module_path"],
            "routine_name": row["name"],
            "kind": row["kind"],
            "line": row["line"],
            "snippet": _extract_snippet(body or content, query, max_chars),
        }

    def get_module_snippet(self, module_path: str, *, max_chars: int = CODE_SNIPPET_MAX) -> dict | None:
        resolved = self._resolve_module_path(module_path)
        if not resolved:
            return None
        row = self._conn.execute(
            "SELECT module_path, rel_path, content FROM bsl_modules WHERE module_path = ?",
            (resolved,),
        ).fetchone()
        if not row:
            return None
        content = row["content"] or ""
        return {
            "module_path": row["module_path"],
            "rel_path": row["rel_path"],
            "path": row["module_path"],
            "snippet": content[:max_chars],
            "line": 1,
        }


def _code_hit(row: sqlite3.Row, query: str) -> dict:
    content = row["content"] or ""
    hit = {
        "module_path": row["module_path"],
        "rel_path": row["rel_path"],
        "snippet": _extract_snippet(content, query, CODE_SNIPPET_MAX),
        "line": _find_line(content, query),
    }
    if "rank" in row.keys():
        hit["rank"] = row["rank"]
    return hit


def _routine_hit(row: sqlite3.Row) -> dict:
    return {
        "name": row["name"],
        "kind": row["kind"],
        "line": row["line"],
        "export": bool(row["export"]),
        "module_path": row["module_path"],
    }


def _extract_snippet(content: str, query: str, max_len: int) -> str:
    if not content:
        return ""
    needle = query.strip()
    pos = content.lower().find(needle.lower()) if needle else -1
    if pos < 0:
        return content[:max_len]

    half = max_len // 2
    start = max(0, pos - half)
    end = min(len(content), start + max_len)
    if end - start < max_len:
        start = max(0, end - max_len)
    snippet = content[start:end]
    if start > 0:
        snippet = "…" + snippet
    if end < len(content):
        snippet = snippet + "…"
    return snippet


def _find_line(content: str, query: str) -> int | None:
    needle = query.strip()
    if not needle:
        return None
    pos = content.lower().find(needle.lower())
    if pos < 0:
        return None
    return content[:pos].count("\n") + 1


def _build_fts_query(query: str) -> str:
    text = query.strip()
    if not text:
        return ""

    tokens: list[str] = []
    for part in re.split(r"\s+", text):
        part = part.strip()
        if not part:
            continue
        if "." in part:
            escaped = part.replace('"', '""')
            tokens.append(f'"{escaped}"*')
        else:
            cleaned = re.sub(r'["*]', "", part)
            if cleaned:
                tokens.append(f"{cleaned}*")
    return " ".join(tokens) if tokens else ""
