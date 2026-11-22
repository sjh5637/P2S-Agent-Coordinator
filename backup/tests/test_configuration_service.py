import json
from pathlib import Path

import pytest

from p2s_coord.config import default_config, load_config
from p2s_coord.errors import ConfigError, PlanChangedError
from p2s_coord.planning import apply_plan


def write(repo: Path, relative: str, text: str) -> Path:
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def selection(repo: Path, payload: dict) -> Path:
    return write(repo, "selection.json", json.dumps(payload))


def configured_repo(git_repo: Path) -> Path:
    write(git_repo, "CLAUDE.md", "# instructions\n")
    write(
        git_repo,
        ".agent-coordination/config.json",
        json.dumps(default_config()),
    )
    return git_repo


def valid_selection() -> dict:
    return {
        "rootInstructionPaths": ["CLAUDE.md"],
        "documentRoutes": [],
        "verificationProfiles": {
            "targeted-change": {"requiredCommands": ["npm run lint"]}
        },
        "documentRoutesReviewed": True,
    }


def test_configuration_plan_is_read_only_until_matching_apply(git_repo: Path) -> None:
    from p2s_coord.configuration_service import build_configuration_plan, readiness

    repo = configured_repo(git_repo)
    config_path = repo / ".agent-coordination/config.json"
    before = config_path.read_bytes()

    plan = build_configuration_plan(repo, selection(repo, valid_selection()))

    assert config_path.read_bytes() == before
    assert plan.metadata["readinessBefore"] == "baseline"
    assert plan.metadata["readinessAfter"] == "ready"
    apply_plan(plan)
    assert readiness(load_config(config_path)) == "ready"
    assert load_config(config_path)["verificationProfiles"]["targeted-change"] == {
        "requiredCommands": ["npm run lint"]
    }


@pytest.mark.parametrize(
    "payload",
    [
        {**valid_selection(), "rootInstructionPaths": ["../outside.md"]},
        {**valid_selection(), "verificationProfiles": {"unknown": {"requiredCommands": ["npm test"]}}},
        {**valid_selection(), "verificationProfiles": {"targeted-change": {"requiredCommands": ["npm test", "npm test"]}}},
    ],
)
def test_configuration_plan_rejects_unsafe_or_ambiguous_selection(git_repo: Path, payload: dict) -> None:
    from p2s_coord.configuration_service import build_configuration_plan

    repo = configured_repo(git_repo)

    with pytest.raises(ConfigError):
        build_configuration_plan(repo, selection(repo, payload))


def test_configuration_plan_rejects_stale_config_before_apply(git_repo: Path) -> None:
    from p2s_coord.configuration_service import build_configuration_plan

    repo = configured_repo(git_repo)
    config_path = repo / ".agent-coordination/config.json"
    plan = build_configuration_plan(repo, selection(repo, valid_selection()))
    config_path.write_text("{\"drift\": true}\n", encoding="utf-8")

    with pytest.raises(PlanChangedError):
        apply_plan(plan)
