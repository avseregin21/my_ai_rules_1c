# my_ai_rules_1c

Протокол **AVS** и файлы слоя для проектов 1С EDT в Cursor (v1).

- Алгоритмы: [`protocol/PROTOCOL.md`](protocol/PROTOCOL.md)
- Установка: [`AGENT-INSTALL.md`](AGENT-INSTALL.md)
- Deploy: `.\install.ps1 -ProjectRoot <path>` или `/installavs` в проекте

## MCP AVS (v1)

Два сервера: `avs-1c-code-metadata-mcp` (порт **8010**), `avs-1c-graph-metadata-mcp` (**8016**).

Шаблон Cursor: [`content/mcp/cursor-mcp.avs-template.json`](content/mcp/cursor-mcp.avs-template.json).

## Структура

См. §9 в `TZ_my_ai_rules_1c_protocol.md`.

## Репозиторий GitHub

Целевой remote: [github.com/avseregin21/my_ai_rules_1c](https://github.com/avseregin21/my_ai_rules_1c).

В монорепо KA2 каталог `my_ai_rules_1c/` — рабочая копия для публикации и deploy в тот же проект.
