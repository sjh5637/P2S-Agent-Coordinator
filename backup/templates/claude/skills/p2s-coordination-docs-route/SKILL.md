---
name: p2s-coordination-docs-route
description: Use when Claude Code needs the smallest applicable guidance set for a planned repository change.
---

# P2S Documentation Route (Claude Code)

In PowerShell, set `$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'`. If it is missing, stop and request user-level installation; do not use npm or modify PATH. Run `& $P2S --repo <repository-root> docs-route --change-type <type> --intent <task-summary> --path <repository-path>`. Read only `READ ALWAYS` and `READ NOW`. Modify a routed document only when `UPDATE AFTER` is true. Put unrelated documentation drift in the Work-Key handoff report instead of widening the task.
