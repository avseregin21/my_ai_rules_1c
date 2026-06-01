"""get_method_call_hierarchy and graph_dependencies (lite)."""

from __future__ import annotations

import json

from avs_1c_code_metadata_mcp.index.bsl_store import BslStore
from avs_1c_code_metadata_mcp.index.graph_store import GraphStore

_V1_LIMITATIONS = [
    "call graph built at index time via regex on Имя( and Модуль.Имя(",
    "callers match by routine name across all modules (no exact module filter)",
    "dynamic calls and Execute/Eval are not resolved",
]


def get_method_call_hierarchy(
    bsl_store: BslStore,
    method_name: str,
    direction: str = "both",
    depth: int = 3,
) -> str:
    name = method_name.strip()
    if not name:
        return json.dumps(
            {"error": "method_name is required", "results": [], "count": 0},
            ensure_ascii=False,
            indent=2,
        )

    direction = (direction or "both").strip().lower()
    depth = max(1, min(10, depth))

    if direction in ("callers", "both"):
        callers = bsl_store.get_call_hierarchy_callers(name, depth=depth)
    else:
        callers = []

    if direction in ("callees", "both"):
        callees = bsl_store.get_call_hierarchy_callees(name, depth=depth)
    else:
        callees = []

    return json.dumps(
        {
            "method_name": name,
            "direction": direction,
            "depth": depth,
            "callers": callers,
            "callees": callees,
            "limitations": _V1_LIMITATIONS,
        },
        ensure_ascii=False,
        indent=2,
    )


def graph_dependencies(
    graph_store: GraphStore,
    object_name: str,
    direction: str = "forward",
    limit: int = 50,
) -> str:
    result = graph_store.graph_dependencies(
        object_name,
        direction=direction,
        limit=limit,
    )
    return json.dumps(result, ensure_ascii=False, indent=2)
