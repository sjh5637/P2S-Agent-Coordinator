---
name: p2s-coordination-handoff
description: Use when Claude Code must report one Work-Key for independent verification.
---

# P2S Handoff (Claude Code)

Create `report.json` with numbered items, changed files, base/current HEAD, test commands and exit codes, unrun checks, risks, `documentImpact`, `memoryCandidate`, and `memoryReasons`. Set `lifecycleState` to `handoff-pending`, or to `blocked`/`paused` only when retaining a claim. Run `p2s-coord handoff --work-key <key> --report <report.json> --token <owner-token>`; `--keep-claim` requires the latter lifecycle values. Do not treat partial tests as terminal; leave completion to `p2s-coord consume` and independently verified finalization.
