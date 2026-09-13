import json
from pathlib import Path


ROOT = Path(__file__).parents[1]
CODEX_SKILLS = {
    "p2s-coordination-setup",
    "p2s-coordination-start",
    "p2s-coordination-docs-route",
    "p2s-coordination-handoff",
    "p2s-coordination-doctor",
}
CLAUDE_SKILLS = CODEX_SKILLS | {"p2s-coordination-consume"}


def _skill_texts(root: Path) -> dict[str, str]:
    return {
        path.parent.name: path.read_text(encoding="utf-8")
        for path in root.glob("*/SKILL.md")
    }


def test_codex_plugin_manifest_has_required_current_schema_metadata() -> None:
    manifest = json.loads(
        (ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    assert manifest["name"] == "p2s-agent-coordination"
    assert manifest["version"] == "1.0.2"
    assert manifest["description"] == "Local-first coordination for Codex and Claude Code"
    assert manifest["author"] == {"name": "P2S"}
    assert manifest["skills"] == "./skills/"
    interface = manifest["interface"]
    assert interface["displayName"] == "P2S Agent Coordination"
    assert interface["capabilities"] == ["skills"]
    assert interface["defaultPrompt"]


def test_skill_roles_are_complete_and_codex_excludes_consume() -> None:
    codex = _skill_texts(ROOT / "skills")
    claude = _skill_texts(ROOT / "templates" / "claude" / "skills")
    assert set(codex) == CODEX_SKILLS
    assert set(claude) == CLAUDE_SKILLS
    assert "p2s-coordination-consume" not in codex


def test_every_skill_is_compact_and_points_to_cli() -> None:
    roots = (ROOT / "skills", ROOT / "templates" / "claude" / "skills")
    texts = {
        name: text
        for root in roots
        for name, text in _skill_texts(root).items()
    }
    assert len(list((ROOT / "skills").glob("*/SKILL.md"))) == 5
    assert len(list((ROOT / "templates/claude/skills").glob("*/SKILL.md"))) == 6
    for text in texts.values():
        assert text.startswith("---\nname:")
        assert "description:" in text
        assert "$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\\bin\\p2s-coord.cmd'" in text
        assert "& $P2S --repo <repository-root>" in text
        assert "Run `p2s-coord" not in text
        assert len(text.encode("utf-8")) <= 4096


def test_role_boundaries_and_bounded_context_are_spelled_out() -> None:
    codex = _skill_texts(ROOT / "skills")
    claude = _skill_texts(ROOT / "templates" / "claude" / "skills")
    start = codex["p2s-coordination-start"]
    handoff = codex["p2s-coordination-handoff"]
    consume = claude["p2s-coordination-consume"]
    assert "context --path" in start
    assert "claim --work-key" in start
    assert "--agent codex" in start
    assert "owner token" in start
    assert "Never read archive" in start
    assert "lifecycleState" in handoff
    assert "handoff-pending" in handoff
    assert "blocked" in handoff
    assert "paused" in handoff
    assert "never call `finalize`" in handoff
    assert "Claude memory" in handoff
    assert "consume --work-key" in consume
    assert "finalize" in consume
    assert "Never delete legacy" in consume
