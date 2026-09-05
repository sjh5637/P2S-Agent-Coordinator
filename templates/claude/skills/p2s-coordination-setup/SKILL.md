---
name: p2s-coordination-setup
description: Use when Claude Code must prepare, adopt, or repair a local P2S coordination workspace.
---

# P2S Coordination Setup (Claude Code)

Run `p2s-coord setup --mode new|adopt|repair` as a read-only planning step. Show the `plan-id` and wait for explicit user approval before repeating it with `--apply <plan-id>`. Then run `p2s-coord doctor --setup`. Do not hand-edit coordination state; setup does not claim work or consume it.
