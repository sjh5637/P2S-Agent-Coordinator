---
name: p2s-coordination-doctor
description: Use when Claude Code needs a read-only diagnosis of P2S coordination state or installation.
---

# P2S Coordination Doctor (Claude Code)

In PowerShell, set `$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'`. If it is missing, stop and request user-level installation; do not use npm or modify PATH. Run `& $P2S --repo <repository-root> doctor` or `& $P2S --repo <repository-root> doctor --json`; include `--setup` for installation diagnostics. Report inconsistencies without manual state edits. For repair, create a plan with `& $P2S --repo <repository-root> setup --mode repair`, show its plan-id, and apply only after explicit user approval.
