---
name: p2s-coordination-setup
description: Use when Claude Code must prepare, adopt, or repair a local P2S coordination workspace.
---

# P2S Coordination Setup (Claude Code)

In PowerShell, set `$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'`. If it is missing, stop and request user-level installation; do not use npm or modify PATH. Run `& $P2S --repo <repository-root> setup --mode new|adopt|repair` as a read-only planning step. Show the `plan-id` and wait for explicit user approval before repeating it with `--apply <plan-id>`. Then run `& $P2S --repo <repository-root> doctor --setup`. Do not hand-edit coordination state; setup does not claim work or consume it.
