"""codesearch, search_function, get_module_structure."""

from __future__ import annotations

import json

from avs_1c_code_metadata_mcp.index.bsl_store import BslStore
from avs_1c_code_metadata_mcp.index.vector_store import VectorStore
from avs_1c_code_metadata_mcp.tools.hybrid_search import (
    clamp_alpha,
    merge_code_hits,
    normalize_search_type,
)


def codesearch(
    store: BslStore,
    query: str,
    limit: int = 5,
    grep: bool = False,
    *,
    vector_store: VectorStore | None = None,
    search_type: str = "fts_only",
    alpha: float = 0.5,
) -> str:
    if store.module_count() == 0:
        return json.dumps(
            {
                "error": "BSL index is empty. Call reindex(force=true) first.",
                "count": 0,
            },
            ensure_ascii=False,
            indent=2,
        )

    st = normalize_search_type(search_type)
    a = clamp_alpha(alpha)
    notes: list[str] = []
    effective = st

    fetch_limit = max(limit * 3, limit) if st != "fts_only" else limit
    fts_hits = store.search_code_fts(query, limit=fetch_limit)

    vector_hits: list[dict] = []
    vectors_ok = (
        vector_store is not None
        and vector_store.enabled
        and vector_store.bsl_count() > 0
    )

    if st in {"hybrid", "semantic"}:
        if vectors_ok:
            vector_hits = vector_store.search_bsl(query, limit=fetch_limit)
        else:
            notes.append(
                "Vector search unavailable (embeddings disabled or empty index); using FTS."
            )
            effective = "fts_only"

    if st == "semantic" and vectors_ok:
        hits = []
        for vhit in vector_hits[:limit]:
            mp = vhit.get("module_path", "")
            rn = vhit.get("routine_name", "")
            enriched = None
            if mp and rn:
                enriched = store.get_routine_snippet(mp, rn, query, max_chars=4000)
            elif mp:
                enriched = store.get_module_snippet(mp, max_chars=4000)
            if enriched:
                hits.append({**enriched, "vector_score": vhit.get("vector_score")})
            else:
                hits.append(vhit)
    elif st == "hybrid" and vectors_ok and effective == "hybrid":
        hits = merge_code_hits(
            fts_hits,
            vector_hits,
            alpha=a,
            limit=limit,
            bsl_store=store,
            query=query,
        )
    else:
        hits = fts_hits[:limit]

    if not hits and grep:
        hits = store.search_code_grep(query, limit=limit)
    elif not hits and _should_try_grep(query):
        hits = store.search_code_grep(query, limit=limit)

    payload: dict = {"query": query, "count": len(hits), "results": hits}
    payload["search_type"] = search_type
    payload["effective_search_type"] = effective
    if st in {"hybrid", "semantic"}:
        payload["alpha"] = a
    if notes:
        payload["note"] = " ".join(notes)
    return json.dumps(payload, ensure_ascii=False, indent=2)


def search_function(
    store: BslStore,
    name: str,
    exact: bool = True,
    limit: int = 10,
    grep: bool = False,
) -> str:
    if store.routine_count() == 0:
        return json.dumps(
            {
                "error": "Routine index is empty. Call reindex(force=true) first.",
                "count": 0,
            },
            ensure_ascii=False,
            indent=2,
        )

    hits = store.search_functions(name, exact=exact, limit=limit)
    if not hits and grep:
        hits = store.search_functions(name, exact=False, limit=limit)

    return json.dumps(
        {"name": name, "exact": exact, "count": len(hits), "results": hits},
        ensure_ascii=False,
        indent=2,
    )


def get_module_structure(store: BslStore, module_path: str) -> str:
    structure = store.get_module_structure(module_path)
    if structure is None:
        return json.dumps(
            {
                "error": f"Module not found: {module_path}",
                "hint": "Use tail path like CommonModules/Имя/Module.bsl",
            },
            ensure_ascii=False,
            indent=2,
        )

    return json.dumps(structure, ensure_ascii=False, indent=2)


def _should_try_grep(query: str) -> bool:
    q = query.strip()
    return len(q) >= 3 and ("." in q or "_" in q)
