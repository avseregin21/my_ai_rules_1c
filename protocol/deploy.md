# Сценарий 5A — deploy AVS

Развёртывание или восстановление слоя AVS в **целевом проекте 1С EDT** из репозитория `my_ai_rules_1c`.

**Не вызывать:** `/installmcp`, `/checkmcp`, `/updatemcp` поставщика — MCP AVS описан в [mcp-avs.md](mcp-avs.md).

## Предусловия

- Клон `my_ai_rules_1c` доступен (отдельный репозиторий или каталог `my_ai_rules_1c/` в монорепо).
- Известен корень проекта EDT (`-ProjectRoot`).

## Шаги (агент или `install.ps1`)

| № | Действие | Проверка |
|---|----------|----------|
| 1 | Прочитать `registry/avs-paths.json`, `protocol/PROTOCOL.md` | Контекст протокола |
| 2 | Скопировать `tools/avs-*` → `{ProjectRoot}/tools/` | Каталоги существуют |
| 3 | Скопировать `content/mcp-maintenance-rules/` → `{ProjectRoot}/mcp-maintenance-rules/` | Файлы reindex на месте |
| 4 | Скопировать `content/commands/*.md` → `{ProjectRoot}/.cursor/commands/` | Четыре команды AVS |
| 5 | Скопировать `content/skills/` → `{ProjectRoot}/.cursor/skills/` (merge, не удалять чужие skills) | AVS docs в mcp-1c-tools |
| 6 | **`USER-RULES.md`** — см. [special-files.md](special-files.md) | Смысл согласован с пользователем |
| 7 | **`AVS-PROJECT-RULES.md`** — из `content/templates/AVS-PROJECT-RULES.example.md`, **skip-if-exists** | Не перезаписывать существующий |
| 8 | **MCP** — [mcp-avs.md](mcp-avs.md) (env + merge + Docker + probe) | Два ключа `avs-*` в `.cursor/mcp.json` |
| 9 | Противоречия с поставщиком (если 1c-rules установлен) — [conflict-resolution.md](conflict-resolution.md) | Пользователь подтвердил |
| 10 | Локальный **commit** в `my_ai_rules_1c` всех файлов AVS, которые менял агент в этом сценарии | `git status` чистый в AVS repo |

## PowerShell

Из корня `my_ai_rules_1c`:

```powershell
.\install.ps1 -ProjectRoot 'G:\path\to\edt-project'
```

При конфликте ключей `avs-*` в `mcp.json` скрипт завершится с кодом **2** и выведет diff — агент оформляет **CONFUSION** по [conflict-resolution.md](conflict-resolution.md).

## После `/updaterules` поставщика

Напомнить пользователю о повторном deploy AVS (`/installavs` или фразы из [command-synonyms.md](command-synonyms.md)). **Не выполнять** deploy без явной команды.

## Критерии готовности deploy

- [ ] `tools/avs-1c-code-metadata-mcp/`, `tools/avs-1c-graph-metadata-mcp/` в проекте
- [ ] `mcp.project.env` в корне проекта (локально, не в git с секретами)
- [ ] `.cursor/mcp.json` содержит `avs-1c-code-metadata-mcp` и `avs-1c-graph-metadata-mcp`; чужие ключи не удалены
- [ ] Пользователь напомнен перезапустить Cursor после изменения `mcp.json`
