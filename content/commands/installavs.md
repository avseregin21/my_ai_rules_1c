---
description: "Deploy or restore the AVS layer (my_ai_rules_1c) into this 1C EDT project"
---

# /installavs — deploy AVS

Source: repository **my_ai_rules_1c** (protocol AVS v1).

Action: scenario **5A** — [protocol/deploy.md](../../protocol/deploy.md) and MCP checklist [protocol/mcp-avs.md](../../protocol/mcp-avs.md).

Does **not** call vendor `/installmcp`, `/checkmcp`, or `/updatemcp`.

## Steps

1. Locate `my_ai_rules_1c` (clone or `my_ai_rules_1c/` next to the project root).

2. **PowerShell** (preferred), from `my_ai_rules_1c`:

```powershell
.\install.ps1 -ProjectRoot 'G:\path\to\this\edt\project'
```

3. If exit code **2** — MCP key conflict; resolve per [protocol/conflict-resolution.md](../../protocol/conflict-resolution.md) (CONFUSION), then re-run.

4. If PowerShell is unavailable — execute [protocol/deploy.md](../../protocol/deploy.md) manually (copy paths, merge MCP, Docker, probe).

5. Remind the user to **restart Cursor** after `mcp.json` changes.

6. Local **commit** in `my_ai_rules_1c` if the agent changed AVS files during this run.

## After vendor `/updaterules`

Use `/after-updaterules` — deploy AVS only when the user confirms.
