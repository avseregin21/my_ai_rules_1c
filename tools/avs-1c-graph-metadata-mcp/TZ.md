# ТЗ: MCP-сервер `avs-1c-graph-metadata-mcp`

**Версия ТЗ:** 1.0  
**Дата:** 2026-05-26  
**Статус:** черновик для утверждения заказчиком  

---

## 1. Цели и границы

### 1.1. Цель

Разработать MCP-сервер **`avs-1c-graph-metadata-mcp`** — замену **`comol/1c_graph_metadata_mcp`** (`1c-graph-metadata-mcp`) для работы агента Cursor с конфигурациями 1С по **исходникам EDT** (`src/`), с **локальным графовым индексом** (без Neo4j), **рекурсивным анализом связей и влияния** и **инкрементальной переиндексацией по Git**.

Целевой паритет: **максимально тот же контракт tools и параметров**, что у `1c-graph-metadata-mcp` (см. `.cursor/skills/mcp-1c-tools/docs/1c-graph-metadata-mcp.md`), с явно задокументированными отличиями (нет Neo4j/Cypher, нет LLM-tools).

**Связь с `avs-1c-code-metadata-mcp`:** серверы **раздельные** (отдельный Docker-контейнер, отдельный volume индекса). Допускается переиспользование Python-модулей парсинга `.mdo`/`.bsl` (общий пакет или копия) — не блокирует v1.

### 1.2. Этапы реализации (высокий уровень)

| Этап | Содержание | Результат |
|------|------------|-----------|
| **1 — Структурный граф (v1)** | Индекс рёбер из `src/`, детерминированные tools (dossier, impact, call chain, find_*, JSON-шаблоны `search_metadata`), git-инкремент, multi-project Docker | Замена comol graph для рефакторинга и навигации по связям |
| **2 — Семантика и расширения (v1.1)** | FTS/hybrid-поиск по описаниям, `search_code` с `detail_level`, `business_search`, `compare_base_and_extension`, опционально ограниченный `execute_metadata_cypher` → **`execute_graph_query`** (без Cypher) | Паритет с «поисковой» частью comol graph |
| **3 — Embeddings (фаза 2, опционально)** | Векторный индекс, `alpha` в `search_metadata_by_description` / `business_search` | Как comol + LM Studio; **не блокирует этапы 1–2** |

Детализация подэтапов — §14.

### 1.3. Не входит в scope

| Исключено | Примечание |
|-----------|------------|
| Neo4j, Cypher «как в comol» | Граф в **SQLite** (узлы/рёбра); произвольный Cypher **не поддерживается** |
| `answer_metadata_question` | Требует LLM; **вне scope** (агент использует `1c-code-check-mcp` / чат) |
| `PATH_METADATA` / отчёт по конфигурации | Только **`src/`** (как у avs code-metadata) |
| `1c-code-metadata-mcp` (comol) | Не заменяем; параллельно **avs-1c-code-metadata-mcp** |
| Embeddings | Этап 3 (фаза 2) |
| Исправительные документы, сторно, двухходовое проведение | — |
| Изменение `USER-RULES.md` / `AGENTS.md` | Отдельная задача после пилота |

### 1.4. Целевой пользователь

Разработчик 1С: **EDT + Git**, несколько конфигураций на одном ПК, Cursor + `1c-rules` / `mcp-1c-tools`. На одном проекте одновременно могут работать **avs code-metadata (8010)** и **avs graph-metadata (8016)**.

---

## 2. Совместимость с экосистемой Cursor / ai_rules

### 2.1. Идентификатор MCP

| Параметр | Значение |
|----------|----------|
| **Server id** (ключ в `.cursor/mcp.json`) | `avs-1c-graph-metadata-mcp` |
| **Docker image name** | `avs-1c-graph-metadata-mcp:local` |
| **HTTP endpoint** | `http://localhost:<GRAPH_MCP_PORT>/mcp` (streamable-http) |

### 2.2. Имена tools (контракт — как у `1c-graph-metadata-mcp`)

Имена и **параметры** — по `.cursor/skills/mcp-1c-tools/docs/1c-graph-metadata-mcp.md`. Обязательные имена параметров: `object_name`, `routine_name`, `register_name`, `qualified_name`, `guid`, **`query`** (не `query_template`, не `prompt`).

