# MCP AVS — чеклист (§6.4)

Протокол AVS владеет **только** ключами `avs-1c-code-metadata-mcp` и `avs-1c-graph-metadata-mcp` в `.cursor/mcp.json`. Шаблон: `content/mcp/cursor-mcp.avs-template.json`.

## 1. Env в корне проекта

| Шаг | Действие |
|-----|----------|
| 1.1 | Если `mcp.project.env` **нет** — скопировать из `content/mcp/mcp.project.env.example` или объединить фрагменты `tools/avs-*/examples/mcp.project.env.*` |
| 1.2 | Заполнить `PROJECT_ID`, `MCP_CONNECTION_SUFFIX` (суффикс для `connection_id` в Cursor; для KA2 — `ka2`), `MCP_PORT` (**8010**), `GRAPH_MCP_PORT` (**8016**), `SOURCE_ROOT`, `GIT_REPO_ROOT`, volumes |
| 1.3 | Если путей нет — **один раз** спросить пользователя; не выдумывать диски |

## 2. Merge `.cursor/mcp.json`

Алгоритм (детали — [conflict-resolution.md](conflict-resolution.md#merge-mcpjson)):

1. Прочитать шаблон, подставить `{{MCP_PORT}}`, `{{GRAPH_MCP_PORT}}`, `{{MCP_CONNECTION_SUFFIX}}` (если нет — fallback на `PROJECT_ID`) из `mcp.project.env`.
2. Файла нет → создать `.cursor/mcp.json` только с двумя ключами AVS.
3. Файл есть → для каждого `avs-*`: нет ключа → добавить; совпадает → не трогать; расходится `url` / `connection_id` / смысл `description` → **CONFUSION**, не перезаписывать молча.
4. **Не удалять** и **не менять** другие ключи `mcpServers`.

Реализация: `install.ps1` (функция merge) или агент вручную по тому же алгоритму.

## 3. Docker

| № | Сервер | Действие |
|---|--------|----------|
| 3.1 | code-metadata | `powershell -ExecutionPolicy Bypass -File .\tools\avs-1c-code-metadata-mcp\scripts\up-project.ps1` из корня проекта (читает `mcp.project.env`) |
| 3.2 | graph-metadata | `powershell -ExecutionPolicy Bypass -File .\tools\avs-1c-graph-metadata-mcp\scripts\up-project.ps1` |
| 3.3 | Сборка образа при первом запуске | `docker build` по README в каждом `tools/avs-*` |

## 4. Проверка HTTP

Порты из `mcp.project.env` (по умолчанию 8010 и 8016):

```powershell
Invoke-WebRequest -Uri 'http://localhost:8010/mcp' -Method GET -TimeoutSec 5 -UseBasicParsing
Invoke-WebRequest -Uri 'http://localhost:8016/mcp' -Method GET -TimeoutSec 5 -UseBasicParsing
```

Ожидание: не `connection refused` (допустимы 405/406 — сервер слушает).

## 5. Cursor

Напомнить пользователю: **перезапустить Cursor** (или переподключить MCP), чтобы подхватился `.cursor/mcp.json`.

## 6. Индексация (по запросу)

Полная переиндексация — **отдельно** для каждого MCP:

- `mcp-maintenance-rules/avs-1c-code-metadata-mcp-reindex.md`
- `mcp-maintenance-rules/avs-1c-graph-metadata-mcp-reindex.md`
- Скрипты: `tools/avs-*/scripts/full-reindex-with-snapshot.ps1`

## Не входит в обязанности v1

- Установка MCP из дистрибутива поставщика
- Правка чужих ключей в `mcp.json`
- Автоматический `git push`

## Опционально

«Если вы пользуетесь другими MCP — убедитесь, что они запущены; протокол AVS проверяет только `avs-*`.»

## Расширение v2+

Новый сервер: каталог в `tools/`, ключ в шаблоне, `registry/avs-paths.json`, шаги здесь, `on-avs-change` → commit.
