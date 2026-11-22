"""Build read-only plans for project-specific P2S readiness decisions."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any

from .config import _BUILTIN_PROFILES, load_config, validate_config
from .errors import ConfigError
from .planning import FileMutation, MutationPlan


def _config_text(config: dict[str, Any]) -> str:
    return json.dumps(config, ensure_ascii=False, indent=2) + "\n"


def readiness(config: dict[str, object]) -> str:
    decisions = config["readiness"]
    if not isinstance(decisions, dict):
        raise ConfigError("readiness must be an object")
    roots = config.get("rootInstructionPaths")
    reviewed = decisions.get("verificationProfilesReviewed")
    if (
        isinstance(roots, list)
        and bool(roots)
        and decisions.get("documentRoutesReviewed") is True
        and isinstance(reviewed, list)
        and bool(reviewed)
    ):
        return "ready"
    return "baseline"


def discover_configuration_candidates(repo: Path) -> dict[str, object]:
    root = Path(repo)
    roots = [name for name in ("AGENTS.md", "CLAUDE.md", "README.md") if (root / name).is_file()]
    documents: list[str] = []
    for directory in ("docs", "development_guidelines"):
        base = root / directory
        if base.is_dir():
            documents.extend(path.relative_to(root).as_posix() for path in sorted(base.rglob("*.md")))
    scripts: list[str] = []
    package = root / "package.json"
    if package.is_file():
        try:
            data = json.loads(package.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("scripts"), dict):
                scripts = sorted(name for name, command in data["scripts"].items() if isinstance(name, str) and isinstance(command, str))
        except (OSError, json.JSONDecodeError):
            pass
    workflows = root / ".github" / "workflows"
    ci = [] if not workflows.is_dir() else [path.relative_to(root).as_posix() for path in sorted(workflows.glob("*.y*ml"))]
    return {"rootInstructions": roots, "documents": documents, "packageScripts": scripts, "ciWorkflows": ci}


def _selection(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigError(f"Unable to load configuration selection: {error}") from error
    if not isinstance(data, dict) or set(data) != {
        "rootInstructionPaths", "documentRoutes", "verificationProfiles", "documentRoutesReviewed"
    }:
        raise ConfigError("configuration selection has invalid fields")
    if not isinstance(data["documentRoutesReviewed"], bool):
        raise ConfigError("configuration selection documentRoutesReviewed must be a boolean")
    profiles = data["verificationProfiles"]
    if not isinstance(profiles, dict) or any(name not in _BUILTIN_PROFILES for name in profiles):
        raise ConfigError("configuration selection contains an unknown verification profile")
    for profile in profiles.values():
        if not isinstance(profile, dict) or set(profile) != {"requiredCommands"}:
            raise ConfigError("configuration selection profile is invalid")
        commands = profile["requiredCommands"]
        if not isinstance(commands, list) or any(not isinstance(command, str) or not command.strip() for command in commands) or len(set(commands)) != len(commands):
            raise ConfigError("configuration selection commands must be unique nonempty strings")
    return data


def build_configuration_plan(repo: Path, selection_path: Path) -> MutationPlan:
    root = Path(repo)
    config_path = root / ".agent-coordination" / "config.json"
    current = load_config(config_path)
    selected = _selection(selection_path)
    candidate = deepcopy(current)
    candidate["rootInstructionPaths"] = selected["rootInstructionPaths"]
    candidate["documentRoutes"] = selected["documentRoutes"]
    for name, profile in selected["verificationProfiles"].items():
        candidate["verificationProfiles"][name] = profile
    candidate["readiness"] = {
        "documentRoutesReviewed": selected["documentRoutesReviewed"],
        "verificationProfilesReviewed": sorted(selected["verificationProfiles"]),
    }
    validate_config(candidate)
    for relative in candidate["rootInstructionPaths"]:
        if not (root / relative).is_file():
            raise ConfigError(f"selected root instruction is missing: {relative}")
    return MutationPlan.create(
        root,
        (FileMutation.capture(root, ".agent-coordination/config.json", _config_text(candidate)),),
        {
            "mode": "configure",
            "candidates": discover_configuration_candidates(root),
            "readinessBefore": readiness(current),
            "readinessAfter": readiness(candidate),
        },
    )
