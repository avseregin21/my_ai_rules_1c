# ТЗ: MCP-сервер `avs-1c-code-metadata-mcp`

**Версия ТЗ:** 1.0  
**Дата:** 2026-05-24  
**Статус:** утверждение заказчиком  

---

## 1. Цели и границы

### 1.1. Цель

Разработать MCP-сервер **`avs-1c-code-metadata-mcp`** — замену коммерческому `comol/1c_code_metadata_mcp` для работы агента Cursor с конфигурациями 1С по **исходникам EDT** (`src/`), с **локальным индексом**, **полнотекстовым поиском (FTS)** и **структурным разбором** метаданных и BSL.

**Фаза 2 (вне scope v1):** векторный поиск (embeddings, Chroma или аналог), совместимый API с `OPENAI_API_BASE` / `OPENAI_MODEL` (как в comol + LM Studio).

### 1.2. Не входит в scope

| Исключено | Примечание |
|-----------|------------|
| `1c-graph-metadata-mcp` (Neo4j) | Не заменяем; при отсутствии — fallback `ai_rules` на code-metadata / Grep |
| Embeddings, Chroma, LM Studio | Фаза 2 |
| `helpsearch` | v1.1, если в `src/` нет индексируемой справки |
| `get_xsd_schema`, `verify_xml` | v1.1 |
| `search_forms`, `inspect_form_layout` | v1.1 |
| `bsl_scope_members` | v1.1 |
| Исправительные документы, сторно, двухходовое проведение | — |
| Изменение `USER-RULES.md` / `AGENTS.md` | Отдельная задача после пилота |

### 1.3. Целевой пользователь

Разработчик 1С: **EDT + Git**, несколько конфигураций на одном ПК, Cursor + набор `1c-rules` / `mcp-1c-tools`.

---

## 2. Совместимость с экосистемой Cursor / ai_rules

### 2.1. Идентификатор MCP

| Параметр | Значение |
|----------|----------|
| **Server id** (ключ в `.cursor/mcp.json`) | `avs-1c-code-metadata-mcp` |
| **Docker image name** | `avs-1c-code-metadata-mcp:local` (тег по версии — позже) |
| **HTTP endpoint** | `http://localhost:<MCP_PORT>/mcp` (streamable-http, как у comol) |

### 2.2. Имена tools (контракт v1)

Имена и **параметры** tools — **как у `1c-code-metadata-mcp`** (см. `.cursor/skills/mcp-1c-tools/docs/1c-code-metadata-mcp.md`), чтобы агенты не меняли вызовы:

| Tool | v1 | Параметры (как у comol) |
|------|-----|-------------------------|
| `metadatasearch` | да | `query`, `limit`, `object_type`, `names_only`; опционально `grep` |
| `get_metadata_details` | да | `object_name` |
| `codesearch` | да | `query`, `limit`; опционально `grep` |
| `search_function` | да | `name`, `exact`, `limit`; опционально `grep` |
| `get_module_structure` | да | `module_path` |
| `get_method_call_hierarchy` | да | `method_name`, `direction`, `depth` |
| `graph_dependencies` | да (lite) | `object_name`, `direction`, `limit` |
| `reindex` | да | `force` (bool): `false` = инкремент, `true` = полный |
| `stats` | да | — |

Документация для агентов: после v1 — файл `.cursor/skills/mcp-1c-tools/docs/avs-1c-code-metadata-mcp.md` (копия контракта с пометкой «идентично code-metadata, кроме …») — **отдельная задача**, не блокирует разработку.

### 2.3. Fallback в ai_rules

Пока `1c-code-metadata-mcp` (comol) недоступен, в сессии используется `avs-1c-code-metadata-mcp` на том же месте цепочки: **graph → avs-code-metadata → Grep**.

---

## 3. Источник данных

### 3.1. Основной источник — EDT `src/`