| Tool | Этап 1 | Этап 2 | Примечание |
|------|--------|--------|------------|
| `get_object_dossier` | да | — | Секции `sections` как у comol |
| `trace_impact` | да | — | `USED_IN`, `DO_MOVEMENTS_IN`, `CALLS`; depth 1–5 / 1–10 |
| `trace_call_chain` | да | — | `callers` / `callees` |
| `find_objects_using_object` | да | — | |
| `find_usages_of_object` | да | — | |
| `find_register_movement_docs` | да | — | Из `.mdo` регистраторов / движений |
| `search_metadata` | да (JSON) | — | Только **детерминированные** JSON-шаблоны; NL→Cypher **нет** |
| `get_metadata_prompt` | да | — | Схема графа SQLite + список шаблонов (не Neo4j) |
| `resolve_qualified_name` | да | — | |
| `find_by_guid` | да | — | UUID из `.mdo` |
| `reindex` | да | — | `force=true` — полный; `force=false` — инкремент |
| `stats` | да | — | |
| `search_metadata_by_description` | — | да | FTS; hybrid с vectors — этап 3 |
| `search_code` | — | да | `fulltext` в v1.1; `semantic`/`hybrid` — этап 3 |
| `business_search` | — | да | FTS; vectors — этап 3 |
| `compare_base_and_extension` | — | да* | *Если в репозитории индексируются base + extension `src/` |
| `execute_metadata_cypher` | — | частично | **`execute_graph_query`**: безопасные шаблоны; alias tool name см. §7.15 |
| `answer_metadata_question` | **нет** | **нет** | Исключено §1.3 |

Документация для агентов: `.cursor/skills/mcp-1c-tools/docs/avs-1c-graph-metadata-mcp.md` — после этапа 1.

### 2.3. Fallback в ai_rules

Цепочка: **`avs-1c-graph-metadata-mcp`** → **`avs-1c-code-metadata-mcp`** → `grep=true` → Grep.

При отсутствии avs-graph — comol `1c-graph-metadata-mcp` (8006), если поднят.

---

## 3. Источник данных

### 3.1. Основной источник — EDT `src/`

| Параметр | Значение |
|----------|----------|
| `SOURCE_ROOT` | Абсолютный путь к `src/` (read-only в контейнере) |
| Пример (KA2) | `G:/GIT/KA2_ModificationTK/KA2ModificationTK/src` |

**Обоснование:** синхронизация с Git → инкремент по `git diff`. Каталоги ручной выгрузки (**OneAPAFiles**) и текстовый **отчёт по конфигурации** в v1 **не поддерживаются**.

### 3.2. Поддерживаемые файлы (минимум этапа 1)

| Тип | Назначение в графе |
|-----|-------------------|
| `*.mdo` | Узлы объектов, реквизиты, ТЧ, измерения, ресурсы, типы → рёбра **USED_IN** |
| `*.bsl` | Рёбра **CALLS** (парсер v1: улучшенный regex; v1.1+: AST при необходимости) |
| Подсистемы / регистраторы в `.mdo` | **DO_MOVEMENTS_IN** (документ → регистр) |
| `EventSubscriptions`, `ScheduledJobs` в `src/` | Рёбра **SUBSCRIBES_TO** / **INVOKES** (этап 1 — базовый охват) |
| `Form.xml`, роли | Узлы/рёбра для секций dossier `forms`, `roles` |

### 3.3. Расширения конфигурации (CFE)

Если в `SOURCE_ROOT` присутствует дерево расширения (или отдельный `EXTENSION_SOURCE_ROOT` в env — v1.1), индексируется в **том же графе** с меткой `origin=extension|base` для `compare_base_and_extension`.

---

## 4. Архитектура

### 4.1. Компоненты

