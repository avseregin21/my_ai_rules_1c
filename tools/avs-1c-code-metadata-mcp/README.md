# avs-1c-code-metadata-mcp

MCP-сервер для поиска по метаданным и BSL в **EDT `src/`** (FTS + опционально hybrid embeddings, v2).

- ТЗ: [TZ.md](TZ.md)
- Лицензия: [LICENSE](LICENSE) (MIT)
- Контракт tools для агентов: [`.cursor/skills/mcp-1c-tools/docs/avs-1c-code-metadata-mcp.md`](../../.cursor/skills/mcp-1c-tools/docs/avs-1c-code-metadata-mcp.md)

## Статус

| Этап | Состояние |
|------|-----------|
| 0–5 (v1) | Каркас, FTS, call graph, git-инкремент, multi-project |
| **v2 embeddings** | Chroma + OpenAI-compatible API, `search_type` / `alpha` на `metadatasearch` и `codesearch` |
| **v2.1 (variant C)** | BSL: **одна процедура/функция = один вектор**; метаданные: один объект `.mdo` |

## Решения v2 (зафиксировано)

| Вопрос | Решение |
|--------|---------|
| Хранилище векторов | **Chroma** persistent в `INDEX_PATH/vectors/chroma/` (cosine) |
| Единица эмбеддинга | **Метаданные:** один объект `.mdo`. **BSL:** одна `Процедура`/`Функция` (тело до ~12k символов) |
| FTS по коду | по-прежнему **весь модуль** (до 5 МБ) |
| Поведение по умолчанию | `search_type=fts_only` — совместимость с v1 без новых параметров |
| `index_version` | **3** — смена схемы векторов → полный reindex при обновлении |

## Embeddings (LM Studio / OpenAI API)

В `mcp.project.env` или `docker-compose` (опционально):

```env
OPENAI_API_BASE=http://host.docker.internal:1234/v1
OPENAI_API_KEY=lm-studio
OPENAI_MODEL=text-embedding-nomic-embed-text-v1.5
```

Без этих переменных: `embeddings: disabled`, поиск только FTS/grep.

`reindex(force=true)` выполняет **две фазы**: (1) SQLite FTS + граф, (2) векторы.  
`reindex(force=false)` обновляет vectors только для изменённых/удалённых `.mdo` / `.bsl` (после git diff).

При `index_version` в manifest &lt; текущей (сейчас **2**) — автоматический полный reindex при следующем `reindex(force=false)` или старте (если индекс не пуст).

**Оценка времени (KA2):** полный FTS ~2–4 ч; векторная фаза **+3–8 ч** (API, rate limits). Запускайте `reindex` в фоне (`docker logs -f`), не полагайтесь на короткий MCP timeout.

## Быстрый старт (KA2)

1. Скопировать `examples/mcp.project.env.ka2` → `mcp.project.env` в корень `KA2_ModificationTK`.
2. Из корня репозитория:

```powershell
.\tools\avs-1c-code-metadata-mcp\scripts\up-project.ps1
```

3. В `.cursor/mcp.json`:

```json
"avs-1c-code-metadata-mcp": {
  "url": "http://localhost:8010/mcp",
  "connection_id": "avs_code_metadata_ka2",
  "description": "AVS: EDT src/ metadata & BSL (FTS + optional hybrid v2)"
}
```

4. `stats` — проверить `index_version`, `embeddings`, `vector_count`.
5. Первый раз: `reindex(force=true)`.
6. Гибридный поиск: `metadatasearch` / `codesearch` с `search_type="hybrid"`, `alpha=0.5`.

## Тесты

```powershell
cd tools\avs-1c-code-metadata-mcp
docker build -t avs-1c-code-metadata-mcp:local .
docker run --rm avs-1c-code-metadata-mcp:local python -m unittest discover -s tests -v
```

Локально (Python 3.12):

```powershell
pip install -r requirements.txt
$env:PYTHONPATH="src"
python -m unittest discover -s tests -v
```

## Локально без Docker

```powershell
cd tools\avs-1c-code-metadata-mcp
pip install -r requirements.txt
$env:PYTHONPATH="src"
$env:PROJECT_ID="dev"
$env:SOURCE_ROOT="G:\GIT\KA2_ModificationTK\KA2ModificationTK\src"
$env:INDEX_PATH=".\.local-index"
$env:MCP_PORT="8010"
python -m avs_1c_code_metadata_mcp
```

## Порты

8010, 8020, 8030 — по одному на проект (см. TZ §5.2).
