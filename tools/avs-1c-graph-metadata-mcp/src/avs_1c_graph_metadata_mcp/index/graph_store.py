"""SQLite graph: metadata objects, edges (USED_IN, DO_MOVEMENTS_IN, CALLS, …), routines."""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path

logger = logging.getLogger(__name__)

from avs_1c_graph_metadata_mcp.index.db import open_index_db
from avs_1c_graph_metadata_mcp.mdo.type_refs import TypeRefEdge, extract_type_refs
from avs_1c_graph_metadata_mcp.mdo.types import MetadataObject

GRAPH_SCHEMA_VERSION = 2

_EDGE_USED_IN = "USED_IN"
_EDGE_MOVEMENTS = "DO_MOVEMENTS_IN"
_EDGE_CALLS = "CALLS"
_EDGE_CONTAINS = "CONTAINS"
_EDGE_SUBSCRIBES = "SUBSCRIBES_TO"

_METADATA_EDGE_TYPES = frozenset({_EDGE_USED_IN, _EDGE_MOVEMENTS, _EDGE_CONTAINS, _EDGE_SUBSCRIBES})
_ALL_EDGE_TYPES = _METADATA_EDGE_TYPES | {_EDGE_CALLS}

_CALL_V1_LIMITATIONS = [
    "CALLS built via regex on Имя( and Модуль.Имя(",
    "callers match by routine name across modules unless object_name disambiguates",
    "dynamic calls and Execute/Eval are not resolved",
]

_GRAPH_DDL = """
CREATE TABLE IF NOT EXISTS graph_schema_info (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS metadata_objects (
    full_name TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    object_type TEXT NOT NULL,
    object_type_plural TEXT NOT NULL,
    uuid TEXT,
    synonym TEXT,
    comment TEXT,
    explanation TEXT DEFAULT '',
    help_text TEXT DEFAULT '',
    origin TEXT DEFAULT 'base',
    extension_name TEXT DEFAULT '',
    base_full_name TEXT DEFAULT '',
    mdo_path TEXT NOT NULL,
    details_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_metadata_objects_uuid ON metadata_objects(uuid);
CREATE INDEX IF NOT EXISTS idx_metadata_objects_name ON metadata_objects(name);
CREATE INDEX IF NOT EXISTS idx_metadata_objects_type ON metadata_objects(object_type_plural);

CREATE TABLE IF NOT EXISTS graph_edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    edge_type TEXT NOT NULL,
    source TEXT NOT NULL,
    target TEXT NOT NULL,
    field_path TEXT,
    extra_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_edges_type_source ON graph_edges(edge_type, source);
CREATE INDEX IF NOT EXISTS idx_edges_type_target ON graph_edges(edge_type, target);
CREATE INDEX IF NOT EXISTS idx_edges_source ON graph_edges(source);
CREATE INDEX IF NOT EXISTS idx_edges_target ON graph_edges(target);

CREATE TABLE IF NOT EXISTS bsl_routines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module_path TEXT NOT NULL,
    routine_name TEXT NOT NULL,
    kind TEXT NOT NULL,
    line INTEGER NOT NULL,
    export INTEGER NOT NULL,
    owner_object TEXT,
    UNIQUE(module_path, routine_name)
);

CREATE INDEX IF NOT EXISTS idx_bsl_routines_name ON bsl_routines(routine_name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_bsl_routines_owner ON bsl_routines(owner_object, routine_name);

CREATE TABLE IF NOT EXISTS bsl_modules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module_path TEXT NOT NULL UNIQUE,
    content TEXT NOT NULL,
    structure_json TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS metadata_fts USING fts5(
    full_name,
    name,
    synonym,
    comment,
    explanation,
    help_text,
    object_type,
    object_type_plural,
    content='metadata_objects',
    content_rowid='rowid',
    tokenize='unicode61'
);

CREATE VIRTUAL TABLE IF NOT EXISTS bsl_modules_fts USING fts5(
    module_path,
    content,
    content='bsl_modules',
    content_rowid='id',
    tokenize='unicode61'
);

CREATE VIRTUAL TABLE IF NOT EXISTS bsl_routines_fts USING fts5(
    routine_name,
    module_path,
    kind,
    content='bsl_routines',
    content_rowid='rowid',
    tokenize='unicode61'
);
"""

_FTS_TRIGGERS = """
CREATE TRIGGER IF NOT EXISTS metadata_objects_ai AFTER INSERT ON metadata_objects BEGIN
    INSERT INTO metadata_fts(rowid, full_name, name, synonym, comment, explanation, help_text,
        object_type, object_type_plural)
    VALUES (new.rowid, new.full_name, new.name, new.synonym, new.comment,
        new.explanation, new.help_text, new.object_type, new.object_type_plural);
END;

CREATE TRIGGER IF NOT EXISTS metadata_objects_ad AFTER DELETE ON metadata_objects BEGIN
    INSERT INTO metadata_fts(metadata_fts, rowid, full_name, name, synonym, comment,
        explanation, help_text, object_type, object_type_plural)
    VALUES ('delete', old.rowid, old.full_name, old.name, old.synonym, old.comment,
        old.explanation, old.help_text, old.object_type, old.object_type_plural);
END;

CREATE TRIGGER IF NOT EXISTS metadata_objects_au AFTER UPDATE ON metadata_objects BEGIN
    INSERT INTO metadata_fts(metadata_fts, rowid, full_name, name, synonym, comment,
        explanation, help_text, object_type, object_type_plural)
    VALUES ('delete', old.rowid, old.full_name, old.name, old.synonym, old.comment,
        old.explanation, old.help_text, old.object_type, old.object_type_plural);
    INSERT INTO metadata_fts(rowid, full_name, name, synonym, comment, explanation, help_text,
        object_type, object_type_plural)
    VALUES (new.rowid, new.full_name, new.name, new.synonym, new.comment,
        new.explanation, new.help_text, new.object_type, new.object_type_plural);
END;

CREATE TRIGGER IF NOT EXISTS bsl_modules_ai AFTER INSERT ON bsl_modules BEGIN
    INSERT INTO bsl_modules_fts(rowid, module_path, content)
    VALUES (new.id, new.module_path, new.content);
END;

CREATE TRIGGER IF NOT EXISTS bsl_modules_ad AFTER DELETE ON bsl_modules BEGIN
    INSERT INTO bsl_modules_fts(bsl_modules_fts, rowid, module_path, content)
    VALUES ('delete', old.id, old.module_path, old.content);
END;

CREATE TRIGGER IF NOT EXISTS bsl_modules_au AFTER UPDATE ON bsl_modules BEGIN
    INSERT INTO bsl_modules_fts(bsl_modules_fts, rowid, module_path, content)
    VALUES ('delete', old.id, old.module_path, old.content);
    INSERT INTO bsl_modules_fts(rowid, module_path, content)
    VALUES (new.id, new.module_path, new.content);
END;

CREATE TRIGGER IF NOT EXISTS bsl_routines_ai AFTER INSERT ON bsl_routines BEGIN
    INSERT INTO bsl_routines_fts(rowid, routine_name, module_path, kind)
    VALUES (new.rowid, new.routine_name, new.module_path, new.kind);
END;

CREATE TRIGGER IF NOT EXISTS bsl_routines_ad AFTER DELETE ON bsl_routines BEGIN
    INSERT INTO bsl_routines_fts(bsl_routines_fts, rowid, routine_name, module_path, kind)
    VALUES ('delete', old.rowid, old.routine_name, old.module_path, old.kind);
END;

CREATE TRIGGER IF NOT EXISTS bsl_routines_au AFTER UPDATE ON bsl_routines BEGIN
    INSERT INTO bsl_routines_fts(bsl_routines_fts, rowid, routine_name, module_path, kind)
    VALUES ('delete', old.rowid, old.routine_name, old.module_path, old.kind);
    INSERT INTO bsl_routines_fts(rowid, routine_name, module_path, kind)
    VALUES (new.rowid, new.routine_name, new.module_path, new.kind);
END;
"""