```text
┌─────────────────────────────────────────────────────────┐
│  Cursor  →  http://localhost:8016/mcp  (пример KA2)     │
└───────────────────────────┬─────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────┐
│  avs-1c-graph-metadata-mcp (Python, MCP HTTP)           │
│  ├─ handlers: trace_impact, get_object_dossier, …       │
│  ├─ GraphStore (SQLite: nodes, edges, индексы)          │
│  ├─ MetadataFTS (SQLite FTS5) — этап 2                  │
│  ├─ Manifest (commit SHA, index_version)              │
│  └─ (этап 3) VectorStore → /index/vectors/              │
└───────────────────────────┬─────────────────────────────┘
                            │ read-only
┌───────────────────────────▼─────────────────────────────┐
│  SOURCE_ROOT  →  …/src/                                   │
│  GIT_REPO_ROOT → …/  (для git diff)                      │
└───────────────────────────────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────┐
│  GRAPH_INDEX_VOLUME  →  /data/index/                     │
│    manifest.json                                         │
│    graph/graph.db                                          │
│    fts/          ← этап 2                                  │
│    vectors/      ← этап 3                                  │
└───────────────────────────────────────────────────────────┘
```

**Neo4j не используется.** Обход графа — SQL + BFS/DFS в Python.

### 4.2. Расположение кода

| Путь | Назначение |
|------|------------|
| `tools/avs-1c-graph-metadata-mcp/` | Исходники, Dockerfile, compose, **это ТЗ** |
| `tools/avs-1c-code-metadata-mcp/` | Соседний MCP; общие парсеры — по решению реализации |

### 4.3. Модель графа (этап 1)

**Узлы (`nodes`):** объект метаданных, реквизит/измерение/ресурс (qualified path), процедура/функция (module + name), форма, подписка, регистр.

**Рёбра (`edges`):**

| Тип | Смысл | Источник |
|-----|--------|----------|
| `USED_IN` | Тип T используется в поле объекта O | `.mdo` |
| `DO_MOVEMENTS_IN` | Документ D движет регистр R | `.mdo` регистраторы / движения |
| `CALLS` | Процедура A вызывает B | `.bsl` |
| `CONTAINS` | Объект содержит форму / ТЧ | `.mdo`, `Forms/` |
| `SUBSCRIBES_TO` | Подписка на объект/событие | `EventSubscriptions` |
| `EXTENDS` | Расширение заимствует объект base | CFE metadata |

### 4.4. Задел под embeddings (этап 3)

Как в `avs-1c-code-metadata-mcp` TZ §11: `OPENAI_API_*`, каталог `vectors/`, `index_version` bump → полный reindex vectors.

---

## 5. Мультипроектность (обязательно в этапе 1)

### 5.1. Модель

- **Один образ** `avs-1c-graph-metadata-mcp`.
- **Несколько контейнеров** на разных проектах **одновременно** (каждый со своим портом и volume).
- **Отдельный named volume** графового индекса на проект.

### 5.2. Порты (согласовано с avs code-metadata)

Типовая установка comol: **8006** (graph). Диапазон avs code-metadata — **8010, 8020, 8030, …**; avs graph — **8016, 8026, 8036, …** (отдельная «шестёрка», без пересечения с 801x code).

**Схема для пары MCP одного проекта:**

| Проект N | `avs-1c-code-metadata-mcp` | `avs-1c-graph-metadata-mcp` |
|----------|----------------------------|-----------------------------|
| 1 (KA2) | **8010** | **8016** |
| 2 | **8020** | **8026** |
| 3 | **8030** | **8036** |
| 4 | **8040** | **8046** |

Правило: `MCP_PORT = 8010 + (N-1)*10`; **`GRAPH_MCP_PORT = 8016 + (N-1)*10`**.

### 5.3. Файлы конфигурации проекта

В корне репозитория — **`mcp.project.env`** (общий с code-metadata) **или** отдельный **`mcp.graph.project.env`**. Рекомендация: **один файл** `mcp.project.env`:

```env
PROJECT_ID=KA2ModificationTK
SOURCE_ROOT=G:/GIT/KA2_ModificationTK/KA2ModificationTK/src
GIT_REPO_ROOT=G:/GIT/KA2_ModificationTK
GIT_REPO_ROOT_MOUNT=/data/repo
SOURCE_ROOT_MOUNT=/data/src

# code-metadata
MCP_PORT=8010
INDEX_VOLUME=avs_mcp_index_ka2

# graph-metadata
GRAPH_MCP_PORT=8016
GRAPH_INDEX_VOLUME=avs_mcp_graph_index_ka2
```

В `.cursor/mcp.json`:

