"""get_object_dossier — structural passport from graph index."""

from __future__ import annotations

import json
from pathlib import Path

from avs_1c_graph_metadata_mcp.index.graph_store import GraphStore

_ALL_SECTIONS = (
    "structure",
    "forms",
    "subscriptions",
    "roles",
    "dependencies",
    "code",
    "business_info",
)


def get_object_dossier(
    store: GraphStore,
    source_root: Path,
    object_name: str,
    sections: list[str] | None = None,
) -> str:
    requested = [s.strip().lower() for s in (sections or _ALL_SECTIONS) if s.strip()]
    if not requested:
        requested = list(_ALL_SECTIONS)

    obj = store.get_object(object_name)
    if not obj:
        return json.dumps(
            {
                "object_name": object_name,
                "error": "object not found in index",
                "sections": {},
            },
            ensure_ascii=False,
            indent=2,
        )

    full_name = obj["full_name"]
    result: dict = {"object_name": object_name, "resolved": full_name, "sections": {}}

    if "structure" in requested:
        result["sections"]["structure"] = {
            "attributes": obj.get("attributes", []),
            "dimensions": obj.get("dimensions", []),
            "resources": obj.get("resources", []),
            "tabular_sections": obj.get("tabular_sections", []),
        }

    if "forms" in requested:
        result["sections"]["forms"] = _forms_section(store, full_name, source_root, obj)

    if "subscriptions" in requested:
        result["sections"]["subscriptions"] = _subscriptions_section(store, full_name)

    if "roles" in requested:
        result["sections"]["roles"] = _roles_section(source_root, full_name)

    if "dependencies" in requested:
        result["sections"]["dependencies"] = store.dependencies_for_object(full_name)

    if "code" in requested:
        result["sections"]["code"] = _code_section(store, full_name)

    if "business_info" in requested:
        result["sections"]["business_info"] = {
            "synonym": obj.get("synonym", ""),
            "comment": obj.get("comment", ""),
            "explanation": obj.get("explanation", ""),
            "help_text": obj.get("help_text", ""),
        }

    return json.dumps(result, ensure_ascii=False, indent=2)


def _forms_section(store: GraphStore, full_name: str, source_root: Path, obj: dict) -> list:
    rows = store._conn.execute(
        """
        SELECT target FROM graph_edges
        WHERE edge_type = 'CONTAINS' AND source = ?
        """,
        (full_name,),
    ).fetchall()
    forms = [row["target"].split(".Форма.")[-1] for row in rows if ".Форма." in row["target"]]
    if forms:
        return forms
    mdo_path = obj.get("mdo_path", "")
    if mdo_path:
        from avs_1c_graph_metadata_mcp.mdo.graph_extract import list_forms_for_object

        path = Path(mdo_path) if Path(mdo_path).is_absolute() else source_root / mdo_path
        if path.is_file():
            return list_forms_for_object(path)
    return []


def _subscriptions_section(store: GraphStore, full_name: str) -> list:
    rows = store._conn.execute(
        """
        SELECT source, target, field_path FROM graph_edges
        WHERE edge_type = 'SUBSCRIBES_TO' AND (source = ? OR target = ?)
        """,
        (full_name, full_name),
    ).fetchall()
    return [dict(row) for row in rows]


def _roles_section(source_root: Path, full_name: str) -> list:
    roles_dir = source_root.parent / "Roles"
    if not roles_dir.is_dir():
        roles_dir = source_root / ".." / "Roles"
    return []


def _code_section(store: GraphStore, full_name: str) -> list:
    rows = store._conn.execute(
        """
        SELECT routine_name, kind, line, export, module_path
        FROM bsl_routines WHERE owner_object = ?
        ORDER BY line
        """,
        (full_name,),
    ).fetchall()
    return [
        {
            "name": row["routine_name"],
            "kind": row["kind"],
            "line": row["line"],
            "export": bool(row["export"]),
            "module_path": row["module_path"],
        }
        for row in rows
    ]
