---
description: "After vendor 1c-rules update — remind to redeploy AVS (do not run deploy automatically)"
---

# /after-updaterules — reminder after vendor rules update

Triggered after the user ran vendor `/updaterules` (comol **1c-rules**).

## Steps

1. Tell the user: vendor files were refreshed; **AVS layer** (`tools/avs-*`, `USER-RULES.md`, AVS MCP keys, slash commands) may be out of date.

2. Offer **`/installavs`** (or phrases from [protocol/command-synonyms.md](../../protocol/command-synonyms.md)).

3. **Do not** run deploy until the user explicitly agrees.

4. If the user confirms — run [protocol/deploy.md](../../protocol/deploy.md).
