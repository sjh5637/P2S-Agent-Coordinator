---
name: p2s-coordination-setup
description: Use when Codex must prepare, adopt, or repair a local P2S coordination workspace.
---

# P2S Coordination Setup (Codex)

Run `p2s-coord setup --mode new|adopt|repair` first. It is read-only: show the plan and `plan-id` to the user. Do not apply it until the user explicitly approves that exact plan. Then repeat it with `--apply <plan-id>` and run `p2s-coord doctor --setup`.

Report failures without hand-editing coordination state. This prepares collaboration; it does not claim work or consume a handoff.