```json
"avs-1c-graph-metadata-mcp": {
  "url": "http://localhost:8016/mcp",
  "connection_id": "avs_graph_metadata_ka2",
  "description": "AVS: EDT src/ metadata graph (impact, dossier, no Neo4j)"
}
```

### 5.4. Docker Compose

`tools/avs-1c-graph-metadata-mcp/docker-compose.project.yml` + `scripts/up-project.ps1` / `down-project.ps1` (с пометкой про `ExecutionPolicy Bypass` или однострочник `docker compose` в README).

- `ports: "${GRAPH_MCP_PORT}:${GRAPH_MCP_PORT}"`
- `volumes`: `GIT_REPO_ROOT`, `SOURCE_ROOT`, `GRAPH_INDEX_VOLUME:/data/index`
- `container_name: avs_graph_mcp_${PROJECT_ID}`

---

## 6. Индексация

### 6.1. Полная переиндексация

Запускается **только явно**:

- первый запуск (пустой индекс);
- tool **`reindex(force=true)`** по команде пользователя;
- при увеличении **`index_version`** в manifest.

**Автоматическая полная переиндексация по таймеру — не используется** (как у avs code-metadata §6.1: только ручной `force=true`, кроме пустого индекса / bump `index_version`).

### 6.2. Инкрементальная переиндексация

| Триггер | Действие |
|---------|----------|
| Старт контейнера | `git diff last_indexed_commit..HEAD` → переиндекс изменённых/удалённых файлов |
| `reindex(force=false)` | То же |

Удалённые в Git файлы — удаление узлов/рёбер. Переименования — delete + add (при наличии `git diff --find-renames`).

### 6.3. Манифест

`/data/index/manifest.json`:

```json
{
  "index_version": 1,
  "project_id": "KA2ModificationTK",
  "last_indexed_commit": "abc123…",
  "last_incremental_at": "2026-05-26T12:00:00Z",
  "last_full_reindex_at": "2026-05-25T18:00:00Z",
  "source_root": "/data/src",
  "embeddings": "disabled",
  "graph_edges": 0,
  "graph_nodes": 0
}
```

### 6.4. Git в контейнере

Аналогично avs code-metadata §6.3: монтировать **`GIT_REPO_ROOT`** с `.git` в `/data/repo`, `SOURCE_ROOT` под каталогом репозитория.

---

## 7. Описание tools (поведение)

### 7.1. `get_object_dossier`

Агрегат из индекса + `.mdo` + граф: секции `structure`, `forms`, `subscriptions`, `roles`, `dependencies`, `code`, `business_info` (последняя — из синонима/комментария/справки, этап 2). Параметр `sections` — фильтр списка секций.

### 7.2. `trace_impact`

BFS по рёбрам с `depth`, `direction` (`downstream` | `upstream` | `both`), `relationship_types` (подмножество `USED_IN`, `DO_MOVEMENTS_IN`, `CALLS`). Лимиты depth — как у comol (метаданные 1–5, CALLS 1–10). Ответ: дерево/список с уровнями, qualified names, тип ребра.

### 7.3. `trace_call_chain`

Обход подграфа **CALLS**; `routine_name`, опционально `object_name` для дизамбигуации.

### 7.4. `find_objects_using_object` / `find_usages_of_object`

`find_objects_using_object` — уникальные объекты-владельцы с рёбрами **USED_IN** на `object_name`.  
`find_usages_of_object` — детализация до `field_path` (реквизит, измерение, ТЧ).

### 7.5. `find_register_movement_docs`

По `register_name` (qualified): документы с **DO_MOVEMENTS_IN** в регистр.

### 7.6. `search_metadata`

Только JSON в параметре **`query`**, операции (минимум):

`list_attributes`, `list_tabular_parts`, `object_structure`, `list_objects_by_category`, `list_objects_by_name`, `list_forms`, `list_enum_values`, `list_resources`, `list_dimensions`, `get_attribute_type`, `list_attributes_with_type`.

### 7.7. `get_metadata_prompt`

Текст для агента: схема таблиц графа, примеры JSON-шаблонов, **явное указание**: Cypher не поддерживается.

### 7.8. `resolve_qualified_name` / `find_by_guid`

Проверка пути в графе; GUID — по uuid из `.mdo`.

### 7.9. `search_metadata_by_description` (этап 2)

