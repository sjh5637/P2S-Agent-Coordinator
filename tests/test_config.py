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
