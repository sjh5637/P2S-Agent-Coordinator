---
name: p2s-coordination-start
description: Use when Codex starts a substantive task that needs bounded context and advisory coordination.
---

# P2S Coordination Start (Codex)

In PowerShell, set `$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'`. If it is missing, stop and request user-level installation; do not use npm or modify PATH.

1. Run `& $P2S --repo <repository-root> context --path <planned-repository-path>` and read only `READ ALWAYS`; retrieve only selected Work-Key details instead of every ledger, memory, archive, or legacy log.
2. For a documented change run `& $P2S --repo <repository-root> docs-route --change-type <type> --intent <summary> --path <repository-path>` and read `READ NOW` only.
3. Claim before edits when the configured threshold applies (default: two or more code files, shared contract/game logic/data rule, or 30+ minutes): `& $P2S --repo <repository-root> claim --work-key <key> --agent codex --path <path> --summary <summary>`. Keep the returned owner token only for renew/release/handoff. Claims are advisory in one checkout; use a Git worktree for isolation.
4. Never read archive or the full legacy log unless the selected Work-Key is a legacy item.

If a claim overlaps, wait, coordinate, or isolate; never overwrite another agent's scope.
