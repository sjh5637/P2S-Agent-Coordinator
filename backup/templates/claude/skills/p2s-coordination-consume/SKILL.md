---
name: p2s-coordination-consume
description: Use when Claude Code must independently verify one P2S Work-Key, update durable memory, and finalize safely.
---

# P2S Coordination Consume (Claude Code)

In PowerShell, set `$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'`. If it is missing, stop and request user-level installation; do not use npm or modify PATH.

1. Run `& $P2S --repo <repository-root> consume --work-key <key>` and read only that lineage and selected verification profile.
2. Independently compare current files, Git status, HEAD, and snapshot hashes; rerun every required command and record command, exit code, and time.
3. Under `durable-decisions-only`, update memory only for durable design/contract/user decisions, rules, or persistent risks; set disposition to `updated`, `not-required`, or `failed`.
4. Use terminal `& $P2S --repo <repository-root> finalize` only when every required item and snapshot/profile check passes. For partial work use `--verification partial` and `--next-lifecycle active|blocked`.

Never delete legacy sources: terminal finalization writes ledger and archive through the CLI.
