"""metadatasearch and get_metadata_details tool logic."""

from __future__ import annotations

import json
from pathlib import Path

from avs_1c_code_metadata_mcp.index.store import MetadataStore
from avs_1c_code_metadata_mcp.index.vector_store import VectorStore
from avs_1c_code_metadata_mcp.tools.hybrid_search import (
    clamp_alpha,
    merge_metadata_hits,
    normalize_search_type,
)


def metadatasearch(
    store: MetadataStore,
    query: str,
    limit: int = 5,
    object_type: str = "",
    names_only: bool = False,
    grep: bool = False,
    *,
    vector_store: VectorStore | None = None,
    search_type: str = "fts_only",
    alpha: float = 0.5,
) -> str:
    if store.object_count() == 0:
        return json.dumps(
            {
                "error": "Index is empty. Call reindex(force=true) first.",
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
    fts_hits = store.search_fts(query, limit=fetch_limit, object_type=object_type)

    vector_hits: list[dict] = []
    vectors_ok = (
        vector_store is not None
        and vector_store.enabled
        and vector_store.metadata_count() > 0
    )

    if st in {"hybrid", "semantic"}:
        if vectors_ok:
            vector_hits = vector_store.search_metadata(query, limit=fetch_limit)
        else:
            notes.append(
                "Vector search unavailable (embeddings disabled or empty index); using FTS."
            )
            effective = "fts_only"

    if st == "semantic" and vectors_ok:
        hits = []
        for vhit in vector_hits[:limit]:
            fn = vhit.get("full_name", "")
            details = store.get_by_full_name(fn) if fn else None
            if details:
                hits.append(
                    {
                        "full_name": details.get("full_name", fn),
                        "object_type": details.get("object_type", vhit.get("object_type", "")),
                        "name": details.get("name", ""),
                        "synonym": details.get("synonym", ""),
                        "mdo_path": details.get("mdo_path", vhit.get("mdo_path", "")),
                        "vector_score": vhit.get("vector_score"),
                    }
                )
            else:
                hits.append(vhit)
    elif st == "hybrid" and vectors_ok and effective == "hybrid":
        hits = merge_metadata_hits(fts_hits, vector_hits, alpha=a, limit=limit)
    else:
        hits = fts_hits[:limit]

    if not hits and grep:
        hits = store.search_grep(query, limit=limit, object_type=object_type)
    elif not hits and _should_try_grep(query):
        hits = store.search_grep(query, limit=limit, object_type=object_type)

    payload = format_metadata_search(hits, names_only=names_only, query=query)
    payload["search_type"] = search_type
    payload["effective_search_type"] = effective
    if st in {"hybrid", "semantic"}:
        payload["alpha"] = a
    if notes:
        payload["note"] = " ".join(notes)
    return json.dumps(payload, ensure_ascii=False, indent=2)


def get_metadata_details(store: MetadataStore, _source_root: Path, object_name: str) -> str:
    resolved = store.resolve_object_name(object_name)
    if not resolved:
        return json.dumps(
            {
                "error": f"Object not found: {object_name}",
                "hint": "Use metadatasearch to find the qualified name (e.g. Документ.Имя).",
            },
            ensure_ascii=False,
            indent=2,
        )

    details = store.get_by_full_name(resolved)
    if details is None:
        return json.dumps(
            {"error": f"No details in index for: {resolved}"},
            ensure_ascii=False,
            indent=2,
        )

    return json.dumps(
        format_metadata_details(details),
        ensure_ascii=False,
        indent=2,
    )


def format_metadata_search(
    hits: list[dict],
    *,
    names_only: bool,
    query: str,
) -> dict:
    if names_only:
        return {
            "query": query,
            "count": len(hits),
            "results": [
                {
                    "full_path": h["full_name"],
                    "object_type": h["object_type"],
                    "synonym": h.get("synonym", ""),
                }
                for h in hits
            ],
        }

    return {
        "query": query,
        "count": len(hits),
        "results": [
            {
                "full_name": h["full_name"],
                "object_type": h["object_type"],
                "name": h["name"],
                "synonym": h.get("synonym", ""),
                "mdo_path": h.get("mdo_path", ""),
            }
            for h in hits
        ],
    }


def format_metadata_details(details: dict) -> dict:
    return {
        "object": details.get("full_name", ""),
        "name": details.get("name", ""),
        "type": details.get("object_type", ""),
        "synonym": details.get("synonym", ""),
        "comment": details.get("comment", ""),
        "explanation": details.get("explanation", ""),
        "mdo_path": details.get("mdo_path", ""),
        "attributes": details.get("attributes", []),
        "dimensions": details.get("dimensions", []),
        "resources": details.get("resources", []),
        "tabular_sections": details.get("tabular_sections", []),
    }


def _should_try_grep(query: str) -> bool:
    """Qualified 1C names with a dot — substring match is more reliable."""
    q = query.strip()
    return "." in q and " " not in q
