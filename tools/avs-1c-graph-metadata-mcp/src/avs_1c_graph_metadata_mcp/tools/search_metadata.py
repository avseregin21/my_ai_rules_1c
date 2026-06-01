"""search_metadata — deterministic JSON templates only."""

from __future__ import annotations

import json

from avs_1c_graph_metadata_mcp.index.graph_store import GraphStore

_OPERATIONS = frozenset(
    {
        "list_attributes",
        "list_tabular_parts",
        "object_structure",
        "list_objects_by_category",
        "list_objects_by_name",
        "list_forms",
        "list_enum_values",
        "list_resources",
        "list_dimensions",
        "get_attribute_type",
        "list_attributes_with_type",
    }
)


def search_metadata(store: GraphStore, query: str) -> str:
    try:
        payload = json.loads(query)
    except json.JSONDecodeError as exc:
        return json.dumps(
            {
                "error": f"query must be valid JSON: {exc}",
                "hint": '{"operation": "list_attributes", "object_name": "Справочник.Имя"}',
            },
            ensure_ascii=False,
            indent=2,
        )

    operation = str(payload.get("operation", "")).strip()
    if operation not in _OPERATIONS:
        return json.dumps(
            {
                "error": f"unknown operation: {operation}",
                "supported_operations": sorted(_OPERATIONS),
            },
            ensure_ascii=False,
            indent=2,
        )

    object_name = str(payload.get("object_name", "")).strip()
    category = str(payload.get("category", payload.get("filter_type", ""))).strip()
    name_fragment = str(payload.get("name", payload.get("name_fragment", ""))).strip()
    type_filter = str(payload.get("type", "")).strip()
    limit = int(payload.get("limit", 50))

    if operation == "list_objects_by_category":
        objects = store.list_objects_by_category(category or object_name, limit=limit)
        return json.dumps({"operation": operation, "results": objects}, ensure_ascii=False, indent=2)

    if operation == "list_objects_by_name":
        objects = store.search_objects_by_name(name_fragment or object_name, limit=limit)
        return json.dumps({"operation": operation, "results": objects}, ensure_ascii=False, indent=2)

    obj = store.get_object(object_name) if object_name else None
    if not obj and operation not in ("list_objects_by_category", "list_objects_by_name"):
        return json.dumps(
            {"operation": operation, "object_name": object_name, "error": "object not found"},
            ensure_ascii=False,
            indent=2,
        )

    assert obj is not None

    if operation == "list_attributes":
        return json.dumps(
            {"operation": operation, "object_name": object_name, "attributes": obj.get("attributes", [])},
            ensure_ascii=False,
            indent=2,
        )

    if operation == "list_tabular_parts":
        return json.dumps(
            {
                "operation": operation,
                "object_name": object_name,
                "tabular_sections": obj.get("tabular_sections", []),
            },
            ensure_ascii=False,
            indent=2,
        )

    if operation == "object_structure":
        return json.dumps(
            {"operation": operation, "object_name": object_name, "structure": obj},
            ensure_ascii=False,
            indent=2,
        )

    if operation == "list_forms":
        rows = store._conn.execute(
            "SELECT target FROM graph_edges WHERE edge_type = 'CONTAINS' AND source = ?",
            (obj["full_name"],),
        ).fetchall()
        forms = [r["target"] for r in rows]
        return json.dumps(
            {"operation": operation, "object_name": object_name, "forms": forms},
            ensure_ascii=False,
            indent=2,
        )

    if operation == "list_enum_values":
        return json.dumps(
            {
                "operation": operation,
                "object_name": object_name,
                "note": "enum values parsed from .mdo when present in index",
                "attributes": obj.get("attributes", []),
            },
            ensure_ascii=False,
            indent=2,
        )

    if operation == "list_resources":
        return json.dumps(
            {"operation": operation, "object_name": object_name, "resources": obj.get("resources", [])},
            ensure_ascii=False,
            indent=2,
        )

    if operation == "list_dimensions":
        return json.dumps(
            {"operation": operation, "object_name": object_name, "dimensions": obj.get("dimensions", [])},
            ensure_ascii=False,
            indent=2,
        )

    if operation == "get_attribute_type":
        attr_name = str(payload.get("attribute_name", "")).strip()
        found = _find_field(obj, attr_name)
        return json.dumps(
            {"operation": operation, "object_name": object_name, "attribute": found},
            ensure_ascii=False,
            indent=2,
        )

    if operation == "list_attributes_with_type":
        type_q = type_filter or str(payload.get("type_name", "")).strip()
        matched = []
        for field in obj.get("attributes", []):
            types = field.get("types", [])
            if any(type_q in t for t in types):
                matched.append(field)
        for section in obj.get("tabular_sections", []):
            for field in section.get("attributes", []):
                types = field.get("types", [])
                if any(type_q in t for t in types):
                    matched.append({**field, "tabular_section": section.get("name")})
        return json.dumps(
            {"operation": operation, "type": type_q, "attributes": matched},
            ensure_ascii=False,
            indent=2,
        )

    return json.dumps({"error": "unhandled operation"}, ensure_ascii=False, indent=2)


def _find_field(obj: dict, attr_name: str) -> dict | None:
    for field in obj.get("attributes", []):
        if field.get("name") == attr_name:
            return field
    for section in obj.get("tabular_sections", []):
        for field in section.get("attributes", []):
            if field.get("name") == attr_name:
                return {**field, "tabular_section": section.get("name")}
    for field in obj.get("dimensions", []):
        if field.get("name") == attr_name:
            return field
    for field in obj.get("resources", []):
        if field.get("name") == attr_name:
            return field
    return None
