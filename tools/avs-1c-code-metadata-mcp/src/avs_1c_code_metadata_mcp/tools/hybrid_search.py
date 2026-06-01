"""Merge FTS and vector search scores (TZ §11, v2 hybrid)."""

from __future__ import annotations

from typing import Any

VALID_SEARCH_TYPES = frozenset({"fts_only", "hybrid", "semantic"})


def normalize_search_type(search_type: str | None) -> str:
    st = (search_type or "fts_only").strip().lower()
    if st not in VALID_SEARCH_TYPES:
        return "fts_only"
    return st


def clamp_alpha(alpha: float) -> float:
    if alpha < 0.0:
        return 0.0
    if alpha > 1.0:
        return 1.0
    return alpha


def fts_score_from_rank(rank: float | None, index: int) -> float:
    """Higher is better. BM25 rank from SQLite FTS is lower-is-better."""
    if rank is not None:
        return 1.0 / (1.0 + max(float(rank), 0.0))
    return 1.0 / (1.0 + index)


def merge_metadata_hits(
    fts_hits: list[dict],
    vector_hits: list[dict],
    *,
    alpha: float,
    limit: int,
) -> list[dict]:
    combined: dict[str, dict[str, Any]] = {}

    for i, hit in enumerate(fts_hits):
        key = hit["full_name"]
        fts_s = fts_score_from_rank(hit.get("rank"), i)
        combined[key] = {
            **hit,
            "fts_score": fts_s,
            "vector_score": 0.0,
            "combined_score": (1.0 - alpha) * fts_s,
        }

    for hit in vector_hits:
        key = hit.get("full_name") or hit.get("id", "")
        if not key:
            continue
        vec_s = float(hit.get("vector_score", 0.0))
        if key in combined:
            row = combined[key]
            row["vector_score"] = vec_s
            row["combined_score"] = alpha * vec_s + (1.0 - alpha) * row["fts_score"]
        else:
            combined[key] = {
                "full_name": key,
                "object_type": hit.get("object_type", ""),
                "synonym": hit.get("synonym", ""),
                "name": hit.get("name", ""),
                "mdo_path": hit.get("mdo_path", ""),
                "fts_score": 0.0,
                "vector_score": vec_s,
                "combined_score": alpha * vec_s,
            }

    ordered = sorted(
        combined.values(),
        key=lambda x: float(x.get("combined_score", 0.0)),
        reverse=True,
    )
    return ordered[:limit]


def _code_result_key(hit: dict) -> str:
    mp = hit.get("module_path") or hit.get("path", "")
    routine = hit.get("routine_name", "")
    if routine:
        return f"{mp}:{routine}"
    return mp


def merge_code_hits(
    fts_hits: list[dict],
    vector_hits: list[dict],
    *,
    alpha: float,
    limit: int,
    bsl_store: Any,
    query: str = "",
) -> list[dict]:
    combined: dict[str, dict[str, Any]] = {}

    for i, hit in enumerate(fts_hits):
        key = _code_result_key(hit)
        if not key:
            continue
        fts_s = fts_score_from_rank(hit.get("rank"), i)
        combined[key] = {
            **hit,
            "fts_score": fts_s,
            "vector_score": 0.0,
            "combined_score": (1.0 - alpha) * fts_s,
        }

    for hit in vector_hits:
        key = _code_result_key(hit)
        if not key:
            continue
        vec_s = float(hit.get("vector_score", 0.0))
        if key in combined:
            row = combined[key]
            row["vector_score"] = max(float(row.get("vector_score", 0.0)), vec_s)
            row["combined_score"] = alpha * row["vector_score"] + (1.0 - alpha) * row["fts_score"]
            if hit.get("routine_name") and not row.get("routine_name"):
                row["routine_name"] = hit["routine_name"]
                row["kind"] = hit.get("kind", "")
                row["line"] = hit.get("line", row.get("line"))
        else:
            enriched = _enrich_bsl_hit(bsl_store, hit, query=query)
            enriched["fts_score"] = 0.0
            enriched["vector_score"] = vec_s
            enriched["combined_score"] = alpha * vec_s
            combined[key] = enriched

    ordered = sorted(
        combined.values(),
        key=lambda x: float(x.get("combined_score", 0.0)),
        reverse=True,
    )
    return ordered[:limit]


def _enrich_bsl_hit(bsl_store: Any, hit: dict, *, query: str = "") -> dict:
    """Build codesearch-shaped hit from vector metadata (routine or module)."""
    module_path = hit.get("module_path") or hit.get("rel_path", "")
    routine_name = hit.get("routine_name", "")
    if module_path and routine_name:
        snippet = bsl_store.get_routine_snippet(
            module_path,
            routine_name,
            query,
            max_chars=4000,
        )
        if snippet:
            return snippet
    if module_path:
        snippet = bsl_store.get_module_snippet(module_path, max_chars=4000)
        if snippet:
            return snippet
    return {
        "module_path": module_path,
        "path": module_path,
        "routine_name": routine_name,
        "snippet": "",
    }
