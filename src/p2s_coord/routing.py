"""Select configured guidance documents and verify command evidence."""

from dataclasses import dataclass
import fnmatch
import os
from pathlib import PurePosixPath, PureWindowsPath
import re
from typing import Any

from .errors import ConfigError


_MIN_EXIT_CODE = -(2**31)
_MAX_EXIT_CODE = 2**31 - 1


@dataclass(frozen=True)
class RouteResult:
    read_always: tuple[str, ...]
    read_now: tuple[str, ...]
    update_when: tuple[str, ...]
    verification_profile: str
    rationale: str


def _default_case_insensitive() -> bool:
    return os.name == "nt"


def _require_string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{field} must be a nonempty string")
    return value


def _require_string_list(value: object, field: str) -> list[str]:
    if not isinstance(value, list):
        raise ConfigError(f"{field} must be a list")
    return [_require_string(item, field) for item in value]


def _normalize_paths(
    paths: list[str], case_insensitive: bool, field: str
) -> list[str]:
    normalized: list[str] = []
    for path in paths:
        portable_path = PurePosixPath(path.replace("\\", "/"))
        windows_path = PureWindowsPath(path)
        if (
            "\x00" in path
            or portable_path.is_absolute()
            or windows_path.drive
            or windows_path.root
            or ".." in portable_path.parts
            or ".." in windows_path.parts
        ):
            if field == "requested":
                raise ConfigError(f"path outside repository: {path}")
            raise ConfigError(f"{field} paths must be repository-relative")
        lexical_path = portable_path.as_posix()
        normalized.append(lexical_path.casefold() if case_insensitive else lexical_path)
    return normalized


def _validated_route(
    route: object,
    profiles: dict[str, object],
    case_insensitive: bool,
) -> dict[str, Any]:
    if not isinstance(route, dict):
        raise ConfigError("documentRoutes entries must be objects")

    change_type = _require_string(route.get("changeType"), "document route changeType")
    globs = _require_string_list(route.get("pathGlobs"), "document route pathGlobs")
    reads = _require_string_list(route.get("read"), "document route read paths")
    if not reads:
        raise ConfigError("document route read paths must be a nonempty list")
    priority = route.get("priority")
    if isinstance(priority, bool) or not isinstance(priority, int):
        raise ConfigError("document route priority must be an integer")
    update_when = _require_string(route.get("updateWhen"), "document route updateWhen")
    profile = _require_string(
        route.get("verificationProfile"), "document route verificationProfile"
    )
    if profile not in profiles:
        raise ConfigError("document route verificationProfile must exist")

    normalized_globs = _normalize_paths(
        globs, case_insensitive, "document route pathGlobs"
    )
    normalized_reads = _normalize_paths(
        reads, case_insensitive, "document route read"
    )
    return {
        "change_type": change_type,
        "globs": globs,
        "normalized_globs": normalized_globs,
        "reads": reads,
        "normalized_reads": normalized_reads,
        "priority": priority,
        "update_when": update_when,
        "profile": profile,
    }


def _route_sort_key(route: dict[str, Any]) -> tuple[object, ...]:
    """Provide a canonical tie-break independent of mapping or list identity."""
    return (
        -route["priority"],
        route["change_type"],
        tuple(route["normalized_globs"]),
        tuple(route["globs"]),
        tuple(route["normalized_reads"]),
        tuple(route["reads"]),
        route["update_when"],
        route["profile"],
    )


def _glob_matches(path: str, glob: str) -> bool:
    """Match a repository path with segment-aware ``*`` and recursive ``**``."""
    path_parts = () if not path else tuple(path.split("/"))
    glob_parts = () if not glob else tuple(glob.split("/"))
    matches = [True] + [False] * len(path_parts)
    for pattern in glob_parts:
        next_matches = [False] * (len(path_parts) + 1)
        if pattern == "**":
            reachable = False
            for path_index in range(len(path_parts) + 1):
                reachable = reachable or matches[path_index]
                next_matches[path_index] = reachable
        else:
            for path_index, part in enumerate(path_parts):
                next_matches[path_index + 1] = matches[
                    path_index
                ] and fnmatch.fnmatchcase(part, pattern)
        matches = next_matches
    return matches[-1]


