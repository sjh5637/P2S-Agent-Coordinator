---
name: p2s-coordination-handoff
description: Use when Claude Code must report one Work-Key for independent verification.
---

# P2S Handoff (Claude Code)

In PowerShell, set `$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'`. If it is missing, stop and request user-level installation; do not use npm or modify PATH. Create `report.json` with numbered items, changed files, base/current HEAD, test commands and exit codes, unrun checks, risks, `documentImpact`, `memoryCandidate`, and `memoryReasons`. Set `lifecycleState` to `handoff-pending`, or to `blocked`/`paused` only when retaining a claim. Run `& $P2S --repo <repository-root> handoff --work-key <key> --report <report.json> --token <owner-token>`; `--keep-claim` requires the latter lifecycle values. Do not treat partial tests as terminal; leave completion to `& $P2S --repo <repository-root> consume` and independently verified finalization.
