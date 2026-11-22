---
name: p2s-coordination-doctor
description: Use when Codex needs a read-only diagnosis of P2S coordination state or installation.
---

# P2S Coordination Doctor (Codex)

In PowerShell, set `$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'`. If it is missing, stop and request user-level installation; do not use npm or modify PATH. Run `& $P2S --repo <repository-root> doctor` or `& $P2S --repo <repository-root> doctor --json`; add `--setup` for installation diagnostics. Treat output as evidence, not permission to hand-edit state. Report inconsistencies and use `& $P2S --repo <repository-root> setup --mode repair` to make a read-only repair plan; apply only after user approval of its plan-id.