def route_documents(
    config: dict[str, object],
    change_type: str,
    intent: str,
    paths: list[str],
) -> RouteResult:
    """Route metadata only; this function never opens the selected documents."""
    if not isinstance(config, dict):
        raise ConfigError("config must be an object")
    change_type = _require_string(change_type, "change_type")
    if not isinstance(intent, str):
        raise ConfigError("intent must be a string")
    requested_paths = _require_string_list(paths, "paths")

    roots = _require_string_list(
        config.get("rootInstructionPaths"), "rootInstructionPaths"
    )
    routes = config.get("documentRoutes")
    if not isinstance(routes, list):
        raise ConfigError("documentRoutes must be a list")
    profiles = config.get("verificationProfiles")
    if not isinstance(profiles, dict):
        raise ConfigError("verificationProfiles must be an object")
    if "read-only" not in profiles:
        raise ConfigError("verificationProfiles must include read-only")
    output_budget = config.get("outputBudget")
    if not isinstance(output_budget, dict):
        raise ConfigError("outputBudget must be an object")
    limit = output_budget.get("conditionalDocumentLimit")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 3:
        raise ConfigError(
            "outputBudget.conditionalDocumentLimit must be between 1 and 3"
        )

    case_insensitive = _default_case_insensitive()
    _normalize_paths(roots, case_insensitive, "rootInstructionPaths")
    normalized_requested = _normalize_paths(
        requested_paths, case_insensitive, "requested"
    )
    validated_routes = [
        _validated_route(route, profiles, case_insensitive) for route in routes
    ]
    matches = [
        route
        for route in validated_routes
        if route["change_type"] == change_type
        and (
            not route["normalized_globs"]
            or any(
                _glob_matches(path, glob)
                for path in normalized_requested
                for glob in route["normalized_globs"]
            )
        )
    ]
    matches.sort(key=_route_sort_key)

    selected_documents: list[str] = []
    selected_document_keys: set[str] = set()
    update_when: list[str] = []
    seen_updates: set[str] = set()
    for route in matches:
        if len(selected_documents) < limit:
            for document, normalized_document in zip(
                route["reads"], route["normalized_reads"], strict=True
            ):
                if normalized_document not in selected_document_keys:
                    selected_document_keys.add(normalized_document)
                    selected_documents.append(document)
                    if len(selected_documents) == limit:
                        break
        update = route["update_when"]
        if update not in seen_updates:
            seen_updates.add(update)
            update_when.append(update)

    return RouteResult(
        read_always=tuple(roots),
        read_now=tuple(selected_documents),
        update_when=tuple(update_when),
        verification_profile=matches[0]["profile"] if matches else "read-only",
        rationale=f"{change_type}: {intent}",
    )


def _integer_exit_code(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        stripped = value.strip()
        if not re.fullmatch(r"[+-]?[0-9]+", stripped):
            return None
        digits = stripped[1:] if stripped[:1] in {"+", "-"} else stripped
        if len(digits) > 10:
            return None
        parsed = int(stripped)
    else:
        return None
    return parsed if _MIN_EXIT_CODE <= parsed <= _MAX_EXIT_CODE else None


def validate_profile_evidence(
    profile: dict[str, object], evidence: list[dict[str, object]]
) -> tuple[bool, tuple[str, ...]]:
    """Validate evidence, conservatively rejecting duplicate command records."""
    if not isinstance(profile, dict):
        raise ConfigError("verification profile must be an object")
    required = _require_string_list(
        profile.get("requiredCommands"), "requiredCommands"
    )
    if len(set(required)) != len(required):
        raise ConfigError("requiredCommands must not contain duplicates")
    if not isinstance(evidence, list):
        raise ConfigError("evidence must be a list")

    by_command: dict[str, list[dict[str, object]]] = {}
    for record in evidence:
        if not isinstance(record, dict):
            raise ConfigError("evidence records must be objects")
        command = _require_string(record.get("command"), "evidence command")
        by_command.setdefault(command, []).append(record)

    failures: list[str] = []
    for command in required:
        records = by_command.get(command, [])
        if not records:
            failures.append(f"missing: {command}")
            continue
        if len(records) != 1:
            failures.append(f"incomplete: {command}")
            continue
        record = records[0]
        executed_at = record.get("executedAt")
        exit_code = _integer_exit_code(record.get("exitCode"))
        if (
            not isinstance(executed_at, str)
            or not executed_at.strip()
            or exit_code is None
        ):
            failures.append(f"incomplete: {command}")
        elif exit_code != 0:
            failures.append(f"failed: {command}")

    return not failures, tuple(failures)
