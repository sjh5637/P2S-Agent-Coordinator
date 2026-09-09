---
name: p2s-coordination-handoff
description: Use when Codex must report one Work-Key for independent Claude verification.
---

# P2S Handoff (Codex)

In PowerShell, set `$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'`. If it is missing, stop and request user-level installation; do not use npm or modify PATH. Write `report.json` with numbered required items, changed files, base/current HEAD, test commands and exit codes, unrun or failed checks, risks, `documentImpact`, `memoryCandidate`, and `memoryReasons`. Run `& $P2S --repo <repository-root> handoff --work-key <key> --report <report.json> --token <owner-token>`.

Set report `lifecycleState` to `handoff-pending` for an ordinary handoff, or `blocked`/`paused` only with `--keep-claim`. If verification is incomplete, report partial/blocked rather than terminal. Codex must never call `finalize` and must never write Claude memory; stop after handoff for Claude's independent consume.
