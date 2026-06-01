"""Stage 2 tools: FTS metadata/code search, business_search, compare, graph query."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from avs_1c_graph_metadata_mcp.index.graph_store import GraphStore, routine_node_id
from avs_1c_graph_metadata_mcp.tools.dossier import get_object_dossier

if TYPE_CHECKING:
    from pathlib import Path

_VALID_DETAIL_LEVELS = frozenset({"L0", "L1", "L2", "L3"})
_VALID_SEARCH_TYPES = frozenset({"fulltext", "semantic", "hybrid"})


def search_metadata_by_description(
    store: GraphStore,
    query: str,
    *,
    top_k: int = 10,
    filter_type: str | None = None,
    project_name: str | None = None,
    use_fuzzy: bool = False,
    alpha: float = 0.5,
) -> str:
    _ = project_name
    if alpha > 0 and alpha < 1.0:
        note = (
            "Hybrid vector search (alpha) requires embeddings (stage 3); "
            "using fulltext only."
        )
    elif alpha >= 1.0:
        return json.dumps(
            {
                "error": "Vector-only search (alpha=1.0) requires embeddings (stage 3).",
                "query": query,
                "results": [],
            },
            ensure_ascii=False,
            indent=2,
        )
    else:
        note = None

    hits = store.search_metadata_by_description(
        query,
        limit=top_k,
        filter_type=filter_type or "",
        use_fuzzy=use_fuzzy,
    )
    payload: dict = {
        "query": query,
        "top_k": top_k,
        "filter_type": filter_type,
        "use_fuzzy": use_fuzzy,
        "alpha": alpha,
        "search_mode": "fulltext",
        "count": len(hits),
        "results": hits,
    }
    if note:
        payload["note"] = note
    return json.dumps(payload, ensure_ascii=False, indent=2)


def search_code(
    store: GraphStore,
    query: str,
    *,
    search_type: str = "hybrid",
    top_k: int = 3,
    filter_type: str | None = None,
    project_name: str | None = None,
    detail_level: str = "L1",
) -> str:
    _ = project_name
    st = (search_type or "hybrid").strip().lower()
    if st not in _VALID_SEARCH_TYPES:
        st = "fulltext"
    level = (detail_level or "L1").strip().upper()
    if level not in _VALID_DETAIL_LEVELS:
        level = "L1"

    notes: list[str] = []
    if st in {"semantic", "hybrid"}:
        notes.append(
            "semantic/hybrid vector search requires embeddings (stage 3); using fulltext."
        )
        st = "fulltext"

    fetch_k = top_k * 2 if st == "hybrid" else top_k
    hits = store.search_code(
        query,
        limit=fetch_k,
        filter_type=filter_type or "",
        detail_level=level,
    )
    if len(hits) > top_k:
        hits = hits[:top_k]

    return json.dumps(
        {
            "query": query,
            "search_type": search_type,
            "effective_search_type": st,
            "detail_level": level,
            "top_k": top_k,
            "filter_type": filter_type,
            "count": len(hits),
            "results": hits,
            "notes": notes or None,
        },
        ensure_ascii=False,
        indent=2,
    )


def business_search(
    store: GraphStore,
    source_root: Path,
    query: str,
    *,
    top_k: int = 10,
    filter_type: str | None = None,
    include_structure: bool = True,
    project_name: str | None = None,
    alpha: float = 0.5,
) -> str:
    _ = project_name
    raw = search_metadata_by_description(
        store,
        query,
        top_k=top_k,
        filter_type=filter_type,
        use_fuzzy=True,
        alpha=alpha,
    )
    data = json.loads(raw)
    results = data.get("results", [])

    if include_structure:
        for hit in results:
            full_name = hit.get("full_name", "")
            if not full_name:
                continue
            dossier_raw = get_object_dossier(
                store,
                source_root,
                full_name,
                sections=["structure", "forms", "dependencies"],
            )
            dossier = json.loads(dossier_raw)
            hit["structure"] = dossier.get("sections", {})

    return json.dumps(
        {
            "query": query,
            "top_k": top_k,
            "filter_type": filter_type,
            "include_structure": include_structure,
            "search_mode": "fulltext",
            "count": len(results),
            "results": results,
            "note": data.get("note"),
        },
        ensure_ascii=False,
        indent=2,
    )


def compare_base_and_extension(
    store: GraphStore,
    object_name: str,
    extension_name: str,
) -> str:
    diff = store.compare_base_and_extension(object_name, extension_name)
    return json.dumps(diff, ensure_ascii=False, indent=2)


def execute_graph_query(store: GraphStore, query: str) -> str:
    """
    Safe parameterized graph queries (JSON in query).
    Aliased as execute_metadata_cypher for MCP compatibility.
    """
    text = (query or "").strip()
    if not text:
        return json.dumps({"error": "empty query"}, ensure_ascii=False, indent=2)

    try:
        spec = json.loads(text)
    except json.JSONDecodeError as exc:
        return json.dumps(
            {
                "error": f"query must be JSON, not Cypher: {exc}",
                "hint": "Use get_metadata_prompt for templates.",
            },
            ensure_ascii=False,
            indent=2,
        )

    if not isinstance(spec, dict):
        return json.dumps(
            {"error": "query JSON must be an object"},
            ensure_ascii=False,
            indent=2,
        )

    operation = str(spec.get("operation", "")).strip().lower()
    if operation == "neighbors":
        result = store.graph_query_neighbors(
            str(spec.get("node", "")),
            direction=str(spec.get("direction", "out")),
            edge_types=spec.get("edge_types"),
            limit=int(spec.get("limit", 50)),
        )
    elif operation == "incoming_count":
        result = store.graph_query_incoming_count(str(spec.get("node", "")))
    elif operation == "edge_count_by_type":
        result = store.graph_query_edge_count_by_type(str(spec.get("node", "")))
    else:
        return json.dumps(
            {
                "error": f"unknown operation: {operation}",
                "supported_operations": [
                    "neighbors",
                    "incoming_count",
                    "edge_count_by_type",
                ],
            },
            ensure_ascii=False,
            indent=2,
        )

    return json.dumps(
        {"operation": operation, "result": result},
        ensure_ascii=False,
        indent=2,
    )
