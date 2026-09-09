---
name: p2s-coordination-setup
description: Use when Codex must prepare, adopt, or repair a local P2S coordination workspace.
---

# P2S Coordination Setup (Codex)

In PowerShell, set `$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'`. If it is missing, stop and request user-level installation; do not use npm or modify PATH. Run `& $P2S --repo <repository-root> setup --mode new|adopt|repair` first. It is read-only: show the plan and `plan-id` to the user. Do not apply it until the user explicitly approves that exact plan. Then repeat it with `--apply <plan-id>` and run `& $P2S --repo <repository-root> doctor --setup`.

Report failures without hand-editing coordination state. This prepares collaboration; it does not claim work or consume a handoff.
