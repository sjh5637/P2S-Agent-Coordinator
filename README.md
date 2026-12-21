# P2S Agent Coordinator

[한국어](README.ko.md)

## Windows MCP

[Development source and regression test](windows/README.md) · The installer below uses the published release.

For a Windows project using Codex, Claude Code, or OpenCode, follow the installation instructions on the [latest Windows MCP release](https://github.com/sjh5637/P2S-Agent-Coordinator/releases/latest). The installer adds the `p2s-agent-coordinator` server to the project's settings.

## Git skill

`p2s-agents-coordinator` is a small, text-only agent skill. It helps coding agents (Claude Code, Codex, OpenCode) work on the same project without undoing each other's work.

- **Hand-off (relay).** When one agent hits a limit and another takes over, the new agent keeps what you or the previous agent changed on purpose. The hand-off note (`HANDOFF.md`) is one page, rewritten each time, so it never grows.
- **Busy marks.** When several agents work in the same folder at once, each marks the files it is editing, the others skip or wait, and the mark is removed when done. It is a short-lived state table, not a log.

The Git skill uses no server or database. You need `git`; Node.js is only for the one-line install.

## Install the Git skill

Run in the top folder of your project:

```text
npx -y skills@1.9.0 add sjh5637/P2S-Agent-Coordinator -s p2s-agents-coordinator -a universal claude-code -y
```

Pick the agents you use (see [skill/INSTALL.ko.md](skill/INSTALL.ko.md)), then restart them. Usage is in [skill/README.md](skill/README.md).

## What was tested

Tested with Claude Code, OpenCode (DeepSeek V4.1 Flash, GLM-5.3) and Codex CLI, on fake projects on Windows 11. Other agents may install but are untested. Results with counts are in `experiments/`. Docs are mostly Korean.

## License

[MIT](LICENSE)

## Layout

| Path | What |
|---|---|
| `skill/` | the skill and its install guide |
| `experiments/` | test scripts and results |
| `docs/` | design notes |
| `research/` | earlier research notes |
