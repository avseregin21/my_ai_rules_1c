"""get_metadata_prompt — SQLite graph schema and JSON templates (no Cypher)."""

from __future__ import annotations

import json

_PROMPT = """
# avs-1c-graph-metadata-mcp — graph index (SQLite)

**Cypher / Neo4j are NOT supported.** Use JSON templates in `search_metadata` (`query` parameter).

## Tables (graph.db)

- `metadata_objects` — full_name, object_type, uuid, details_json
- `graph_edges` — edge_type, source, target, field_path
- `bsl_routines` — module_path, routine_name, owner_object

## Edge types

| Type | Direction | Meaning |
|------|-----------|---------|
| USED_IN | source=referenced type, target=owner object | Type used in attribute/dimension |
| DO_MOVEMENTS_IN | source=document, target=register | Document posts to register |
| CALLS | source=module#routine, target=callee | BSL call (regex v1) |
| CONTAINS | source=object, target=form node | Object has form |
| SUBSCRIBES_TO | source=subscription, target=object | Event subscription |

## Tools for graph traversal

- `trace_impact` — BFS on USED_IN / DO_MOVEMENTS_IN / CALLS
- `trace_call_chain` — BFS on CALLS (`routine_name`, optional `object_name`)
- `find_objects_using_object`, `find_usages_of_object`, `find_register_movement_docs`
- `get_object_dossier` — aggregated sections

## search_metadata JSON operations

```json
{"operation": "list_attributes", "object_name": "Справочник.Контрагенты"}
{"operation": "list_tabular_parts", "object_name": "Документ.РеализацияТоваровУслуг"}
{"operation": "object_structure", "object_name": "Справочник.Номенклатура"}
{"operation": "list_objects_by_category", "category": "Справочники"}
{"operation": "list_objects_by_name", "name_fragment": "Номенкл"}
{"operation": "list_forms", "object_name": "Документ.РеализацияТоваровУслуг"}
{"operation": "list_resources", "object_name": "РегистрНакопления.ТоварыНаСкладах"}
{"operation": "list_dimensions", "object_name": "РегистрНакопления.ТоварыНаСкладах"}
{"operation": "get_attribute_type", "object_name": "...", "attribute_name": "..."}
{"operation": "list_attributes_with_type", "object_name": "...", "type": "CatalogRef.Номенклатура"}
```

Pass the JSON object as a **string** in the `query` parameter.

## Stage 2 — FTS search (no Cypher)

- `search_metadata_by_description` — FTS on synonym, comment, explanation, help
- `search_code` — fulltext on BSL (`detail_level` L0–L3); semantic/hybrid need stage 3
- `business_search` — FTS + optional structure from dossier
- `execute_graph_query` (alias `execute_metadata_cypher`) — JSON templates only:

```json
{"operation": "neighbors", "node": "Справочник.Номенклатура", "direction": "out", "edge_types": ["USED_IN"]}
{"operation": "incoming_count", "node": "Справочник.Номенклатура"}
{"operation": "edge_count_by_type", "node": "Справочник.Номенклатура"}
```
"""


def get_metadata_prompt() -> str:
    return json.dumps(
        {
            "engine": "sqlite",
            "cypher_supported": False,
            "prompt": _PROMPT.strip(),
            "search_metadata_operations": sorted(
                [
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
                ]
            ),
        },
        ensure_ascii=False,
        indent=2,
    )
