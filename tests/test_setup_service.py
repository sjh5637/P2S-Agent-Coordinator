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
    assert plan.metadata["rootInstructionCandidates"] == ["AGENTS.md"]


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
    assert config_mutation.after_text == json.dumps(valid, ensure_ascii=False, indent=2) + "\n"
    assert preserved.metadata["configReplacementReason"] is None

    config_path.write_text("not json", encoding="utf-8")
    replaced = build_setup_plan(tmp_path, "repair")
    assert replaced.metadata["configReplacementReason"]
