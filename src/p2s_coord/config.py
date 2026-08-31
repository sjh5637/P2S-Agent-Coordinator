import json
from pathlib import Path, PureWindowsPath
from typing import Any

from .errors import ConfigError


def default_config() -> dict[str, Any]:
    return {
        "schemaVersion": 1,
        "coordinationVersion": "1.0.0",
        "rootInstructionPaths": [],
        "documentRoutes": [],
        "verificationProfiles": {
            "read-only": {"requiredCommands": []},
            "targeted-change": {"requiredCommands": []},
            "contract-change": {"requiredCommands": []},
            "repository-policy": {"requiredCommands": []},
        },
        "claimPolicy": {
            "requiredWhenFileCountAtLeast": 2,
            "requiredChangeTypes": ["domain-logic", "data-contract", "security-rule"],
            "requiredWhenEstimatedMinutesAtLeast": 30,
            "defaultTtlMinutes": 120,
        },
        "memoryPolicy": "durable-decisions-only",
        "legacy": {"state": "legacy-active"},
        "outputBudget": {
            "contextBytes": 8192,
            "activeRecordLimit": 20,
            "activeSummaryCharacters": 120,
            "conditionalDocumentLimit": 3,
        },
    }


def _validate_relative_paths(paths: list[str]) -> None:
    for path in paths:
        if not isinstance(path, str) or Path(path).is_absolute() or PureWindowsPath(path).is_absolute() or ".." in Path(path).parts:
            raise ConfigError("Paths must be repository-relative")


def validate_config(config: dict[str, Any]) -> dict[str, Any]:
    if config.get("schemaVersion") != 1:
        raise ConfigError("schemaVersion must be 1")
    if config.get("coordinationVersion") != "1.0.0":
        raise ConfigError("coordinationVersion must be 1.0.0")

    root_instruction_paths = config.get("rootInstructionPaths", [])
    if not isinstance(root_instruction_paths, list):
        raise ConfigError("rootInstructionPaths must be a list")
    _validate_relative_paths(root_instruction_paths)

    profiles = config.get("verificationProfiles", {})
    if not isinstance(profiles, dict):
        raise ConfigError("verificationProfiles must be an object")
    routes = config.get("documentRoutes", [])
    if not isinstance(routes, list):
        raise ConfigError("documentRoutes must be a list")
    for route in routes:
        if not isinstance(route, dict):
            raise ConfigError("documentRoutes entries must be objects")
        read_paths = route.get("read", [])
        if not isinstance(read_paths, list):
            raise ConfigError("document route read paths must be a list")
        _validate_relative_paths(read_paths)
        profile = route.get("verificationProfile")
        if profile not in profiles:
            raise ConfigError("document route verificationProfile must exist in verificationProfiles")

    output_budget = config.get("outputBudget", {})
    if output_budget.get("contextBytes") != 8192:
        raise ConfigError("outputBudget.contextBytes must be 8192")
    if output_budget.get("activeRecordLimit") != 20:
        raise ConfigError("outputBudget.activeRecordLimit must be 20")
    return config


def load_config(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigError(f"Unable to load configuration: {error}") from error
    if not isinstance(data, dict):
        raise ConfigError("Configuration must be an object")
    return validate_config(data)
