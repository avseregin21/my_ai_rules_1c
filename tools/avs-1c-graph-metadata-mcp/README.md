# avs-1c-graph-metadata-mcp

MCP-сервер **структурного графа метаданных** по EDT `src/` (SQLite, без Neo4j): impact, dossier, call chain, JSON-шаблоны `search_metadata`.

- ТЗ: [TZ.md](TZ.md)
- Лицензия: [LICENSE](LICENSE) (MIT)
- Контракт tools: `.cursor/skills/mcp-1c-tools/docs/1c-graph-metadata-mcp.md` (параметры те же; Cypher нет)

## Статус

**Этап 1** — структурный граф (dossier, impact, call chain, JSON `search_metadata`).

**Этап 2 (v1.1)** — FTS: `search_metadata_by_description`, `search_code` (fulltext, L0–L3), `business_search`, `compare_base_and_extension`, `execute_graph_query` (+ alias `execute_metadata_cypher`). Embeddings (этап 3) не реализованы.

После обновления до этапа 2: `index_version` в manifest = **2** → нужен `reindex(force=true)` (или автоматически при пустом/устаревшем индексе).

Документация tools: `.cursor/skills/mcp-1c-tools/docs/avs-1c-graph-metadata-mcp.md`.

Параллельно с **avs-1c-code-metadata-mcp** (8010): отдельный контейнер и volume.

## Быстрый старт (KA2)

1. В корневой `mcp.project.env` добавить (см. [examples/mcp.project.env.ka2](examples/mcp.project.env.ka2)):

```env
GRAPH_MCP_PORT=8016
GRAPH_INDEX_VOLUME=avs_mcp_graph_index_ka2
```

2. Из корня репозитория — **один из вариантов**:

```powershell
# Без изменения ExecutionPolicy (рекомендуется)
docker compose -f tools/avs-1c-graph-metadata-mcp/docker-compose.project.yml --env-file mcp.project.env up -d --build
```

```powershell
# Скрипт-обёртка (если политика блокирует .ps1)
powershell -ExecutionPolicy Bypass -File .\tools\avs-1c-graph-metadata-mcp\scripts\up-project.ps1
```

3. В `.cursor/mcp.json` — `avs-1c-graph-metadata-mcp` на `http://localhost:8016/mcp`; отключить comol `1c-graph-metadata-mcp` (8006).

4. `reindex(force=true)` — первая полная индексация KA2 (1–4 ч).

5. После коммитов: `reindex(force=false)` или инкремент при старте контейнера.

## Порты

| Проект | code-metadata | graph-metadata |
|--------|---------------|----------------|
| KA2 | 8010 | **8016** |
| 2 | 8020 | 8026 |
| 3 | 8030 | 8036 |

## Тесты

```powershell
cd tools\avs-1c-graph-metadata-mcp
$env:PYTHONPATH="src"
python -m unittest discover -s tests -v
```

## Локально без Docker

```powershell
cd tools\avs-1c-graph-metadata-mcp
pip install -r requirements.txt
$env:PYTHONPATH="src"
$env:PROJECT_ID="dev"
$env:SOURCE_ROOT="G:\GIT\KA2_ModificationTK\KA2ModificationTK\src"
$env:INDEX_PATH=".\.local-graph-index"
$env:MCP_PORT="8016"
python -m avs_1c_graph_metadata_mcp
```
