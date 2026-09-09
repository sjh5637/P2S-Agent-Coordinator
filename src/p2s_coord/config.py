import json
from pathlib import Path, PureWindowsPath
from typing import Any

from .errors import ConfigError

COORDINATION_VERSION = "1.0.0"


_BUILTIN_PROFILES = {
    "read-only", "targeted-change", "contract-change", "repository-policy"
}


def default_config() -> dict[str, Any]:
    return {
        "schemaVersion": 1,
        "coordinationVersion": COORDINATION_VERSION,
        "rootInstructionPaths": [],
        "documentRoutes": [],
        "verificationProfiles": {
            "read-only": {"requiredCommands": []},
            "targeted-change": {"requiredCommands": []},
            "contract-change": {"requiredCommands": []},
            "repository-policy": {"requiredCommands": []},
        },
        "readiness": {
            "documentRoutesReviewed": False,
            "verificationProfilesReviewed": [],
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
        windows_path = PureWindowsPath(path) if isinstance(path, str) else None
        if (
            not isinstance(path, str)
            or not path.strip()
            or Path(path).is_absolute()
            or windows_path.root
            or windows_path.drive
            or ".." in Path(path).parts
            or ".." in windows_path.parts
        ):
            raise ConfigError("Paths must be repository-relative")


def validate_config(config: dict[str, Any]) -> dict[str, Any]:
    if config.get("schemaVersion") != 1:
        raise ConfigError("schemaVersion must be 1")
    if config.get("coordinationVersion") != COORDINATION_VERSION:
        raise ConfigError(f"coordinationVersion must be {COORDINATION_VERSION}")
    legacy = config.get("legacy", {})
    if not isinstance(legacy, dict) or legacy.get("state") not in {
        "legacy-active", "transition", "p2s-active"
    }:
        raise ConfigError("legacy.state must be a supported state")

    root_instruction_paths = config.get("rootInstructionPaths")
    if not isinstance(root_instruction_paths, list):
        raise ConfigError("rootInstructionPaths must be a list")
    _validate_relative_paths(root_instruction_paths)

    profiles = config.get("verificationProfiles")
    if not isinstance(profiles, dict):
        raise ConfigError("verificationProfiles must be an object")
    if not _BUILTIN_PROFILES.issubset(profiles):
        raise ConfigError("verificationProfiles must include all built-in profiles")
    for name, profile in profiles.items():
        if not isinstance(profile, dict):
            raise ConfigError("verification profile must be an object")
        commands = profile.get("requiredCommands")
        if not isinstance(commands, list) or any(
            not isinstance(command, str) or not command.strip()
            for command in commands
        ):
            raise ConfigError("verification profile requiredCommands must be strings")
        if len(set(commands)) != len(commands):
            raise ConfigError("verification profile requiredCommands must be unique")
    routes = config.get("documentRoutes")
    if not isinstance(routes, list):
        raise ConfigError("documentRoutes must be a list")
    for route in routes:
        if not isinstance(route, dict):
            raise ConfigError("documentRoutes entries must be objects")
        change_type = route.get("changeType")
        if not isinstance(change_type, str) or not change_type.strip():
            raise ConfigError("document route changeType must be a nonempty string")
        path_globs = route.get("pathGlobs")
        if not isinstance(path_globs, list) or not path_globs:
            raise ConfigError("document route pathGlobs must be a nonempty list")
        _validate_relative_paths(path_globs)
        read_paths = route.get("read")
        if not isinstance(read_paths, list) or not read_paths:
            raise ConfigError("document route read paths must be a nonempty list")
        _validate_relative_paths(read_paths)
        priority = route.get("priority")
        if isinstance(priority, bool) or not isinstance(priority, int):
            raise ConfigError("document route priority must be an integer")
        update_when = route.get("updateWhen")
        if not isinstance(update_when, str) or not update_when.strip():
            raise ConfigError("document route updateWhen must be a nonempty string")
        profile = route.get("verificationProfile")
        if profile not in profiles:
            raise ConfigError("document route verificationProfile must exist in verificationProfiles")

    readiness = config.get("readiness")
    if readiness is None:
        readiness = {
            "documentRoutesReviewed": False,
            "verificationProfilesReviewed": [],
        }
        config["readiness"] = readiness
    if not isinstance(readiness, dict):
        raise ConfigError("readiness must be an object")
    if not isinstance(readiness.get("documentRoutesReviewed"), bool):
        raise ConfigError("readiness.documentRoutesReviewed must be a boolean")
    reviewed_profiles = readiness.get("verificationProfilesReviewed")
    if (
        not isinstance(reviewed_profiles, list)
        or any(profile not in _BUILTIN_PROFILES for profile in reviewed_profiles)
        or len(set(reviewed_profiles)) != len(reviewed_profiles)
    ):
        raise ConfigError("readiness.verificationProfilesReviewed must name unique built-in profiles")

    output_budget = config.get("outputBudget", {})
    if not isinstance(output_budget, dict):
        raise ConfigError("outputBudget must be an object")
    required_output_budget = {
        "contextBytes": 8192,
        "activeRecordLimit": 20,
        "activeSummaryCharacters": 120,
        "conditionalDocumentLimit": 3,
    }
    for key, expected_value in required_output_budget.items():
        if output_budget.get(key) != expected_value:
            raise ConfigError(f"outputBudget.{key} must be {expected_value}")
    return config


def load_config(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigError(f"Unable to load configuration: {error}") from error
    if not isinstance(data, dict):
        raise ConfigError("Configuration must be an object")
    return validate_config(data)
