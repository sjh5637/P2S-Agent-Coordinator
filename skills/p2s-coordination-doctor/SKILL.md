---
name: p2s-coordination-doctor
description: Use when Codex needs a read-only diagnosis of P2S coordination state or installation.
---

# P2S Coordination Doctor (Codex)

Run `p2s-coord doctor` or `p2s-coord doctor --json`; add `--setup` for installation diagnostics. Treat output as evidence, not permission to hand-edit state. Report inconsistencies and use `p2s-coord setup --mode repair` to make a read-only repair plan; apply only after user approval of its plan-id.
