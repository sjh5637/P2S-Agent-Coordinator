import json

import pytest

from p2s_coord.config import default_config, load_config
from p2s_coord.errors import ConfigError


def test_default_config_has_required_coordination_defaults() -> None:
    config = default_config()

    assert config["schemaVersion"] == 1
    assert config["coordinationVersion"] == "1.0.0"
    assert config["legacy"]["state"] == "legacy-active"
    assert config["claimPolicy"]["defaultTtlMinutes"] == 120
    assert config["outputBudget"] == {
        "contextBytes": 8192,
        "activeRecordLimit": 20,
        "activeSummaryCharacters": 120,
        "conditionalDocumentLimit": 3,
    }


def test_load_config_rejects_absolute_root_instruction_path(tmp_path) -> None:
    path = tmp_path / "p2s-coord.json"
    config = default_config()
    config["rootInstructionPaths"] = ["C:/private/CLAUDE.md"]
    path.write_text(json.dumps(config), encoding="utf-8")

    with pytest.raises(ConfigError, match="repository-relative"):
        load_config(path)


@pytest.mark.parametrize("root_instruction_path", [r"\outside", "D:outside"])
def test_load_config_rejects_windows_rooted_or_drive_relative_paths(
    tmp_path, root_instruction_path
) -> None:
    path = tmp_path / "p2s-coord.json"
    config = default_config()
    config["rootInstructionPaths"] = [root_instruction_path]
    path.write_text(json.dumps(config), encoding="utf-8")

    with pytest.raises(ConfigError, match="repository-relative"):
        load_config(path)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("activeSummaryCharacters", 121),
        ("conditionalDocumentLimit", 4),
    ],
)
def test_validate_config_rejects_changed_fixed_output_budget_values(field, value) -> None:
    config = default_config()
    config["outputBudget"][field] = value

    with pytest.raises(ConfigError):
        load_config_data(config)


def test_validate_config_rejects_non_mapping_output_budget() -> None:
    config = default_config()
    config["outputBudget"] = []

    with pytest.raises(ConfigError):
        load_config_data(config)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("rootInstructionPaths", None),
        ("rootInstructionPaths", "CLAUDE.md"),
        ("documentRoutes", None),
        ("documentRoutes", {}),
    ],
)
def test_validate_config_requires_root_and_route_collections(field, value) -> None:
    config = default_config()
    if value is None:
        config.pop(field)
    else:
        config[field] = value

    with pytest.raises(ConfigError, match=field):
        load_config_data(config)


@pytest.mark.parametrize(
    "profile",
    ["read-only", "targeted-change", "contract-change", "repository-policy"],
)
def test_validate_config_requires_builtin_verification_profiles(profile) -> None:
    config = default_config()
    del config["verificationProfiles"][profile]

    with pytest.raises(ConfigError, match="verificationProfiles"):
        load_config_data(config)


def load_config_data(config):
    from p2s_coord.config import validate_config

    return validate_config(config)
