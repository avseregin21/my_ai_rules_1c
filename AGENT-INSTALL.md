# AGENT-INSTALL — my_ai_rules_1c (AVS v1)

Deploy the **AVS layer** into a **1C EDT + Cursor** project. Independent of vendor **1c-rules** (`comol/ai_rules_1c`).

Canonical spec: [TZ_my_ai_rules_1c_protocol.md](../TZ_my_ai_rules_1c_protocol.md) (in KA2 monorepo) or project copy.

## What gets deployed

| Artifact | Project path |
|----------|----------------|
| MCP tools | `tools/avs-1c-code-metadata-mcp/`, `tools/avs-1c-graph-metadata-mcp/` |
| MCP maintenance rules | `mcp-maintenance-rules/` |
| User rules | `USER-RULES.md` (optional overwrite — see below) |
| Project-only rules template | `AVS-PROJECT-RULES.md` (skip-if-exists) |
| Slash commands | `.cursor/commands/installavs.md`, `after-updaterules.md`, `on-avs-change.md`, `on-vendor-file-change.md` |
| Skill docs | `.cursor/skills/mcp-1c-tools/docs/avs-*.md` |
| MCP Cursor config | merge **only** `avs-*` keys in `.cursor/mcp.json` |

**Not deployed:** `protocol/`, `registry/` (stay in `my_ai_rules_1c` repo).

## Prerequisites

- Windows + PowerShell 5.1+
- Docker Desktop (for AVS MCP containers)
- Optional: vendor 1c-rules already installed — **not required**

## Install (human or agent)

1. Clone or use `my_ai_rules_1c` (this repository).

2. From `my_ai_rules_1c`:

```powershell
.\install.ps1 -ProjectRoot 'G:\path\to\your\edt\project'
```

3. Create `mcp.project.env` in the project root from `content/mcp/mcp.project.env.example` (or merge `tools/avs-*/examples/mcp.project.env.*`).

4. Follow [protocol/mcp-avs.md](protocol/mcp-avs.md): `up-project.ps1` for both tools, HTTP probe, **restart Cursor**.

5. Slash command in the project: **`/installavs`** (same scenario).

### Parameters

| Flag | Meaning |
|------|---------|
| `-SkipUserRules` | Do not touch `USER-RULES.md` |
| `-ForceUserRules` | Overwrite existing `USER-RULES.md` with AVS version |
| `-WhatIf` | Print actions only |

Exit code **2** — conflict on existing `avs-*` entries in `.cursor/mcp.json`; use [protocol/conflict-resolution.md](protocol/conflict-resolution.md).

## Agent channel (no PowerShell)

Execute [protocol/deploy.md](protocol/deploy.md) step by step.

## After vendor `/updaterules`

Run **`/after-updaterules`** — reminds to redeploy AVS; run **`/installavs`** only when the user confirms.

## Protocol scenarios

| Scenario | Doc |
|----------|-----|
| Deploy | [protocol/deploy.md](protocol/deploy.md) |
| MCP | [protocol/mcp-avs.md](protocol/mcp-avs.md) |
| AVS file changed | [protocol/on-avs-change.md](protocol/on-avs-change.md) |
| Vendor file changed | [protocol/on-vendor-file-change.md](protocol/on-vendor-file-change.md) |
| Conflicts | [protocol/conflict-resolution.md](protocol/conflict-resolution.md) |

## Maintainer: sync tools from KA2

When MCP sources live in the EDT repo root:

```powershell
.\scripts\sync-tools-from-project.ps1 -ProjectRoot 'G:\GIT\KA2_ModificationTK'
```