| Параметр | Значение |
|----------|----------|
| `SOURCE_ROOT` | Абсолютный путь к каталогу `src/` проекта EDT (только чтение в контейнере) |
| Пример (KA2) | `G:/GIT/KA2_ModificationTK/KA2ModificationTK/src` |

**Обоснование:** `src/` синхронизируется с Git → **инкрементальная переиндексация** по `git diff`.  
Каталоги вида **OneAPAFiles** (ручная выгрузка кода) в v1 **не поддерживаются** как источник: те же данные, но без надёжной дельты для инкремента.

### 3.2. OneAPAREport и прочие выгрузки

**`OneAPAREport`** (и аналоги) — **отдельное представление**, не `src/`. В **v1 не индексируется**.

Структура метаданных для v1 берётся из **`.mdo` / XML внутри `src/`** (формат EDT).

### 3.3. Поддерживаемые расширения (минимум)

`*.mdo`, `*.bsl`, `Form.xml`, файлы в `Forms/**`, при необходимости `*.html` справки в `src/` (для будущего `helpsearch`).

---

## 4. Архитектура

### 4.1. Компоненты

```text
┌─────────────────────────────────────────────────────────┐
│  Cursor  →  http://localhost:8010/mcp  (пример KA2)    │
└───────────────────────────┬─────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────┐
│  avs-1c-code-metadata-mcp (Python, MCP HTTP)             │
│  ├─ handlers: metadatasearch, codesearch, …            │
│  ├─ IndexStore (SQLite + FTS5 или Tantivy)              │
│  ├─ Manifest (commit SHA, версия схемы)                 │
│  └─ (v2) VectorStore → /index/vectors/  [пусто в v1]  │
└───────────────────────────┬─────────────────────────────┘
                            │ read-only
┌───────────────────────────▼─────────────────────────────┐
│  SOURCE_ROOT  →  …/src/  (mount с хоста)               │
└─────────────────────────────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────┐
│  INDEX_VOLUME  →  /data/index/  (Docker named volume)   │
│    manifest.json                                        │
│    fts/                                                 │
│    calls/                                               │
│    vectors/     ← зарезервировано, пусто в v1           │
└─────────────────────────────────────────────────────────┘
```

### 4.2. Расположение кода

| Путь | Назначение |
|------|------------|
| `G:/GIT/KA2_ModificationTK/tools/avs-1c-code-metadata-mcp/` | Исходники, Dockerfile, compose-шаблоны, **это ТЗ** |
| `KA2ModificationTK/src/` | Данные конфигурации KA2 (не часть MCP-репозитория логики) |

MCP-сервер — **общий инструмент** репозитория `KA2_ModificationTK`; подключается к **любому** проекту 1С через `mcp.project.env`.

### 4.3. Индекс (v1)

- **FTS** по: именам/синонимам/комментариям метаданных, телу BSL, именам процедур.
- **Структурные таблицы:** объекты метаданных, реквизиты, ТЧ, типы; процедуры/функции; рёбра вызовов (regex/лёгкий парсер v1).
- **`graph_dependencies` (lite):** обратные ссылки «тип реквизита → объект-владелец» из `.mdo`, без Neo4j.

### 4.4. Задел под embeddings (v2)

- Каталог `vectors/` в volume с `index_version`.
- При `index_version` bump для v2 — полный reindex векторов; FTS-часть может остаться.
- Переменные окружения v2: `OPENAI_API_BASE`, `OPENAI_API_KEY`, `OPENAI_MODEL` (совместимость с OpenAI API, в т.ч. LM Studio).

---

## 5. Мультипроектность (обязательно в v1)

### 5.1. Модель

- **Один образ** `avs-1c-code-metadata-mcp`.
- **Один запущенный контейнер** на активный проект (параллельный запуск не обязателен).
- **Отдельный named volume** индекса на проект → переключение проектов **без переиндексации**.

### 5.2. Порты (фиксированная схема по десяткам)

