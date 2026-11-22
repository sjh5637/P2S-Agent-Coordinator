---
name: p2s-coordination-docs-route
description: Use when Codex needs the smallest applicable guidance set for a planned repository change.
---

# P2S Documentation Route (Codex)

In PowerShell, set `$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'`. If it is missing, stop and request user-level installation; do not use npm or modify PATH. Run `& $P2S --repo <repository-root> docs-route --change-type <ui|architecture|domain-logic|data-contract|security-rule|documentation|bug-fix> --intent <task-summary> --path <repository-path>`. Read `READ ALWAYS` and `READ NOW` only. Update a returned document only when `UPDATE AFTER` is true. Put unrelated documentation drift in the handoff report; routing is not permission to broaden edits.
