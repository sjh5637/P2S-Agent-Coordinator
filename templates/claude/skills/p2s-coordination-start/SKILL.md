---
name: p2s-coordination-start
description: Use when Claude Code starts a substantive task that needs bounded context and advisory coordination.
---

# P2S Coordination Start (Claude Code)

Run `p2s-coord context --path <planned-repository-path>` and read only `READ ALWAYS`; retrieve only selected Work-Key details. For a documented change, run `p2s-coord docs-route --change-type <type> --intent <summary> --path <path>` and read `READ NOW` only. Claim before edits at the configured threshold (default: two code files, shared contract/game logic/data rule, or 30+ minutes): `p2s-coord claim --work-key <key> --agent claude --path <path> --summary <summary>`. Keep the returned owner token for claim lifecycle commands. Claims are advisory in one checkout; use a Git worktree for isolation. Never read archive or the full legacy log unless the selected Work-Key is legacy.
