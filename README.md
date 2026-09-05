# P2S Agent Coordinator

Local-first coordination for Codex and Claude Code. It provides a shared `p2s-coord` CLI, a Codex plugin, and Claude Code skill templates.

## Windows installation

Run `pwsh -NoProfile -File scripts/install.ps1`. It installs the runtime under `%USERPROFILE%\.p2s-agent-coordinator`, six Claude skills under `%USERPROFILE%\.claude\skills`, and the Codex plugin under `%USERPROFILE%\.codex\plugins\p2s-agent-coordination`.

The installer prints a manual PATH suggestion but never changes PATH. Run `pwsh -NoProfile -File scripts/uninstall.ps1` to remove only these owned installation paths; project coordination records are never touched.

## Collaboration workflow

Run `p2s-coord setup --mode new|adopt|repair` first. It only creates a plan; review its `planId` and use `--apply <planId>` only after explicit approval. `adopt` preserves legacy sources and marks the repository as a migration transition. Use `detach` later to remove only P2S-managed markers.

Start substantive work with `p2s-coord context --path <path>`. Read its bounded `READ ALWAYS` output, then use `docs-route` only for the selected change type. A claim is required by the default policy for two or more code files, shared contract/game/data logic, or work expected to take 30 minutes or more. Claims are advisory within one checkout, not file locks; use a Git worktree for strong isolation.

Codex reports itemized evidence through `handoff` and never finalizes or writes Claude memory. Claude Code uses `consume` to independently compare Git/snapshots and rerun verification, then uses `finalize` for terminal or partial results. Context is capped at 8 KiB and document routing returns at most three conditional documents.
