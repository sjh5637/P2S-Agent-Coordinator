# P2S Agent Coordinator

Local-first coordination for Codex and Claude Code. It provides a shared `p2s-coord` CLI, a Codex plugin, and Claude Code skill templates.

## Windows installation

Run `pwsh -NoProfile -File scripts/install.ps1`. It installs the runtime under `%USERPROFILE%\.p2s-agent-coordinator`, six Claude skills under `%USERPROFILE%\.claude\skills`, and the Codex plugin under `%USERPROFILE%\.codex\plugins\p2s-agent-coordination`.

The installer prints a manual PATH suggestion but never changes PATH. Run `pwsh -NoProfile -File scripts/uninstall.ps1` to remove only these owned installation paths; project coordination records are never touched.
