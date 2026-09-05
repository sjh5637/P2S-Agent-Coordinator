---
name: p2s-coordination-start
description: Use when Codex starts a substantive task that needs bounded context and advisory coordination.
---

# P2S Coordination Start (Codex)

1. Run `p2s-coord context --path <planned-repository-path>` and read only `READ ALWAYS`; retrieve only selected Work-Key details instead of every ledger, memory, archive, or legacy log.
2. For a documented change run `p2s-coord docs-route --change-type <type> --intent <summary> --path <repository-path>` and read `READ NOW` only.
3. Claim before edits when the configured threshold applies (default: two or more code files, shared contract/game logic/data rule, or 30+ minutes): `p2s-coord claim --work-key <key> --agent codex --path <path> --summary <summary>`. Keep the returned owner token only for renew/release/handoff. Claims are advisory in one checkout; use a Git worktree for isolation.
4. Never read archive or the full legacy log unless the selected Work-Key is a legacy item.

If a claim overlaps, wait, coordinate, or isolate; never overwrite another agent's scope.