FTS по имени, синониму, комментарию, описанию, фрагментам справки из `src/`. Параметры `top_k`, `filter_type`, `use_fuzzy`. `alpha` — только этап 3 (vectors).

### 7.10. `search_code` (этап 2)

`search_type`: `fulltext` (этап 2); `semantic`/`hybrid` — этап 3.  
`detail_level` **L0–L3** — как у comol. Данные из индекса процедур + `.bsl`.

### 7.11. `business_search` (этап 2)

Поиск объектов по бизнес-описанию; `include_structure=true` — обогащение из графа (краткий dossier).

### 7.12. `compare_base_and_extension` (этап 2)

Diff структуры объекта base vs extension, если оба узла в графе.

### 7.13. `reindex` / `stats`

- `reindex(force=true)` — **полная** переиндексация графа (и FTS/vectors при включении).
- `reindex(force=false)` — инкремент по git.
- `stats` — `graph_nodes`, `graph_edges` по типам, `last_*`, `embeddings`, `index_version`, ограничения парсера (call graph).

### 7.14. `execute_metadata_cypher` / `execute_graph_query`

**Comol:** произвольный Cypher.  
**AVS этап 2:** tool **`execute_graph_query`** (алиас **`execute_metadata_cypher`** допустим для совместимости схемы MCP) — только параметризованные запросы (JSON в `query`): обход соседей, подсчёт входящих рёбер, фильтр по типу связи. Произвольный SQL/Cypher от пользователя **запрещён** (безопасность).

### 7.15. Ограничения относительно comol

| Возможность comol | AVS |
|-------------------|-----|
| Neo4j + Cypher | SQLite graph + JSON templates |
| NL → Cypher (LLM) | Нет |
| `answer_metadata_question` | Нет |
| Отчёт по конфигурации | Нет (только `src/`) |
| Семантика без API | FTS этап 2; vectors этап 3 |

---

## 8. Нефункциональные требования

| Требование | Ориентир |
|------------|----------|
| `SOURCE_ROOT`, `GIT_REPO_ROOT` | mount **read-only** |
| `trace_impact` depth=3 на KA2 | **< 5 с** (цель после оптимизации) |
| Первая полная индексация KA2 | **1–4 ч** (граф + рёбра; сопоставимо с code-metadata) |
| Инкремент после commit | **< 3 мин** для < 50 файлов |
| RAM контейнера | 2–4 GB |
| Платформа | Windows 10/11, Docker Desktop, Python 3.12 |

---

## 9. Поставка

| Артефакт | Путь |
|----------|------|
| Исходники | `tools/avs-1c-graph-metadata-mcp/src/` |
| `Dockerfile`, `docker-compose.project.yml` | в каталоге MCP |
| `scripts/up-project.ps1`, `down-project.ps1` | |
| `examples/mcp.project.env.ka2` | фрагмент с `GRAPH_*` |
| `README.md`, `LICENSE` (MIT) | |
| Тесты | `tests/` — граф, `trace_impact`, инкремент |

---

## 10. Приёмка

### 10.1. Этап 1 (структурный граф)

**Инфраструктура**

- [ ] `docker build` успешен.
- [ ] KA2: контейнер на **8016**, volume `avs_mcp_graph_index_ka2` сохраняется после `down`/`up`.
- [ ] Второй проект: **8026** + отдельный volume, параллельно с code-metadata **8020**.

**Индексация**

- [ ] `reindex(force=true)` завершается на `KA2ModificationTK/src`.
- [ ] После commit с изменением `.mdo` (новый реквизит) инкремент отражается в `find_usages_of_object`.
- [ ] Полная переиндексация **не** запускается автоматически без `force=true`.

**Запросы**

| # | Действие | Ожидание |
|---|----------|----------|
| 1 | `get_object_dossier` `Документ.РеализацияТоваровУслуг` | Секции structure, forms не пустые |
| 2 | `trace_impact` `Справочник.Номенклатура`, downstream, depth=3 | Не пустой список зависимых |
| 3 | `trace_call_chain` `ОтразитьДвижения`, callers, depth=3 | Цепочка вызовов |
| 4 | `find_register_movement_docs` типовой регистр накопления | Список документов |
| 5 | `search_metadata` JSON `list_attributes` | Детерминированный ответ |
| 6 | `resolve_qualified_name` корректный путь | resolved |
| 7 | Cursor: MCP на 8016, tools в сессии | OK |

