# avs-1c-graph-metadata-mcp — tool catalog

Structural metadata graph (SQLite, no Neo4j/Cypher). Same tool **names** and parameter conventions as `1c-graph-metadata-mcp`.

> Load this file only if the `avs-1c-graph-metadata-mcp` server is available in the current session.

> **Ports (KA2):** `8016` (graph), alongside `avs-1c-code-metadata-mcp` on `8010`.

> **Argument naming — same as comol graph.** `object_name`, `routine_name`, `register_name`, `qualified_name`, `guid`, **`query`** for search tools. No `query_template`, `prompt`, or Cypher.

## Differences from comol `1c-graph-metadata-mcp`

| comol | AVS |
|-------|-----|
| Neo4j + Cypher | SQLite `graph/graph.db` + FTS |
| `execute_metadata_cypher` | `execute_graph_query` (JSON templates; alias name kept) |
| `answer_metadata_question` | Never |
| Vector hybrid (`alpha`, semantic) | Stage 3 (embeddings); stage 2 = FTS / fulltext |

## Tools (stage 1 + 2)

| Tool | Parameters | Notes |
|------|------------|-------|
| **stats** | — | nodes/edges, FTS, manifest |
| **reindex** | `force` | full / git incremental; bumps on `index_version` |
| **get_object_dossier** | `object_name`, `sections?` | + `business_info` (synonym, help) |
| **trace_impact** | `object_name`, `depth`, `direction`, `relationship_types?` | |
| **trace_call_chain** | `routine_name`, `object_name?`, `direction`, `depth` | |
| **find_objects_using_object** | `object_name` | |
| **find_usages_of_object** | `object_name` | |
| **find_register_movement_docs** | `register_name` | |
| **search_metadata** | `query` | JSON only |
| **get_metadata_prompt** | — | Schema + templates |
| **resolve_qualified_name** | `qualified_name` | |
| **find_by_guid** | `guid` | |
| **search_metadata_by_description** | `query`, `top_k=10`, `filter_type?`, `use_fuzzy=false`, `alpha=0.5` | FTS; `alpha` hybrid → stage 3 |
| **search_code** | `query`, `search_type="hybrid"`, `top_k=3`, `filter_type?`, `detail_level="L1"` | fulltext stage 2; L0–L3 |
| **business_search** | `query`, `top_k=10`, `filter_type?`, `include_structure=true` | FTS + dossier sections |
| **compare_base_and_extension** | `object_name`, `extension_name` | When base+extension indexed |
| **execute_graph_query** | `query` | JSON operations (see below) |
| **execute_metadata_cypher** | `query` | Alias → `execute_graph_query` |

### execute_graph_query JSON

```json
{"operation": "neighbors", "node": "Справочник.Номенклатура", "direction": "out", "edge_types": ["USED_IN"], "limit": 50}
{"operation": "incoming_count", "node": "Справочник.Номенклатура"}
{"operation": "edge_count_by_type", "node": "Справочник.Номенклатура"}
```

## Fallback chain

`avs-1c-graph-metadata-mcp` → `avs-1c-code-metadata-mcp` → `grep=true` → Grep.

Full comol catalog: [`1c-graph-metadata-mcp.md`](1c-graph-metadata-mcp.md).
