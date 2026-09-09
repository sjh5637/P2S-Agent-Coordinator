import json
import os
from pathlib import Path

import pytest

from p2s_coord.config import default_config, validate_config
from p2s_coord.errors import ConfigError, PlanChangedError
from p2s_coord.markers import END_MARKER, START_MARKER
from p2s_coord.planning import FileMutation, MutationPlan, apply_plan
from p2s_coord.setup_service import build_setup_plan


def _symlink_or_skip(target: Path, link: Path, *, directory: bool = True) -> None:
    try:
        link.symlink_to(target, target_is_directory=directory)
    except OSError as error:
        if os.name == "nt" and getattr(error, "winerror", None) == 1314:
            pytest.skip("Windows symlink privilege is unavailable")
        raise


def test_plan_id_distinguishes_missing_from_existing_empty_target(tmp_path: Path) -> None:
    missing = MutationPlan.create(
        tmp_path, (FileMutation.capture(tmp_path, "target.txt", "after"),), {}
    )
    (tmp_path / "target.txt").write_bytes(b"")
    empty = MutationPlan.create(
        tmp_path, (FileMutation.capture(tmp_path, "target.txt", "after"),), {}
    )

    assert missing.plan_id != empty.plan_id


def test_plan_rejects_symlink_aliases_to_the_same_target(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    (real / "target.txt").write_text("before", encoding="utf-8")
    _symlink_or_skip(real, tmp_path / "alias")

    first = FileMutation.capture(tmp_path, "real/target.txt", "one")
    second = FileMutation.capture(tmp_path, "alias/target.txt", "two")

    with pytest.raises(ValueError, match="duplicate"):
        MutationPlan.create(tmp_path, (first, second), {})


def test_plan_rejects_symlink_escape(tmp_path: Path) -> None:
    _symlink_or_skip(tmp_path.parent, tmp_path / "escape")

    with pytest.raises(ValueError, match="repository-relative"):
        FileMutation.capture(tmp_path, "escape/outside.txt", "nope")


def test_apply_revalidates_symlink_target_immediately_before_write(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    (first / "target.txt").write_text("same", encoding="utf-8")
    (second / "target.txt").write_text("same", encoding="utf-8")
    link = tmp_path / "link"
    _symlink_or_skip(first, link)
    plan = MutationPlan.create(
        tmp_path, (FileMutation.capture(tmp_path, "link/target.txt", "after"),), {}
    )
    link.unlink()
    _symlink_or_skip(second, link)

    with pytest.raises(PlanChangedError, match="changed after planning"):
        apply_plan(plan)

    assert (first / "target.txt").read_text(encoding="utf-8") == "same"
    assert (second / "target.txt").read_text(encoding="utf-8") == "same"


def test_rollback_restores_canonical_target_after_symlink_alias_swap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    canonical = tmp_path / "canonical"
    decoy = tmp_path / "decoy"
    canonical.mkdir()
    decoy.mkdir()
    (canonical / "target.txt").write_text("canonical before", encoding="utf-8")
    (decoy / "target.txt").write_text("decoy before", encoding="utf-8")
    alias = tmp_path / "alias"
    _symlink_or_skip(canonical, alias)
    plan = MutationPlan.create(
        tmp_path,
        (
            FileMutation.capture(tmp_path, "alias/target.txt", "canonical after"),
            FileMutation.capture(tmp_path, "second.txt", "second after"),
        ),
        {},
    )
    from p2s_coord import planning

    original = planning.atomic_write_text
    calls = 0

    def swap_alias_then_fail(path: Path, text: str, **kwargs) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            original(path, text, **kwargs)
            alias.unlink()
            _symlink_or_skip(decoy, alias)
            return
        raise OSError("second write failed")

    monkeypatch.setattr(planning, "atomic_write_text", swap_alias_then_fail)

    with pytest.raises(OSError, match="second write failed"):
        apply_plan(plan)

    assert (canonical / "target.txt").read_text(encoding="utf-8") == "canonical before"
    assert (decoy / "target.txt").read_text(encoding="utf-8") == "decoy before"


def test_rollback_removes_only_new_empty_parent_directories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    preserved = tmp_path / "preserved"
    preserved.mkdir()
    (preserved / "keep.txt").write_text("keep", encoding="utf-8")
    plan = MutationPlan.create(
        tmp_path,
        (
            FileMutation.capture(tmp_path, "new/deep/first.txt", "first"),
            FileMutation.capture(tmp_path, "preserved/second.txt", "second"),
        ),
        {},
    )
    from p2s_coord import planning

    original = planning.atomic_write_text
    calls = 0

    def fail_second(path: Path, text: str, **kwargs) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("second write failed")
        original(path, text, **kwargs)

    monkeypatch.setattr(planning, "atomic_write_text", fail_second)

    with pytest.raises(OSError, match="second write failed"):
        apply_plan(plan)

    assert not (tmp_path / "new").exists()
    assert (preserved / "keep.txt").read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize("mode, expected_state", [("adopt", "transition"), ("repair", "legacy-active")])
def test_setup_preserves_crlf_and_writes_mode_aware_root_instructions(
    tmp_path: Path, mode: str, expected_state: str
) -> None:
    original = b"before\r\n" + START_MARKER.encode() + b"\r\nold\r\n" + END_MARKER.encode() + b"\r\nafter\r\n"
    (tmp_path / "AGENTS.md").write_bytes(original)
    (tmp_path / "CLAUDE.md").write_bytes(b"claude\r\n")

    plan = build_setup_plan(tmp_path, mode)
    apply_plan(plan)

    agents = (tmp_path / "AGENTS.md").read_bytes()
    assert b"before\r\n" in agents and b"after\r\n" in agents
    assert b"\n" not in agents.replace(b"\r\n", b"")
    text = agents.decode("utf-8")
    assert f"P2S mode: {expected_state}" in text
    assert "$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\\bin\\p2s-coord.cmd'" in text
    assert "& $P2S --repo . context --path ." in text
    assert str(tmp_path.resolve()) not in text
    assert "implementer" in text.lower() and "handoff" in text.lower()
    assert "Claude" in text and "consume" in text and "finalize" in text
    config = json.loads((tmp_path / ".agent-coordination/config.json").read_text(encoding="utf-8"))
    assert config["rootInstructionPaths"] == ["AGENTS.md", "CLAUDE.md"]


@pytest.mark.parametrize("legacy_state", ["legacy-active", "transition", "p2s-active"])
def test_repair_marker_reflects_preserved_config_legacy_state(
    tmp_path: Path, legacy_state: str
) -> None:
    (tmp_path / "CLAUDE.md").write_text("existing\n", encoding="utf-8")
    config_path = tmp_path / ".agent-coordination" / "config.json"
    config_path.parent.mkdir()
    config = default_config()
    config["legacy"]["state"] = legacy_state
    config_path.write_text(json.dumps(config), encoding="utf-8")

    plan = build_setup_plan(tmp_path, "repair")
    marker = next(item.after_text for item in plan.mutations if item.relative_path == "CLAUDE.md")

    assert f"P2S mode: {legacy_state}" in marker


def test_new_mode_merges_managed_roots_into_custom_root_instruction_paths(
    tmp_path: Path,
) -> None:
    config_path = tmp_path / ".agent-coordination" / "config.json"
    config_path.parent.mkdir()
    config = default_config()
    config["rootInstructionPaths"] = ["custom.md", "AGENTS.md"]
    config_path.write_text(json.dumps(config), encoding="utf-8")

    plan = build_setup_plan(tmp_path, "new")
    replacement = next(
        item.after_text
        for item in plan.mutations
        if item.relative_path == ".agent-coordination/config.json"
    )

    assert json.loads(replacement)["rootInstructionPaths"] == [
        "custom.md", "AGENTS.md", "CLAUDE.md"
    ]


@pytest.mark.parametrize("field", ["rootInstructionPaths", "documentRoutes"])
@pytest.mark.parametrize("invalid_value", [None, "wrong-type"])
def test_setup_replaces_config_with_missing_or_wrong_collection_without_key_error(
    tmp_path: Path, field: str, invalid_value: object
) -> None:
    config_path = tmp_path / ".agent-coordination" / "config.json"
    config_path.parent.mkdir()
    config = default_config()
    if invalid_value is None:
        config.pop(field)
    else:
        config[field] = invalid_value
    config_path.write_text(json.dumps(config), encoding="utf-8")

    plan = build_setup_plan(tmp_path, "repair")
    replacement = next(
        item.after_text
        for item in plan.mutations
        if item.relative_path == ".agent-coordination/config.json"
    )

    assert field in plan.metadata["configReplacementReason"]
    assert isinstance(json.loads(replacement)[field], list)


def test_setup_revalidates_generated_config_before_planning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    index = tmp_path / "development_guidelines" / "developer_guidelines_index.md"
    index.parent.mkdir()
    index.write_text("# index\n", encoding="utf-8")
    from p2s_coord import setup_service

    monkeypatch.setattr(
        setup_service,
        "_routes",
        lambda: [{"match": "obsolete", "read": [index.relative_to(tmp_path).as_posix()]}],
    )

    with pytest.raises(ConfigError, match="changeType"):
        build_setup_plan(tmp_path, "new")


def test_setup_preserves_custom_routes_and_semantically_appends_missing_candidates(
    tmp_path: Path,
) -> None:
    index = tmp_path / "development_guidelines" / "developer_guidelines_index.md"
    index.parent.mkdir()
    index.write_text("# index\n", encoding="utf-8")
    config_path = tmp_path / ".agent-coordination" / "config.json"
    config_path.parent.mkdir()
    config = default_config()
    custom = {
        "changeType": "custom",
        "pathGlobs": ["src/**"],
        "read": ["development_guidelines/developer_guidelines_index.md"],
        "priority": 7,
        "updateWhen": "contracts change",
        "verificationProfile": "contract-change",
    }
    existing_ui = {
        "changeType": "ui",
        "pathGlobs": ["**"],
        "read": ["development_guidelines/developer_guidelines_index.md"],
        "priority": 1,
        "updateWhen": "declared",
        "verificationProfile": "targeted-change",
    }
    config["documentRoutes"] = [custom, existing_ui]
    config_path.write_text(json.dumps(config), encoding="utf-8")

    first = build_setup_plan(tmp_path, "repair")
    apply_plan(first)
    first_bytes = config_path.read_bytes()
    actual = json.loads(first_bytes)
    assert actual["documentRoutes"][0] == custom
    assert sum(route["changeType"] == "ui" for route in actual["documentRoutes"]) == 1
    assert [route["changeType"] for route in actual["documentRoutes"][1:]] == [
        "ui", "domain-logic", "data-contract", "security-rule", "documentation"
    ]

    apply_plan(build_setup_plan(tmp_path, "repair"))
    assert config_path.read_bytes() == first_bytes


@pytest.mark.parametrize(
    "route",
    [
        "not-an-object",
        {"match": "ui", "read": ["guide.md"], "verificationProfile": "targeted-change"},
        {"changeType": "", "pathGlobs": ["**"], "read": ["guide.md"], "priority": 1, "updateWhen": "x", "verificationProfile": "targeted-change"},
        {"changeType": "ui", "pathGlobs": [], "read": ["guide.md"], "priority": 1, "updateWhen": "x", "verificationProfile": "targeted-change"},
        {"changeType": "ui", "pathGlobs": ["../**"], "read": ["guide.md"], "priority": 1, "updateWhen": "x", "verificationProfile": "targeted-change"},
        {"changeType": "ui", "pathGlobs": ["**"], "read": [], "priority": 1, "updateWhen": "x", "verificationProfile": "targeted-change"},
        {"changeType": "ui", "pathGlobs": ["**"], "read": ["guide.md"], "priority": True, "updateWhen": "x", "verificationProfile": "targeted-change"},
        {"changeType": "ui", "pathGlobs": ["**"], "read": ["guide.md"], "priority": 1, "updateWhen": "", "verificationProfile": "targeted-change"},
        {"changeType": "ui", "pathGlobs": ["**"], "read": ["guide.md"], "priority": 1, "updateWhen": "x", "verificationProfile": "unknown"},
    ],
)
def test_config_rejects_invalid_or_incomplete_document_route(route: object) -> None:
    config = default_config()
    config["documentRoutes"] = [route]

    with pytest.raises(ConfigError):
        validate_config(config)


def test_setup_preserves_invalid_existing_ledger_and_reports_diagnostics(tmp_path: Path) -> None:
    ledger = tmp_path / ".agent-coordination" / "ledger.md"
    ledger.parent.mkdir()
    original = b"project-owned ledger\r\n"
    ledger.write_bytes(original)

    plan = build_setup_plan(tmp_path, "adopt")
    apply_plan(plan)

    assert ledger.read_bytes() == original
    unresolved = tuple(str(item).lower() for item in plan.metadata["unresolved"])
    assert any("ledger" in item for item in unresolved)
    assert any("root" in item for item in unresolved)


def test_current_install_guides_use_absolute_launcher_and_safe_recovery_flow() -> None:
    repository = Path(__file__).resolve().parents[1]
    launcher = "$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\\bin\\p2s-coord.cmd'"
    guides = {
        "english readme": repository / "README.md",
        "korean readme": repository / "README.ko.md",
        "korean first-use guide": repository / "docs/guides/first-use-after-install.ko.md",
        "jetbrains prompts": repository / "docs/guides/jetbrains-ide-install-prompts.ko.md",
    }

    for name, path in guides.items():
        text = path.read_text(encoding="utf-8")
        assert launcher in text, name
        assert "PATH" in text, name
        assert "-Recover" in text, name

    jetbrains = guides["jetbrains prompts"].read_text(encoding="utf-8")
    assert "recoverable-partial" in jetbrains
    assert "자동 복구하지 말고" in jetbrains
    assert "configure --selection" in jetbrains

    first_use = guides["korean first-use guide"].read_text(encoding="utf-8")
    assert "CONFIG_BASELINE" in first_use
    assert "configure --selection" in first_use
