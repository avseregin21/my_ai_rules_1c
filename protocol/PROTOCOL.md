# Протокол AVS (v1)

Репозиторий **my_ai_rules_1c** — слой AVS для проектов 1С EDT в Cursor. Не зависит от набора правил поставщика (1c-rules / comol).

## Документы

| Файл | Сценарий |
|------|----------|
| [deploy.md](deploy.md) | **5A** — развёртывание / восстановление AVS в проекте |
| [mcp-avs.md](mcp-avs.md) | MCP AVS: Docker, env, merge `mcp.json`, probe |
| [on-avs-change.md](on-avs-change.md) | **5B** — агент изменил файл AVS |
| [on-vendor-file-change.md](on-vendor-file-change.md) | **5C** — агент изменил файл поставщика |
| [conflict-resolution.md](conflict-resolution.md) | **5D** — противоречия AVS ↔ поставщик / merge MCP |
| [command-synonyms.md](command-synonyms.md) | Синонимы slash-команд |
| [special-files.md](special-files.md) | `USER-RULES.md`, `AVS-PROJECT-RULES.md`, `.cursor/mcp.json` |

## Реестры

- `registry/avs-paths.json` — файлы AVS → `/on-avs-change`
- `registry/comol-paths.json` — файлы поставщика → `/on-vendor-file-change`

## Финал любого сценария с правками агентом

1. Разрешить противоречия с поставщиком (если есть) — [conflict-resolution.md](conflict-resolution.md).
2. **Локальный commit** всех изменённых файлов AVS в репозитории `my_ai_rules_1c`. Push — пользователь.

## Установка

См. [AGENT-INSTALL.md](../AGENT-INSTALL.md) и slash-команда `/installavs`.