Заняты другими MCP в типовой установке: **8000** (comol code-metadata), **8002** syntax, **8003** docs, **8004** templates, **8006** graph, **8007** code-check, **8008** ssl.

**Схема для `avs-1c-code-metadata-mcp`:**

| MCP_PORT | Назначение (пример) |
|----------|---------------------|
| **8010** | Проект 1 — KA2 ModificationTK |
| **8020** | Проект 2 |
| **8030** | Проект 3 |
| **8040** | … |

Правило: `MCP_PORT = 8010 + (N-1)*10`, N — порядковый номер в таблице `mcp.projects.yaml` (см. ниже).

**Конфликты:** 8010, 8020 не пересекаются с 8002, 8003. Не использовать 8000, если на том же ПК может быть запущен comol на 8000 одновременно — для avs **намеренно другой диапазон**.

### 5.3. Файлы конфигурации проекта

В **корне каждого Git-репозитория** с конфигурацией 1С — `mcp.project.env`:

```env
PROJECT_ID=KA2ModificationTK
SOURCE_ROOT=G:/GIT/KA2_ModificationTK/KA2ModificationTK/src
MCP_PORT=8010
INDEX_VOLUME=avs_mcp_index_ka2
```

В `.cursor/mcp.json` **этого** репозитория:

```json
"avs-1c-code-metadata-mcp": {
  "url": "http://localhost:8010/mcp",
  "connection_id": "avs_code_metadata_ka2",
  "description": "AVS: metadata & BSL index from EDT src/ (FTS, no embeddings v1)"
}
```

### 5.4. Docker Compose (шаблон)

Файл `tools/avs-1c-code-metadata-mcp/docker-compose.project.yml` + скрипт `up-project.ps1`, читающий `mcp.project.env`:

- `build: .`
- `ports: "${MCP_PORT}:${MCP_PORT}"`
- `volumes: SOURCE_ROOT:/data/src:ro`, `INDEX_VOLUME:/data/index`
- `environment: PROJECT_ID, SOURCE_ROOT=/data/src, INDEX_PATH=/data/index`

Переключение: `docker compose down` в проекте A → `up` в проекте B.

---

## 6. Индексация

### 6.1. Полная переиндексация

- Первый запуск проекта (пустой индекс или нет `last_full_reindex_at` в manifest).
- **`reindex(force=true)`** по команде пользователя.
- При увеличении `index_version` в manifest.

**Автоматическая полная переиндексация по возрасту индекса (таймер, «7 суток») — не используется.**

### 6.2. Инкрементальная переиндексация (v1)

| Триггер | Действие |
|---------|----------|
| Старт контейнера | Если `SOURCE_ROOT` — git-репозиторий: `git diff last_indexed_commit..HEAD` → переиндекс изменённых/удалённых файлов |
| `reindex(force=false)` | То же |
| Опционально v1.1 | File watcher с debounce 60 с на `src/` |

**Манифест** (`/data/index/manifest.json`):

```json
{
  "index_version": 1,
  "project_id": "KA2ModificationTK",
  "last_indexed_commit": "abc123…",
  "last_incremental_at": "2026-05-24T12:00:00",
  "last_full_reindex_at": "2026-05-20T08:00:00",
  "source_root": "/data/src"
}
```

Удалённые в Git файлы — удаление записей из индекса.  
Переименования — delete + add (или `git diff --find-renames`).

### 6.3. Git вне контейнера

Контейнер вызывает `git -C /data/src` только если `/data/src` — корень репозитория или задан `GIT_WORK_TREE` / монтирован корень репозитория с `.git`.

**Рекомендация:** монтировать **корень Git-репозитория** с `.git` в `/data/repo`, `SOURCE_ROOT=/data/repo/KA2ModificationTK/src` — для надёжного `git diff`. Зафиксировать в compose KA2.

---

## 7. Описание tools (поведение v1)

