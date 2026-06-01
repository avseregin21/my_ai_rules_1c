# Особые файлы

## USER-RULES.md

- В реестрах **comol** и **avs** (двойной учёт).
- Deploy: сравнить файл в проекте с `my_ai_rules_1c/USER-RULES.md`.
- Заглушка поставщика → заменить полным текстом AVS — норма.
- Если пользователь уже менял смысл — **CONFUSION** ([conflict-resolution.md](conflict-resolution.md)).
- `/updaterules` поставщика **не перезаписывает** `USER-RULES.md` (политика 1c-rules).

## AVS-PROJECT-RULES.md

- Только в **проекте**; правила команды, не в репозитории AVS.
- Шаблон: `content/templates/AVS-PROJECT-RULES.example.md`.
- Deploy: **skip-if-exists** — не перезаписывать существующий файл.

## .cursor/mcp.json

- Итоговый файл Cursor; может содержать любые серверы.
- AVS merge — только ключи `avs-*` ([mcp-avs.md](mcp-avs.md)).
- Может быть в реестре comol, если поставщик его создал; AVS не удаляет чужие ключи.

## mcp.project.env

- В **корне проекта**; локально; не коммитить секреты.
- Один файл v1 (code + graph порты в одном файле).

## AGENTS.md

- Файл поставщика. Overlay стиля общения — через `USER-RULES.md` (§8 ТЗ), отдельный `user-communication-style.mdc` в v1 **не создавать**.