### 10.2. Этап 2 (семантика)

- [ ] `search_metadata_by_description` по фразе из синонима объекта — находит объект.
- [ ] `search_code` `fulltext`, `detail_level=L1` — сигнатуры процедур.
- [ ] `business_search` по бизнес-формулировке — кандидаты + structure при `include_structure=true`.
- [ ] `execute_graph_query` (или alias) — шаблонный обход без произвольного Cypher.

---

## 11. Этап 3 — embeddings (кратко)

| Элемент | Решение |
|---------|---------|
| Хранилище | `INDEX_PATH/vectors/` |
| API | `OPENAI_API_*` |
| Tools | `search_metadata_by_description`, `search_code`, `business_search` — hybrid |
| Индекс | Инкремент vectors только для изменённых объектов/модулей |

---

## 12. Риски

| Риск | Митигация |
|------|-----------|
| Долгая первая индексация KA2 | Фоновый `reindex`; прогресс в логах/`stats` |
| Неточный CALLS на regex | Документировать; улучшение парсера в патчах |
| Дублирование парсеров с code-metadata | Общий пакет `avs_1c_common` (опционально) |
| Два контейнера — путаница портов | Таблица §5.2, один `mcp.project.env` |
| Ожидание Cypher от агента | `get_metadata_prompt` + docs: только JSON |

---

## 13. Решения (предлагаемые)

| Вопрос | Решение |
|--------|---------|
| Имя | `avs-1c-graph-metadata-mcp` |
| Источник | Только EDT **`src/`** |
| Граф | **SQLite**, не Neo4j |
| Порты | **8016, 8026, 8036, …** |
| Полный reindex | **Только по команде** `reindex(force=true)` |
| Этапы | **2** (+ опциональный 3 embeddings) |
| comol graph | Замена при работающем avs-graph |
| Лицензия | **MIT** |

---

## 14. Детализация этапов реализации

### Этап 1 — Структурный граф (v1)

| Подэтап | Содержание |
|---------|------------|
| 1.0 | Каркас MCP HTTP, `stats`, `reindex` stub |
| 1.1 | Парсер `.mdo` → узлы/рёбра USED_IN, DO_MOVEMENTS_IN, CONTAINS |
| 1.2 | Индекс CALLS из `.bsl`, подписки, формы в графе |
| 1.3 | `get_object_dossier`, `find_*`, `find_register_movement_docs` |
| 1.4 | `trace_impact`, `trace_call_chain` |
| 1.5 | `search_metadata` (JSON), `get_metadata_prompt`, `resolve_qualified_name`, `find_by_guid` |
| 1.6 | Git-инкремент, manifest, compose multi-project, README |
| 1.7 | Приёмка §10.1 |

### Этап 2 — Семантика и расширения (v1.1)

| Подэтап | Содержание |
|---------|------------|
| 2.1 | FTS по описаниям/справке; `search_metadata_by_description` |
| 2.2 | Индекс процедур для `search_code` (fulltext, L0–L3) |
| 2.3 | `business_search` + обогащение из графа |
| 2.4 | `compare_base_and_extension` (при наличии CFE в `src/`) |
| 2.5 | `execute_graph_query` (+ alias `execute_metadata_cypher`) |
| 2.6 | Документация `avs-1c-graph-metadata-mcp.md`, приёмка §10.2 |

### Этап 3 — Embeddings (фаза 2, опционально)

Реализация по §11; не входит в обязательную поставку этапов 1–2.

---

## 15. Связь с `avs-1c-code-metadata-mcp`

| Задача | Рекомендуемый MCP |
|--------|-------------------|
| Поиск по имени, FTS кода, `grep` | **avs-1c-code-metadata-mcp** |
| Dossier, impact, регистры, call chain глубоко | **avs-1c-graph-metadata-mcp** |
| `graph_dependencies` lite | code-metadata (быстрый одноуровневый) |

После ввода avs-graph в `.cursor/mcp.json` отключить неработающий **comol `1c-graph-metadata-mcp` (8006)** — по аналогии с отключением comol code-metadata (8000).

---

*Конец ТЗ.*