### 7.1. `metadatasearch`

Поиск объектов метаданных (документ, справочник, регистр, ОМ…) по FTS: имя, синоним, комментарий в `.mdo`.  
`names_only=true` — компактный список путей.  
`grep=true` — дополнительный substring по индексу, если FTS не дал результат.

### 7.2. `get_metadata_details`

Парсинг `.mdo` (и связанных файлов): реквизиты, типы, ТЧ, регистр (измерения/ресурсы), синоним.

### 7.3. `codesearch`

FTS по тексту `.bsl` (модули объектов, менеджеры, ОМ). `grep=true` — буквальный поиск подстроки.

### 7.4. `search_function`

Индекс имён `Процедура` / `Функция` с путём модуля; `exact` + нечёткий fallback.

### 7.5. `get_module_structure`

Список процедур, функций, `#Область` в модуле по `module_path` (полный или хвост пути).

### 7.6. `get_method_call_hierarchy`

Граф вызовов из индекса (v1: построение при индексации по regex вызовов `Имя(` и известным паттернам). Ограничения v1 описать в `stats` / README.

### 7.7. `graph_dependencies` (lite)

- `forward`: типы в реквизитах объекта.  
- `reverse`: объекты, у которых в реквизитах встречается данный тип.  
Не заменяет `1c-graph-metadata-mcp` для глубокого `trace_impact`.

### 7.8. `reindex` / `stats`

- `reindex(force=false|true)` — см. §6.  
- `stats` — число объектов, файлов, дата индекса, `index_version`, режим embeddings: `disabled` в v1.

---

## 8. Нефункциональные требования

| Требование | Ориентир |
|------------|----------|
| `SOURCE_ROOT` | mount **read-only** |
| Ответ tool | Обрезка тела модуля в `codesearch`: max **4000** символов на фрагмент; полный модуль — только через `get_module_structure` + Read в IDE |
| Первая полная индексация KA2 | Допустимо **1–4 ч** на HDD; целевой ориентир после оптимизации **< 90 мин** на SSD |
| Инкремент после commit | **< 2 мин** для типичного коммита (< 50 файлов) |
| RAM контейнера | Лимит 2–4 GB (настраиваемо) |
| Платформа | Windows 10/11, Docker Desktop (Personal), Python 3.12 в образе |

---

## 9. Поставка (артефакты v1)

| Артефакт | Путь |
|----------|------|
| Исходники MCP | `tools/avs-1c-code-metadata-mcp/src/` |
| `Dockerfile` | `tools/avs-1c-code-metadata-mcp/Dockerfile` |
| `docker-compose.project.yml` | шаблон |
| `up-project.ps1` / `down-project.ps1` | обёртки |
| `README.md` | установка, порты, переключение проектов |
| Пример `mcp.project.env` | `tools/avs-1c-code-metadata-mcp/examples/mcp.project.env.ka2` |
| Тесты | `tests/` — парсер `.mdo`, FTS, инкремент manifest |

### 9.1. Лицензия

**MIT License** — для исходного кода и сопутствующих файлов в `tools/avs-1c-code-metadata-mcp/` (текст — `LICENSE` в этой папке).

Распространяется **только на MCP-сервер** (Python, Docker, скрипты, документация инструмента). **Не** распространяется на конфигурацию 1С (`KA2ModificationTK/src/` и прочие `src/` проектов), метаданные КА2/ERP и типовой код 1С.

---

## 10. Приёмка v1

### 10.1. Инфраструктура

- [ ] `docker build` успешен.
- [ ] Контейнер KA2 на порту **8010**, volume сохраняется после `down`/`up`.
- [ ] Второй проект (тестовый) на **8020** — отдельный volume, без пересечения индексов.

### 10.2. Индексация

