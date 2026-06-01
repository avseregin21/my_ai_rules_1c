# avs-1c-code-metadata-mcp — tool catalog

Drop-in replacement for `1c-code-metadata-mcp` (comol) over EDT `src/`. **v2** adds optional hybrid/semantic search via Chroma + OpenAI-compatible embeddings (LM Studio).

> Load this file only if the `avs-1c-code-metadata-mcp` server is actually available in the current session.

> **Argument naming** — same as [`1c-code-metadata-mcp.md`](1c-code-metadata-mcp.md): `object_name` on `get_metadata_details` / `graph_dependencies`; `name` on `search_function`; `module_path` on `get_module_structure`; `method_name` on `get_method_call_hierarchy`; search text in **`query`** on `metadatasearch` / `codesearch`.

## v2-only parameters (`metadatasearch`, `codesearch`)

| Parameter | Default | Values | Purpose |
|-----------|---------|--------|---------|
| `search_type` | `fts_only` | `fts_only`, `hybrid`, `semantic` | `fts_only` = v1 behaviour; `hybrid` = weighted FTS + vectors (`alpha`); `semantic` = vectors only |
| `alpha` | `0.5` | `0.0` … `1.0` | Vector weight in `hybrid` (1.0 = vectors only) |

If embeddings are disabled or the vector index is empty, `hybrid` / `semantic` fall back to FTS with a `note` in the JSON response.

## `grep=true` retry rule

Same as comol — see [`1c-code-metadata-mcp.md`](1c-code-metadata-mcp.md).

## Metadata search

| Tool | Parameters | Purpose |
|------|------------|---------|
| **metadatasearch** | `query`, `limit=5`, `object_type=""`, `names_only=false`, `grep=false`, `search_type="fts_only"`, `alpha=0.5` | FTS and/or semantic search over `.mdo` index |
| **get_metadata_details** | `object_name` | Full structure from index |

## Code search & navigation

| Tool | Parameters | Purpose |
|------|------------|---------|
| **codesearch** | `query`, `limit=5`, `grep=false`, `search_type="fts_only"`, `alpha=0.5` | FTS over whole modules; vectors — **one embedding per procedure/function** |
| **search_function** | `name`, `exact=true`, `limit=10`, `grep=false` | Structural routine index |
| **get_module_structure** | `module_path` | Procedures, functions, regions |
| **get_method_call_hierarchy** | `method_name`, `direction="both"`, `depth=3` | Regex call graph |
| **graph_dependencies** | `object_name`, `direction="forward"`, `limit=50` | Type refs from `.mdo` (lite) |

## Administration

| Tool | Parameters | Purpose |
|------|------------|---------|
| **reindex** | `force=false` | `force=true`: full FTS + vectors; `force=false`: git incremental for both |
| **stats** | — | Includes `embeddings`, `embedding_model`, `vector_count`, `index_version` |

## Embeddings environment

| Variable | Required | Notes |
|----------|----------|-------|
| `OPENAI_API_BASE` | For vectors | e.g. `http://host.docker.internal:1234/v1` (LM Studio) |
| `OPENAI_API_KEY` | For vectors | Any non-empty string if the server ignores it |
| `OPENAI_MODEL` | For vectors | Embedding model id exposed by the API |

Vector storage: `INDEX_PATH/vectors/chroma/` (Chroma persistent, cosine).

Not in v1/v2 scope: `helpsearch`, `search_forms`, `inspect_form_layout`, `bsl_scope_members`, `get_xsd_schema`, `verify_xml`.
