import json
from pathlib import Path

import pytest

from p2s_coord.planning import apply_plan
from p2s_coord.setup_service import build_setup_plan


def test_build_setup_plan_is_read_only_and_new_mode_targets_both_root_files(tmp_path: Path) -> None:
    plan = build_setup_plan(tmp_path, "new")

    assert not list(tmp_path.rglob("*"))
    assert {mutation.relative_path for mutation in plan.mutations} >= {
        "AGENTS.md",
        "CLAUDE.md",
        ".agent-coordination/config.json",
        ".agent-coordination/.gitignore",
        ".agent-coordination/ledger.md",
    }
    assert plan.metadata["mode"] == "new"
    assert plan.metadata["legacyState"] == "p2s-active"
    assert plan.metadata["markerPreview"]


def test_adopt_plan_preserves_existing_content_and_transitions_legacy_state(tmp_path: Path) -> None:
    agents = tmp_path / "AGENTS.md"
    agents.write_text("# Existing instructions\n", encoding="utf-8")

    plan = build_setup_plan(tmp_path, "adopt")
    apply_plan(plan)

    config = json.loads((tmp_path / ".agent-coordination/config.json").read_text())
    assert agents.read_text(encoding="utf-8").startswith("# Existing instructions\n")
    assert config["legacy"]["state"] == "transition"
    assert plan.metadata["rootInstructionCandidates"] == ("AGENTS.md",)


def test_repair_plan_preserves_valid_config_and_invalid_config_reason(tmp_path: Path) -> None:
    config_path = tmp_path / ".agent-coordination" / "config.json"
    config_path.parent.mkdir()
    valid = {
        "schemaVersion": 1,
        "coordinationVersion": "1.0.0",
        "rootInstructionPaths": [],
        "documentRoutes": [],
        "verificationProfiles": {name: {"requiredCommands": []} for name in ("read-only", "targeted-change", "contract-change", "repository-policy")},
        "outputBudget": {"contextBytes": 8192, "activeRecordLimit": 20, "activeSummaryCharacters": 120, "conditionalDocumentLimit": 3},
        "legacy": {"state": "p2s-active"},
    }
    config_path.write_text(json.dumps(valid), encoding="utf-8")

    preserved = build_setup_plan(tmp_path, "repair")
    config_mutation = next(item for item in preserved.mutations if item.relative_path.endswith("config.json"))
    preserved_config = json.loads(config_mutation.after_text)
    assert preserved_config["legacy"] == valid["legacy"]
    assert preserved_config["rootInstructionPaths"] == ["CLAUDE.md"]
    assert preserved.metadata["configReplacementReason"] is None

    config_path.write_text("not json", encoding="utf-8")
    replaced = build_setup_plan(tmp_path, "repair")
    assert replaced.metadata["configReplacementReason"]


@pytest.mark.parametrize(
    ("mode", "state", "root_paths"),
    [
        ("adopt", "transition", ["CLAUDE.md"]),
        ("new", "p2s-active", ["AGENTS.md", "CLAUDE.md"]),
        ("repair", "p2s-active", ["CLAUDE.md"]),
    ],
)
def test_valid_config_applies_mode_and_sets_empty_managed_root_instruction_paths(
    tmp_path: Path, mode: str, state: str, root_paths: list[str]
) -> None:
    claude = tmp_path / "CLAUDE.md"
    claude.write_text("existing\n", encoding="utf-8")
    config_path = tmp_path / ".agent-coordination" / "config.json"
    config_path.parent.mkdir()
    config_path.write_text(json.dumps(valid_config("p2s-active")), encoding="utf-8")

    plan = build_setup_plan(tmp_path, mode)
    apply_plan(plan)
    actual = json.loads(config_path.read_text(encoding="utf-8"))

    assert actual["legacy"]["state"] == state
    assert actual["rootInstructionPaths"] == root_paths


def test_guideline_routes_and_gitignore_merge_preserve_existing_files(tmp_path: Path) -> None:
    index = tmp_path / "development_guidelines" / "developer_guidelines_index.md"
    index.parent.mkdir()
    index.write_text("# index\n", encoding="utf-8")
    runtime_ignore = tmp_path / ".agent-coordination" / ".gitignore"
    runtime_ignore.parent.mkdir()
    runtime_ignore.write_text("cache/\nruntime/\n", encoding="utf-8")
    ledger = runtime_ignore.parent / "ledger.md"
    ledger.write_text("existing ledger\n", encoding="utf-8")

    plan = build_setup_plan(tmp_path, "new")
    apply_plan(plan)
    config = json.loads((runtime_ignore.parent / "config.json").read_text(encoding="utf-8"))

    assert config["documentRoutes"] == [
        {"changeType": "ui", "pathGlobs": ["**"], "read": ["development_guidelines/developer_guidelines_index.md"], "verificationProfile": "targeted-change", "priority": 1, "updateWhen": "declared"},
        {"changeType": "domain-logic", "pathGlobs": ["**"], "read": ["development_guidelines/developer_guidelines_index.md"], "verificationProfile": "contract-change", "priority": 1, "updateWhen": "declared"},
        {"changeType": "data-contract", "pathGlobs": ["**"], "read": ["development_guidelines/developer_guidelines_index.md"], "verificationProfile": "contract-change", "priority": 1, "updateWhen": "declared"},
        {"changeType": "security-rule", "pathGlobs": ["**"], "read": ["development_guidelines/developer_guidelines_index.md"], "verificationProfile": "contract-change", "priority": 1, "updateWhen": "declared"},
        {"changeType": "documentation", "pathGlobs": ["**"], "read": ["development_guidelines/developer_guidelines_index.md"], "verificationProfile": "repository-policy", "priority": 1, "updateWhen": "declared"},
    ]
    assert runtime_ignore.read_text(encoding="utf-8") == "cache/\nruntime/\n"
    assert ledger.read_text(encoding="utf-8") == "existing ledger\n"


def test_malformed_legacy_is_repaired_without_crashing(tmp_path: Path) -> None:
    config_path = tmp_path / ".agent-coordination" / "config.json"
    config_path.parent.mkdir()
    broken = valid_config("p2s-active")
    broken["legacy"] = []
    config_path.write_text(json.dumps(broken), encoding="utf-8")

    plan = build_setup_plan(tmp_path, "repair")

    assert plan.metadata["configReplacementReason"]


def valid_config(state: str) -> dict:
    return {
        "schemaVersion": 1, "coordinationVersion": "1.0.0", "rootInstructionPaths": [], "documentRoutes": [],
        "verificationProfiles": {name: {"requiredCommands": []} for name in ("read-only", "targeted-change", "contract-change", "repository-policy")},
        "outputBudget": {"contextBytes": 8192, "activeRecordLimit": 20, "activeSummaryCharacters": 120, "conditionalDocumentLimit": 3},
        "legacy": {"state": state},
    }