- [ ] Полная индексация `KA2ModificationTK/src` завершается без ошибки.
- [ ] После `git commit` с изменением одного `.bsl` инкремент обновляет индекс (`search_function` находит новое имя).
- [ ] `reindex(force=true)` выполняется; `stats` обновляет `last_full_reindex_at`.

### 10.3. Запросы (основные сценарии агента)

| # | Запрос / действие | Ожидание |
|---|-------------------|----------|
| 1 | `metadatasearch` `РегистрНакопления.ТоварыОрганизаций` | Объект найден, корректный путь |
| 2 | `get_metadata_details` `Документ.РеализацияТоваровУслуг` | Реквизиты и ТЧ, без галлюцинаций |
| 3 | `search_function` `ОбработкаПроведения` | Список модулей, где есть процедура |
| 4 | `codesearch` `РеглУчетСервер.ОтразитьДвижения` | Фрагменты вызова в BSL |
| 5 | `get_module_structure` путь к `ПроведениеДокументов/Module.bsl` | Список процедур |
| 6 | `get_method_call_hierarchy` `ОтразитьДвижения`, `callers` | Не пусто для типовой процедуры |
| 7 | `graph_dependencies` `Справочник.Номенклатура`, `reverse` | Объекты с типом Номенклатура в реквизитах |
| 8 | `metadatasearch` + `names_only=true` по части синонима | Кандидаты |
| 9 | `codesearch` + `grep=true` уникальная подстрока | Находит |
| 10 | Cursor: tool виден в сессии, `/checkmcp` HTTP OK | Подключение |

### 10.4. Сравнение с Grep

Для запросов 1–4 время ответа MCP **существенно меньше**, чем полный `rg` по всему `src/` (зафиксировать субъективно в README).

---

## 11. Фаза 2 — embeddings (кратко)

| Элемент | Решение |
|---------|---------|
| Хранилище | `INDEX_PATH/vectors/` (Chroma или sqlite-vec) |
| API | OpenAI-compatible (`OPENAI_API_*`) |
| Tools | Те же; `metadatasearch` / `codesearch` — режим hybrid |
| Индекс | Инкремент: FTS сразу, vectors только для изменённых файлов |
| `stats` | Поле `embedding_model`, `vector_count` |

---

## 12. Риски

| Риск | Митигация |
|------|-----------|
| KA2 очень большая — долгий первый индекс | Фоновая индексация; прогресс в логах и `stats` |
| Неточный call graph на regex | Документировать ограничения; v1.1 — BSL parser |
| `src` без `.git` в контейнере | Монтировать корень репозитория; документировать в README |
| Путаница портов | Таблица §5.2, примеры env |

---

## 13. Решения заказчика (зафиксировано)

| Вопрос | Решение |
|--------|---------|
| Имя | `avs-1c-code-metadata-mcp` |
| Источник | Только **`src/`** (EDT), не OneAPAFiles |
| OneAPAREport | Не в v1 |
| Код | `tools/avs-1c-code-metadata-mcp/` в `KA2_ModificationTK` |
| Язык | Python |
| Порты | 8010, 8020, 8030, … |
| Embeddings | Фаза 2 |
| Graph MCP | Не трогаем |
| Лицензия кода MCP | **MIT** (`LICENSE`) |
| USER-RULES | Позже |

---

## 14. Этапы реализации (для планирования)

| Этап | Содержание | Результат |
|------|------------|-----------|
| 0 | Каркас MCP HTTP, `stats`, `reindex` stub | Пустой сервер отвечает |
| 1 | Парсер `.mdo`, `get_metadata_details`, `metadatasearch` | Метаданные |
| 2 | Индекс BSL, `codesearch`, `search_function`, `get_module_structure` | Код |
| 3 | Call index, `get_method_call_hierarchy`, `graph_dependencies` lite | Связи |
| 4 | Git-инкремент, manifest, полный reindex по расписанию | §6 |
| 5 | Multi-project compose, порты, README, приёмка §10 | v1 release |

---

*Конец ТЗ.*