_CODE_SNIPPET_MAX = 4000


def routine_node_id(module_path: str, routine_name: str) -> str:
    return f"{module_path}#{routine_name}"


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
        self._migrate_schema_v2()
        self._conn.executescript(_FTS_TRIGGERS)
        self._conn.execute(
            "INSERT OR IGNORE INTO graph_schema_info (key, value) VALUES ('version', ?)",
            (str(GRAPH_SCHEMA_VERSION),),
        )
        self._conn.commit()

    def _migrate_schema_v2(self) -> None:
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(metadata_objects)").fetchall()
        }
        for col, ddl in (
            ("explanation", "ALTER TABLE metadata_objects ADD COLUMN explanation TEXT DEFAULT ''"),
            ("help_text", "ALTER TABLE metadata_objects ADD COLUMN help_text TEXT DEFAULT ''"),
            ("origin", "ALTER TABLE metadata_objects ADD COLUMN origin TEXT DEFAULT 'base'"),
            (
                "extension_name",
                "ALTER TABLE metadata_objects ADD COLUMN extension_name TEXT DEFAULT ''",
            ),
            (
                "base_full_name",
                "ALTER TABLE metadata_objects ADD COLUMN base_full_name TEXT DEFAULT ''",
            ),
        ):
            if col not in cols:
                self._conn.execute(ddl)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS bsl_modules ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "module_path TEXT NOT NULL UNIQUE, "
            "content TEXT NOT NULL, "
            "structure_json TEXT NOT NULL)"
        )
        fts_tables = {
            row[0]
            for row in self._conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%_fts'"
            ).fetchall()
        }
        if "metadata_fts" not in fts_tables:
            self._conn.execute(
                """
                CREATE VIRTUAL TABLE metadata_fts USING fts5(
                    full_name, name, synonym, comment, explanation, help_text,
                    object_type, object_type_plural,
                    content='metadata_objects', content_rowid='rowid', tokenize='unicode61'
                )
                """
            )
            self._rebuild_metadata_fts()
        if "bsl_modules_fts" not in fts_tables:
            self._conn.execute(
                """
                CREATE VIRTUAL TABLE bsl_modules_fts USING fts5(
                    module_path, content,
                    content='bsl_modules', content_rowid='id', tokenize='unicode61'
                )
                """
            )
        if "bsl_routines_fts" not in fts_tables:
            self._conn.execute(
                """
                CREATE VIRTUAL TABLE bsl_routines_fts USING fts5(
                    routine_name, module_path, kind,
                    content='bsl_routines', content_rowid='rowid', tokenize='unicode61'
                )
                """
            )
            self._rebuild_bsl_routines_fts()

    def _rebuild_metadata_fts(self) -> None:
        try:
            self._conn.execute("INSERT INTO metadata_fts(metadata_fts) VALUES('rebuild')")
        except sqlite3.OperationalError:
            pass

    def _rebuild_bsl_routines_fts(self) -> None:
        try:
            self._conn.execute("INSERT INTO bsl_routines_fts(bsl_routines_fts) VALUES('rebuild')")
        except sqlite3.OperationalError:
            pass

    def clear(self) -> None:
        self._conn.execute("DELETE FROM graph_edges")
        self._conn.execute("DELETE FROM bsl_routines")
        self._conn.execute("DELETE FROM bsl_modules")
        self._conn.execute("DELETE FROM metadata_objects")
        self._conn.commit()

    def commit(self) -> None:
        self._conn.commit()

    def object_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS c FROM metadata_objects").fetchone()
        return int(row["c"]) if row else 0

    def edge_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS c FROM graph_edges").fetchone()
        return int(row["c"]) if row else 0

    def routine_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS c FROM bsl_routines").fetchone()
        return int(row["c"]) if row else 0

    def edge_counts_by_type(self) -> dict[str, int]:
        rows = self._conn.execute(
            "SELECT edge_type, COUNT(*) AS c FROM graph_edges GROUP BY edge_type"
        ).fetchall()
        return {row["edge_type"]: int(row["c"]) for row in rows}

    def upsert_object(
        self,
        obj: MetadataObject,
        *,
        uuid: str = "",
        help_text: str = "",
        origin: str = "base",
        extension_name: str = "",
        base_full_name: str = "",
    ) -> None:
        details = obj.to_details_dict()
        if uuid:
            details["uuid"] = uuid
        if help_text:
            details["help_text"] = help_text
        self._conn.execute(
            """
            INSERT INTO metadata_objects (
                full_name, name, object_type, object_type_plural,
                uuid, synonym, comment, explanation, help_text,
                origin, extension_name, base_full_name,
                mdo_path, details_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(full_name) DO UPDATE SET
                name=excluded.name,
                object_type=excluded.object_type,
                object_type_plural=excluded.object_type_plural,
                uuid=excluded.uuid,
                synonym=excluded.synonym,
                comment=excluded.comment,
                explanation=excluded.explanation,
                help_text=excluded.help_text,
                origin=excluded.origin,
                extension_name=excluded.extension_name,
                base_full_name=excluded.base_full_name,
                mdo_path=excluded.mdo_path,
                details_json=excluded.details_json
            """,
            (
                obj.full_name,
                obj.name,
                obj.object_type,
                obj.object_type_plural,
                uuid,
                obj.synonym,
                obj.comment,
                obj.explanation,
                help_text,
                origin,
                extension_name,
                base_full_name,
                obj.mdo_path,
                json.dumps(details, ensure_ascii=False),
            ),
        )

    def delete_object(self, full_name: str) -> None:
        self._conn.execute("DELETE FROM metadata_objects WHERE full_name = ?", (full_name,))
        self._conn.execute(
            "DELETE FROM graph_edges WHERE source = ? OR target = ?",
            (full_name, full_name),
        )

    def delete_edges_for_source(self, source: str, edge_types: frozenset[str] | None = None) -> None:
        if edge_types:
            placeholders = ",".join("?" * len(edge_types))
            self._conn.execute(
                f"DELETE FROM graph_edges WHERE source = ? AND edge_type IN ({placeholders})",
                (source, *edge_types),
            )
        else:
            self._conn.execute("DELETE FROM graph_edges WHERE source = ?", (source,))

    def delete_edges_for_module(self, module_path: str) -> None:
        pattern = f"{module_path}#%"
        self._conn.execute(
            "DELETE FROM graph_edges WHERE source LIKE ? OR target LIKE ?",
            (pattern, pattern),
        )
        self._conn.execute("DELETE FROM bsl_routines WHERE module_path = ?", (module_path,))
        self._conn.execute("DELETE FROM bsl_modules WHERE module_path = ?", (module_path,))

    def get_full_name_by_mdo_path(self, mdo_path: str) -> str | None:
        row = self._conn.execute(
            "SELECT full_name FROM metadata_objects WHERE mdo_path = ?",
            (mdo_path,),
        ).fetchone()
        return row["full_name"] if row else None

    def _object_exists(self, full_name: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM metadata_objects WHERE full_name = ? LIMIT 1",
            (full_name,),
        ).fetchone()
        return row is not None

    def get_object(self, object_name: str) -> dict | None:
        resolved = self._resolve_object_name(object_name)
        if not resolved:
            return None
        row = self._conn.execute(
            "SELECT * FROM metadata_objects WHERE full_name = ?",
            (resolved,),
        ).fetchone()
        if not row:
            return None
        data = json.loads(row["details_json"])
        data["uuid"] = row["uuid"] or data.get("uuid", "")
        for field in ("synonym", "comment", "explanation", "help_text", "origin", "extension_name"):
            try:
                val = row[field]
            except (KeyError, IndexError):
                continue
            if val:
                data[field] = val
        return data

    def add_edge(
        self,
        edge_type: str,
        source: str,
        target: str,
        *,
        field_path: str = "",
        extra: dict | None = None,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO graph_edges (edge_type, source, target, field_path, extra_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                edge_type,
                source,
                target,
                field_path,
                json.dumps(extra or {}, ensure_ascii=False) if extra else None,
            ),
        )

    def replace_type_refs(self, obj: MetadataObject) -> int:
        self.delete_edges_for_source(obj.full_name, frozenset({_EDGE_USED_IN}))
        count = 0
        for edge in extract_type_refs(obj):
            self._add_used_in(edge)
            count += 1
        return count

    def _add_used_in(self, edge: TypeRefEdge) -> None:
        self.add_edge(
            _EDGE_USED_IN,
            edge.target_object,
            edge.source_object,
            field_path=edge.field_path,
            extra={"field_kind": edge.field_kind},
        )

    def replace_movements_for_document(self, document_full_name: str, registers: list[str]) -> int:
        self.delete_edges_for_source(document_full_name, frozenset({_EDGE_MOVEMENTS}))
        count = 0
        for register in registers:
            self.add_edge(_EDGE_MOVEMENTS, document_full_name, register)
            count += 1
        return count

    def replace_contains_forms(self, owner: str, forms: list[str]) -> int:
        self.delete_edges_for_source(owner, frozenset({_EDGE_CONTAINS}))
        count = 0
        for form_name in forms:
            form_node = f"{owner}.Форма.{form_name}"
            self.add_edge(_EDGE_CONTAINS, owner, form_node, field_path=f"forms.{form_name}")
            count += 1
        return count

    def index_bsl_module(
        self,
        module_path: str,
        structure,
        call_edges: list,
        *,
        owner_object: str | None = None,
        content: str = "",
    ) -> tuple[int, int]:
        self.delete_edges_for_module(module_path)

        if content:
            structure_json = json.dumps(structure.to_dict(), ensure_ascii=False)
            self._conn.execute(
                """
                INSERT INTO bsl_modules (module_path, content, structure_json)
                VALUES (?, ?, ?)
                ON CONFLICT(module_path) DO UPDATE SET
                    content = excluded.content,
                    structure_json = excluded.structure_json
                """,
                (module_path, content, structure_json),
            )

        routines = structure.procedures + structure.functions
        for routine in routines:
            try:
                self._conn.execute(
                    """
                    INSERT INTO bsl_routines (
                        module_path, routine_name, kind, line, export, owner_object
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(module_path, routine_name) DO UPDATE SET
                        kind = excluded.kind,
                        line = excluded.line,
                        export = excluded.export,
                        owner_object = excluded.owner_object
                    """,
                    (
                        module_path,
                        routine.name,
                        routine.kind,
                        routine.line,
                        1 if routine.export else 0,
                        owner_object,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                logger.error(
                    "bsl_routines insert failed: module_path=%s routine_name=%s kind=%s line=%s: %s",
                    module_path,
                    routine.name,
                    routine.kind,
                    routine.line,
                    exc,
                )
                raise

        call_count = 0
        for edge in call_edges:
            source = routine_node_id(module_path, edge.caller_routine)
            target = edge.callee_qualified
            self.add_edge(
                _EDGE_CALLS,
                source,
                target,
                extra={
                    "callee_name": edge.callee_name,
                    "callee_module": edge.callee_module,
                    "line": edge.line,
                    "caller_module": edge.caller_module,
                },
            )
            call_count += 1

        return len(routines), call_count

    def bsl_module_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS c FROM bsl_modules").fetchone()
        return int(row["c"]) if row else 0

    def stats_payload(self) -> dict:
        return {
            "metadata_objects": self.object_count(),
            "graph_edges": self.edge_count(),
            "edges_by_type": self.edge_counts_by_type(),
            "bsl_routines": self.routine_count(),
            "bsl_modules": self.bsl_module_count(),
            "fts": {
                "metadata": True,
                "bsl_modules": True,
                "bsl_routines": True,
                "embeddings": "disabled (stage 3)",
            },
            "stage": "2 — FTS + search_code + business_search",
            "limitations": _CALL_V1_LIMITATIONS,
        }

    def _resolve_object_name(self, object_name: str) -> str | None:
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
                "SELECT full_name FROM metadata_objects WHERE full_name LIKE ? LIMIT 5",
                (f"%.{name}",),
            ).fetchall()
            if len(rows) == 1:
                return rows[0]["full_name"]
        if self._object_exists(name):
            return name
        if self._name_in_graph(name):
            return name
        return None

    def _name_in_graph(self, name: str) -> bool:
        row = self._conn.execute(
            """
            SELECT 1 FROM graph_edges WHERE source = ? OR target = ?
            UNION
            SELECT 1 FROM bsl_routines WHERE owner_object = ? OR module_path = ?
            LIMIT 1
            """,
            (name, name, name, name),
        ).fetchone()
        return row is not None

    def find_objects_using_object(self, object_name: str, *, limit: int = 200) -> dict:
        resolved = self._resolve_object_name(object_name)
        if not resolved:
            return {"object_name": object_name, "resolved": None, "objects": [], "count": 0}
        rows = self._conn.execute(
            """
            SELECT DISTINCT target AS owner
            FROM graph_edges
            WHERE edge_type = ? AND source = ?
            ORDER BY target
            LIMIT ?
            """,
            (_EDGE_USED_IN, resolved, limit),
        ).fetchall()
        objects = [row["owner"] for row in rows]
        return {
            "object_name": object_name,
            "resolved": resolved,
            "objects": objects,
            "count": len(objects),
        }

    def find_usages_of_object(self, object_name: str, *, limit: int = 500) -> dict:
        resolved = self._resolve_object_name(object_name)
        if not resolved:
            return {"object_name": object_name, "resolved": None, "usages": [], "count": 0}
        rows = self._conn.execute(
            """
            SELECT target AS owner, field_path, extra_json
            FROM graph_edges
            WHERE edge_type = ? AND source = ?
            ORDER BY target, field_path
            LIMIT ?
            """,
            (_EDGE_USED_IN, resolved, limit),
        ).fetchall()
        usages = []
        for row in rows:
            extra = json.loads(row["extra_json"]) if row["extra_json"] else {}
            usages.append(
                {
                    "owner_object": row["owner"],
                    "field_path": row["field_path"] or "",
                    "field_kind": extra.get("field_kind", ""),
                }
            )
        return {
            "object_name": object_name,
            "resolved": resolved,
            "usages": usages,
            "count": len(usages),
        }

    def find_register_movement_docs(self, register_name: str, *, limit: int = 200) -> dict:
        resolved = self._resolve_object_name(register_name)
        if not resolved:
            return {"register_name": register_name, "resolved": None, "documents": [], "count": 0}
        rows = self._conn.execute(
            """
            SELECT DISTINCT source AS document
            FROM graph_edges
            WHERE edge_type = ? AND target = ?
            ORDER BY source
            LIMIT ?
            """,
            (_EDGE_MOVEMENTS, resolved, limit),
        ).fetchall()
        documents = [row["document"] for row in rows]
        return {
            "register_name": register_name,
            "resolved": resolved,
            "documents": documents,
            "count": len(documents),
        }

    def resolve_qualified_name(self, qualified_name: str) -> dict:
        name = qualified_name.strip()
        if not name:
            return {"qualified_name": name, "resolved": False, "matches": []}

        exact = self.get_object(name)
        if exact:
            return {
                "qualified_name": name,
                "resolved": True,
                "matches": [{"full_name": exact["full_name"], "match_type": "exact"}],
            }

        parts = name.split(".")
        matches: list[dict] = []
        if len(parts) >= 2:
            prefix = ".".join(parts[:2])
            obj = self.get_object(prefix)
            if obj:
                matches.append({"full_name": obj["full_name"], "match_type": "object_prefix"})
                if len(parts) > 2:
                    field_path = ".".join(parts[2:])
                    matches.append(
                        {
                            "full_name": obj["full_name"],
                            "field_path": field_path,
                            "match_type": "field_path",
                        }
                    )

        rows = self._conn.execute(
            "SELECT full_name FROM metadata_objects WHERE full_name LIKE ? LIMIT 10",
            (f"{name}%",),
        ).fetchall()
        for row in rows:
            fn = row["full_name"]
            if fn not in {m.get("full_name") for m in matches}:
                matches.append({"full_name": fn, "match_type": "prefix"})

        return {
            "qualified_name": name,
            "resolved": bool(matches),
            "matches": matches,
        }

    def find_by_guid(self, guid: str) -> dict:
        g = guid.strip()
        row = self._conn.execute(
            "SELECT full_name, object_type, name, uuid, synonym FROM metadata_objects WHERE uuid = ?",
            (g,),
        ).fetchone()
        if not row:
            return {"guid": g, "found": False, "object": None}
        return {
            "guid": g,
            "found": True,
            "object": {
                "full_name": row["full_name"],
                "object_type": row["object_type"],
                "name": row["name"],
                "uuid": row["uuid"],
                "synonym": row["synonym"],
            },
        }

    def list_objects_by_category(self, category: str, *, limit: int = 500) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT full_name, name, object_type, synonym
            FROM metadata_objects
            WHERE object_type_plural = ? OR object_type = ?
            ORDER BY full_name
            LIMIT ?
            """,
            (category, category, limit),
        ).fetchall()
        return [dict(row) for row in rows]

    def search_objects_by_name(self, fragment: str, *, limit: int = 50) -> list[dict]:
        pattern = f"%{fragment}%"
        rows = self._conn.execute(
            """
            SELECT full_name, name, object_type, synonym
            FROM metadata_objects
            WHERE full_name LIKE ? OR name LIKE ? OR synonym LIKE ?
            ORDER BY full_name
            LIMIT ?
            """,
            (pattern, pattern, pattern, limit),
        ).fetchall()
        return [dict(row) for row in rows]

    def trace_impact(
        self,
        object_name: str,
        *,
        depth: int = 3,
        direction: str = "downstream",
        relationship_types: list[str] | None = None,
    ) -> dict:
        resolved = self._resolve_object_name(object_name)
        if not resolved:
            return {
                "object_name": object_name,
                "resolved": None,
                "direction": direction,
                "depth": depth,
                "levels": [],
                "limitations": _CALL_V1_LIMITATIONS,
            }

        direction = (direction or "downstream").strip().lower()
        rel_types = self._normalize_rel_types(relationship_types)
        max_depth = self._max_depth_for_types(rel_types, depth)

        if direction == "upstream":
            levels = self._bfs(resolved, rel_types, max_depth, forward=False)
        elif direction == "both":
            down = self._bfs(resolved, rel_types, max_depth, forward=True)
            up = self._bfs(resolved, rel_types, max_depth, forward=False)
            levels = self._merge_both_levels(down, up)
        else:
            levels = self._bfs(resolved, rel_types, max_depth, forward=True)

        return {
            "object_name": object_name,
            "resolved": resolved,
            "direction": direction,
            "depth": max_depth,
            "relationship_types": sorted(rel_types),
            "levels": levels,
            "limitations": _CALL_V1_LIMITATIONS,
        }

    def trace_call_chain(
        self,
        routine_name: str,
        *,
        object_name: str | None = None,
        direction: str = "callees",
        depth: int = 3,
    ) -> dict:
        name = routine_name.strip()
        depth = max(1, min(10, depth))
        direction = (direction or "callees").strip().lower()

        start_nodes = self._resolve_routine_starts(name, object_name)
        if not start_nodes:
            return {
                "routine_name": name,
                "object_name": object_name,
                "direction": direction,
                "depth": depth,
                "levels": [],
                "limitations": _CALL_V1_LIMITATIONS,
            }

        levels: list[dict] = []
        visited: set[str] = set()
        frontier = list(start_nodes)
        visited.update(frontier)

        for level_num in range(1, depth + 1):
            next_frontier: list[str] = []
            nodes_out: list[dict] = []
            for node in frontier:
                if direction in ("callees", "both"):
                    for row in self._conn.execute(
                        """
                        SELECT target, extra_json FROM graph_edges
                        WHERE edge_type = ? AND source = ?
                        """,
                        (_EDGE_CALLS, node),
                    ):
                        target = row["target"]
                        extra = json.loads(row["extra_json"]) if row["extra_json"] else {}
                        nodes_out.append(
                            {
                                "node": node,
                                "callee_qualified": target,
                                "line": extra.get("line"),
                                "relation": "calls",
                            }
                        )
                        if target not in visited:
                            visited.add(target)
                            next_frontier.append(target)
                if direction in ("callers", "both"):
                    for row in self._conn.execute(
                        """
                        SELECT source, extra_json FROM graph_edges
                        WHERE edge_type = ? AND target = ?
                        """,
                        (_EDGE_CALLS, node),
                    ):
                        source = row["source"]
                        if source not in visited:
                            visited.add(source)
                            next_frontier.append(source)
                        nodes_out.append(
                            {
                                "node": node,
                                "caller": source,
                                "relation": "called_by",
                            }
                        )

            if nodes_out:
                levels.append({"level": level_num, "nodes": nodes_out})
            if not next_frontier:
                break
            frontier = next_frontier

        return {
            "routine_name": name,
            "object_name": object_name,
            "start_nodes": start_nodes,
            "direction": direction,
            "depth": depth,
            "levels": levels,
            "limitations": _CALL_V1_LIMITATIONS,
        }

    def _resolve_routine_starts(self, routine_name: str, object_name: str | None) -> list[str]:
        if object_name:
            resolved = self._resolve_object_name(object_name)
            if resolved:
                rows = self._conn.execute(
                    """
                    SELECT module_path, routine_name FROM bsl_routines
                    WHERE owner_object = ? AND routine_name = ? COLLATE NOCASE
                    """,
                    (resolved, routine_name),
                ).fetchall()
                if rows:
                    return [routine_node_id(r["module_path"], r["routine_name"]) for r in rows]

        rows = self._conn.execute(
            """
            SELECT module_path, routine_name FROM bsl_routines
            WHERE routine_name = ? COLLATE NOCASE
            """,
            (routine_name,),
        ).fetchall()
        return [routine_node_id(r["module_path"], r["routine_name"]) for r in rows]

    def _normalize_rel_types(self, relationship_types: list[str] | None) -> frozenset[str]:
        if not relationship_types:
            return frozenset({_EDGE_USED_IN, _EDGE_MOVEMENTS, _EDGE_CALLS})
        normalized: set[str] = set()
        for item in relationship_types:
            value = (item or "").strip().upper()
            if value in _ALL_EDGE_TYPES:
                normalized.add(value)
        return frozenset(normalized) if normalized else frozenset({_EDGE_USED_IN, _EDGE_MOVEMENTS, _EDGE_CALLS})

    def _max_depth_for_types(self, rel_types: frozenset[str], depth: int) -> int:
        if _EDGE_CALLS in rel_types and rel_types - {_EDGE_CALLS}:
            return max(1, min(10, depth))
        if rel_types == frozenset({_EDGE_CALLS}):
            return max(1, min(10, depth))
        return max(1, min(5, depth))

    def _bfs(
        self,
        start: str,
        rel_types: frozenset[str],
        max_depth: int,
        *,
        forward: bool,
    ) -> list[dict]:
        levels: list[dict] = []
        visited: set[str] = {start}
        frontier = [start]

        for level_num in range(1, max_depth + 1):
            edges_out: list[dict] = []
            next_frontier: list[str] = []
            for node in frontier:
                for edge_type in rel_types:
                    if edge_type == _EDGE_CALLS:
                        edges_out.extend(
                            self._expand_calls(node, forward, visited, next_frontier)
                        )
                    else:
                        edges_out.extend(
                            self._expand_metadata_edge(
                                node, edge_type, forward, visited, next_frontier
                            )
                        )
            if edges_out:
                levels.append({"level": level_num, "edges": edges_out})
            if not next_frontier:
                break
            frontier = next_frontier

        return levels

    def _expand_metadata_edge(
        self,
        node: str,
        edge_type: str,
        forward: bool,
        visited: set[str],
        next_frontier: list[str],
    ) -> list[dict]:
        """Downstream: follow outgoing edges (source=node). Upstream: incoming (target=node)."""
        results: list[dict] = []
        if forward:
            query = """
                SELECT source, target, field_path FROM graph_edges
                WHERE edge_type = ? AND source = ?
            """
        else:
            query = """
                SELECT source, target, field_path FROM graph_edges
                WHERE edge_type = ? AND target = ?
            """
        rows = self._conn.execute(query, (edge_type, node)).fetchall()
        for row in rows:
            other = row["target"] if forward else row["source"]
            results.append(
                {
                    "from": node,
                    "to": other,
                    "edge_type": edge_type,
                    "field_path": row["field_path"] or "",
                }
            )
            if other not in visited:
                visited.add(other)
                next_frontier.append(other)
        return results

    def _expand_calls(
        self,
        node: str,
        forward: bool,
        visited: set[str],
        next_frontier: list[str],
    ) -> list[dict]:
        results: list[dict] = []
        if "#" in node:
            if forward:
                rows = self._conn.execute(
                    "SELECT target FROM graph_edges WHERE edge_type = ? AND source = ?",
                    (_EDGE_CALLS, node),
                ).fetchall()
                for row in rows:
                    target = row["target"]
                    results.append(
                        {"from": node, "to": target, "edge_type": _EDGE_CALLS, "field_path": ""}
                    )
                    if target not in visited:
                        visited.add(target)
                        next_frontier.append(target)
            else:
                rows = self._conn.execute(
                    "SELECT source FROM graph_edges WHERE edge_type = ? AND target = ?",
                    (_EDGE_CALLS, node),
                ).fetchall()
                for row in rows:
                    source = row["source"]
                    results.append(
                        {"from": source, "to": node, "edge_type": _EDGE_CALLS, "field_path": ""}
                    )
                    if source not in visited:
                        visited.add(source)
                        next_frontier.append(source)
            return results

        rows = self._conn.execute(
            """
            SELECT source, target FROM graph_edges
            WHERE edge_type = ? AND (source = ? OR target = ?)
            """,
            (_EDGE_CALLS, node, node),
        ).fetchall()
        for row in rows:
            other = row["target"] if row["source"] == node else row["source"]
            results.append(
                {
                    "from": node,
                    "to": other,
                    "edge_type": _EDGE_CALLS,
                    "field_path": "",
                }
            )
            if other not in visited:
                visited.add(other)
                next_frontier.append(other)
        return results

    def _merge_both_levels(self, down: list[dict], up: list[dict]) -> list[dict]:
        max_len = max(len(down), len(up))
        merged: list[dict] = []
        for index in range(max_len):
            entry: dict = {"level": index + 1, "downstream": [], "upstream": []}
            if index < len(down):
                entry["downstream"] = down[index].get("edges", [])
            if index < len(up):
                entry["upstream"] = up[index].get("edges", [])
            merged.append(entry)
        return merged

    def dependencies_for_object(self, object_name: str, *, limit: int = 100) -> dict:
        resolved = self._resolve_object_name(object_name)
        if not resolved:
            return {"upstream": [], "downstream": []}
        upstream_rows = self._conn.execute(
            """
            SELECT source AS ref_type, field_path, extra_json
            FROM graph_edges
            WHERE target = ? AND edge_type = ?
            ORDER BY field_path
            LIMIT ?
            """,
            (resolved, _EDGE_USED_IN, limit),
        ).fetchall()
        upstream = [
            {
                "ref_type": row["ref_type"],
                "field_path": row["field_path"] or "",
            }
            for row in upstream_rows
        ]
        downstream_rows = self._conn.execute(
            """
            SELECT edge_type, target, field_path
            FROM graph_edges
            WHERE source = ? AND edge_type IN (?, ?, ?)
            LIMIT ?
            """,
            (
                resolved,
                _EDGE_USED_IN,
                _EDGE_MOVEMENTS,
                _EDGE_CONTAINS,
                limit,
            ),
        ).fetchall()
        downstream = [
            {
                "edge_type": row["edge_type"],
                "target": row["target"],
                "field_path": row["field_path"] or "",
            }
            for row in downstream_rows
        ]
        movements = self._conn.execute(
            """
            SELECT target FROM graph_edges
            WHERE source = ? AND edge_type = ?
            """,
            (resolved, _EDGE_MOVEMENTS),
        ).fetchall()
        return {
            "upstream_used_in": upstream,
            "downstream": downstream,
            "register_movements": [row["target"] for row in movements],
        }

    def search_metadata_by_description(
        self,
        query: str,
        *,
        limit: int = 10,
        filter_type: str = "",
        use_fuzzy: bool = False,
    ) -> list[dict]:
        from avs_1c_graph_metadata_mcp.index.fts_query import build_fts_query
        from avs_1c_graph_metadata_mcp.mdo.paths import object_type_matches_filter

        fts_query = build_fts_query(query, use_fuzzy=use_fuzzy)
        hits: list[dict] = []
        if fts_query:
            fetch_limit = max(limit * 20, 100) if filter_type.strip() else limit
            rows = self._conn.execute(
                """
                SELECT m.full_name, m.object_type, m.object_type_plural,
                       m.name, m.synonym, m.comment, m.explanation,
                       bm25(metadata_fts) AS rank
                FROM metadata_fts f
                JOIN metadata_objects m ON m.rowid = f.rowid
                WHERE metadata_fts MATCH ?
                ORDER BY rank
                LIMIT ?
                """,
                (fts_query, fetch_limit),
            ).fetchall()
            for row in rows:
                if filter_type.strip() and not object_type_matches_filter(
                    row["object_type_plural"],
                    row["object_type"],
                    filter_type,
                ):
                    continue
                hits.append(_metadata_search_hit(row))
                if len(hits) >= limit:
                    break

        if not hits:
            hits = self._search_metadata_grep(query, limit=limit, filter_type=filter_type)
        return hits

    def _search_metadata_grep(
        self,
        query: str,
        *,
        limit: int,
        filter_type: str,
    ) -> list[dict]:
        from avs_1c_graph_metadata_mcp.mdo.paths import object_type_matches_filter

        pattern = f"%{query}%"
        rows = self._conn.execute(
            """
            SELECT full_name, object_type, object_type_plural,
                   name, synonym, comment, explanation
            FROM metadata_objects
            WHERE full_name LIKE ? OR name LIKE ? OR synonym LIKE ?
               OR comment LIKE ? OR explanation LIKE ? OR help_text LIKE ?
            LIMIT ?
            """,
            (pattern, pattern, pattern, pattern, pattern, pattern, max(limit * 20, 100)),
        ).fetchall()
        hits: list[dict] = []
        for row in rows:
            if filter_type.strip() and not object_type_matches_filter(
                row["object_type_plural"],
                row["object_type"],
                filter_type,
            ):
                continue
            hits.append(_metadata_search_hit(row, rank=None))
            if len(hits) >= limit:
                break
        return hits

    def search_code(
        self,
        query: str,
        *,
        limit: int = 3,
        filter_type: str = "",
        detail_level: str = "L1",
    ) -> list[dict]:
        from avs_1c_graph_metadata_mcp.bsl.routine_body import (
            extract_routine_body,
            extract_signature,
        )
        from avs_1c_graph_metadata_mcp.index.fts_query import build_fts_query
        from avs_1c_graph_metadata_mcp.mdo.paths import object_type_matches_filter

        level = (detail_level or "L1").upper()
        fts_query = build_fts_query(query)
        results: list[dict] = []

        if fts_query:
            rows = self._conn.execute(
                """
                SELECT r.routine_name, r.kind, r.line, r.export, r.module_path,
                       r.owner_object, bm25(bsl_routines_fts) AS rank
                FROM bsl_routines_fts f
                JOIN bsl_routines r ON r.rowid = f.rowid
                WHERE bsl_routines_fts MATCH ?
                ORDER BY rank
                LIMIT ?
                """,
                (fts_query, max(limit * 10, 50)),
            ).fetchall()
            if not rows:
                rows = self._search_code_module_fts(fts_query, max(limit * 10, 50))

            for row in rows:
                if filter_type.strip() and row["owner_object"]:
                    owner = self._conn.execute(
                        """
                        SELECT object_type, object_type_plural FROM metadata_objects
                        WHERE full_name = ?
                        """,
                        (row["owner_object"],),
                    ).fetchone()
                    if owner and not object_type_matches_filter(
                        owner["object_type_plural"],
                        owner["object_type"],
                        filter_type,
                    ):
                        continue
                results.append(
                    self._format_code_hit(row, level, query, extract_routine_body, extract_signature)
                )
                if len(results) >= limit:
                    return results

        if not results:
            pattern = f"%{query}%"
            rows = self._conn.execute(
                """
                SELECT routine_name, kind, line, export, module_path, owner_object
                FROM bsl_routines
                WHERE routine_name LIKE ? COLLATE NOCASE
                   OR module_path LIKE ?
                LIMIT ?
                """,
                (pattern, pattern, max(limit * 10, 50)),
            ).fetchall()
            for row in rows:
                results.append(
                    self._format_code_hit(row, level, query, extract_routine_body, extract_signature)
                )
                if len(results) >= limit:
                    break
        return results

    def _search_code_module_fts(self, fts_query: str, fetch_limit: int) -> list:
        module_rows = self._conn.execute(
            """
            SELECT m.module_path
            FROM bsl_modules_fts f
            JOIN bsl_modules m ON m.id = f.rowid
            WHERE bsl_modules_fts MATCH ?
            LIMIT ?
            """,
            (fts_query, fetch_limit),
        ).fetchall()
        if not module_rows:
            return []
        paths = [row["module_path"] for row in module_rows]
        placeholders = ",".join("?" * len(paths))
        return self._conn.execute(
            f"""
            SELECT routine_name, kind, line, export, module_path, owner_object, -1 AS rank
            FROM bsl_routines
            WHERE module_path IN ({placeholders})
            ORDER BY line
            LIMIT ?
            """,
            (*paths, fetch_limit),
        ).fetchall()

    def _format_code_hit(
        self,
        row,
        level: str,
        query: str,
        extract_routine_body,
        extract_signature,
    ) -> dict:
        module_path = row["module_path"]
        routine_name = row["routine_name"]
        hit: dict = {
            "routine_name": routine_name,
            "kind": row["kind"],
            "module_path": module_path,
            "owner_object": row["owner_object"] or "",
            "line": row["line"],
            "export": bool(row["export"]),
            "score": float(row["rank"]) if row["rank"] is not None and row["rank"] != -1 else None,
        }
        if level == "L3":
            return hit

        hit["owner_object"] = row["owner_object"] or ""
        if level == "L2":
            return hit

        content_row = self._conn.execute(
            "SELECT content FROM bsl_modules WHERE module_path = ?",
            (module_path,),
        ).fetchone()
        content = content_row["content"] if content_row else ""
        signature = extract_signature(content, routine_name, int(row["line"])) if content else ""
        hit["signature"] = signature

        if level == "L0" and content:
            hit["code"] = extract_routine_body(content, routine_name, int(row["line"]))
            return hit

        if level == "L1":
            node = routine_node_id(module_path, routine_name)
            callees = self._conn.execute(
                """
                SELECT target FROM graph_edges
                WHERE edge_type = ? AND source = ?
                LIMIT 30
                """,
                (_EDGE_CALLS, node),
            ).fetchall()
            hit["callees"] = [row["target"] for row in callees]
            if content and query.lower() in content.lower():
                hit["match_context"] = _extract_snippet(content, query, _CODE_SNIPPET_MAX)
        return hit

    def compare_base_and_extension(
        self,
        object_name: str,
        extension_name: str,
    ) -> dict:
        resolved = self._resolve_object_name(object_name)
        if not resolved:
            return {
                "object_name": object_name,
                "extension_name": extension_name,
                "error": "base object not found",
            }

        base_row = self._conn.execute(
            """
            SELECT * FROM metadata_objects
            WHERE full_name = ? AND (origin = 'base' OR origin IS NULL OR origin = '')
            """,
            (resolved,),
        ).fetchone()
        if not base_row:
            base_row = self._conn.execute(
                "SELECT * FROM metadata_objects WHERE full_name = ?",
                (resolved,),
            ).fetchone()

        ext_row = self._conn.execute(
            """
            SELECT * FROM metadata_objects
            WHERE (base_full_name = ? OR full_name = ?)
              AND origin = 'extension'
              AND (extension_name = ? OR ? = '')
            LIMIT 1
            """,
            (resolved, resolved, extension_name, extension_name),
        ).fetchone()

        if not ext_row:
            ext_row = self._conn.execute(
                """
                SELECT m.* FROM metadata_objects m
                JOIN graph_edges e ON e.source = m.full_name AND e.edge_type = 'EXTENDS'
                WHERE e.target = ?
                LIMIT 1
                """,
                (resolved,),
            ).fetchone()

        if not base_row or not ext_row:
            return {
                "object_name": object_name,
                "resolved": resolved,
                "extension_name": extension_name,
                "error": "base and/or extension object not in index",
                "base_found": bool(base_row),
                "extension_found": bool(ext_row),
                "hint": "Index extension src/ with origin=extension or EXTENDS edges.",
            }

        base_details = json.loads(base_row["details_json"])
        ext_details = json.loads(ext_row["details_json"])
        return {
            "object_name": object_name,
            "resolved": resolved,
            "extension_name": extension_name,
            "base": base_row["full_name"],
            "extension": ext_row["full_name"],
            "diff": _structural_diff(base_details, ext_details),
        }

    def graph_query_neighbors(
        self,
        node: str,
        *,
        direction: str = "out",
        edge_types: list[str] | None = None,
        limit: int = 50,
    ) -> dict:
        resolved = self._resolve_object_name(node) or node.strip()
        if not resolved:
            return {"node": node, "error": "node not found"}

        rel_types = self._normalize_rel_types(edge_types)
        forward = direction.strip().lower() in {"out", "downstream", "forward"}
        edges: list[dict] = []
        for edge_type in rel_types:
            if edge_type == _EDGE_CALLS:
                edges.extend(
                    self._expand_calls(resolved, forward, set(), [])[:limit]
                )
            else:
                edges.extend(
                    self._expand_metadata_edge(
                        resolved, edge_type, forward, set(), []
                    )[:limit]
                )
            if len(edges) >= limit:
                break
        return {
            "node": resolved,
            "direction": "out" if forward else "in",
            "edge_types": sorted(rel_types),
            "edges": edges[:limit],
            "count": min(len(edges), limit),
        }

    def graph_query_incoming_count(self, node: str) -> dict:
        resolved = self._resolve_object_name(node) or node.strip()
        if not resolved:
            return {"node": node, "error": "node not found"}
        rows = self._conn.execute(
            """
            SELECT edge_type, COUNT(*) AS c
            FROM graph_edges WHERE target = ?
            GROUP BY edge_type
            """,
            (resolved,),
        ).fetchall()
        return {
            "node": resolved,
            "incoming_by_type": {row["edge_type"]: int(row["c"]) for row in rows},
            "total": sum(int(row["c"]) for row in rows),
        }

    def graph_query_edge_count_by_type(self, node: str) -> dict:
        resolved = self._resolve_object_name(node) or node.strip()
        if not resolved:
            return {"node": node, "error": "node not found"}
        out_rows = self._conn.execute(
            """
            SELECT edge_type, COUNT(*) AS c FROM graph_edges
            WHERE source = ? GROUP BY edge_type
            """,
            (resolved,),
        ).fetchall()
        in_rows = self._conn.execute(
            """
            SELECT edge_type, COUNT(*) AS c FROM graph_edges
            WHERE target = ? GROUP BY edge_type
            """,
            (resolved,),
        ).fetchall()
        return {
            "node": resolved,
            "outgoing": {row["edge_type"]: int(row["c"]) for row in out_rows},
            "incoming": {row["edge_type"]: int(row["c"]) for row in in_rows},
        }


def _metadata_search_hit(row, *, rank: float | None = "from_row") -> dict:
    score = None
    if rank == "from_row":
        try:
            score = float(row["rank"])
        except (KeyError, TypeError):
            score = None
    elif rank is not None:
        score = rank
    return {
        "full_name": row["full_name"],
        "object_type": row["object_type"],
        "name": row["name"],
        "synonym": row["synonym"] or "",
        "comment": row["comment"] or "",
        "explanation": row["explanation"] or "",
        "score": score,
    }


def _extract_snippet(content: str, query: str, max_len: int) -> str:
    needle = query.strip()
    pos = content.lower().find(needle.lower()) if needle else -1
    if pos < 0:
        return content[:max_len]
    half = max_len // 2
    start = max(0, pos - half)
    end = min(len(content), start + max_len)
    snippet = content[start:end]
    if start > 0:
        snippet = "…" + snippet
    if end < len(content):
        snippet = snippet + "…"
    return snippet


def _structural_diff(base: dict, extension: dict) -> dict:
    def names(items: list, key: str = "name") -> set[str]:
        return {item.get(key, "") for item in items if item.get(key)}

    base_attrs = names(base.get("attributes", []))
    ext_attrs = names(extension.get("attributes", []))
    base_forms = set(base.get("forms", [])) if isinstance(base.get("forms"), list) else set()
    ext_forms = set(extension.get("forms", [])) if isinstance(extension.get("forms"), list) else set()

    return {
        "attributes_added": sorted(ext_attrs - base_attrs),
        "attributes_removed": sorted(base_attrs - ext_attrs),
        "attributes_unchanged": sorted(base_attrs & ext_attrs),
        "forms_added": sorted(ext_forms - base_forms) if ext_forms or base_forms else [],
        "forms_removed": sorted(base_forms - ext_forms) if ext_forms or base_forms else [],
    }
