"""Validate and atomically publish itemized evidence handoffs."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import stat
from typing import Any

from .atomic import atomic_write_text, exclusive_lock
from .context_service import _validated_work_key
from .errors import ConfigError, ConflictError
from .models import VerificationResult
from .paths import normalize_repo_path, paths_overlap
from .snapshots import capture_snapshot


_REQUIRED_REPORT_KEYS = {
    "lifecycleState",
    "summary",
    "items",
    "tests",
    "risks",
    "documentImpact",
    "memoryCandidate",
    "memoryReasons",
    "verificationProfile",
}
_OPTIONAL_REPORT_KEYS = {"updates"}
_ITEM_KEYS = {"id", "summary", "required", "verification"}
_OPTIONAL_ITEM_KEYS = {"evidence", "risks"}
_CLAIM_KEYS = {
    "workKey",
    "owner",
    "ownerToken",
    "paths",
    "baseHead",
    "summary",
    "claimedAt",
    "updatedAt",
    "expiresAt",
    "previousOwner",
    "reason",
}
_OBJECT_ID = re.compile(r"[0-9a-fA-F]{40,64}\Z")
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def _nonempty_string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"report {field} must be a nonempty string")
    if "\x00" in value:
        raise ConfigError(f"report {field} must not contain NUL")
    return value


def _string_list(value: object, field: str) -> list[str]:
    if not isinstance(value, list):
        raise ConfigError(f"report {field} must be a list")
    return [_nonempty_string(item, f"{field} item") for item in value]


def _validate_items(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list) or not value:
        raise ConfigError("report items must be a nonempty list")
    verified_values = {result.value for result in VerificationResult}
    seen: set[str] = set()
    items: list[dict[str, object]] = []
    for raw in value:
        if not isinstance(raw, dict):
            raise ConfigError("report items must contain objects")
        unexpected = set(raw) - _ITEM_KEYS - _OPTIONAL_ITEM_KEYS
        missing = _ITEM_KEYS - set(raw)
        if missing or unexpected:
            raise ConfigError("report item fields are invalid")
        item_id = _nonempty_string(raw["id"], "item id")
        if item_id in seen:
            raise ConfigError(f"report contains duplicate item id: {item_id}")
        seen.add(item_id)
        _nonempty_string(raw["summary"], "item summary")
        if not isinstance(raw["required"], bool):
            raise ConfigError("report item required must be a boolean")
        verification = raw["verification"]
        if not isinstance(verification, str) or verification not in verified_values:
            raise ConfigError("report item verification is invalid")
        for optional in _OPTIONAL_ITEM_KEYS & set(raw):
            _string_list(raw[optional], f"item {optional}")
        items.append(dict(raw))
    return items


def _validate_tests(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise ConfigError("report tests must be a list")
    tests: list[dict[str, object]] = []
    for raw in value:
        if not isinstance(raw, dict) or set(raw) != {"command", "exitCode"}:
            raise ConfigError("report tests must contain command and exitCode only")
        _nonempty_string(raw["command"], "test command")
        exit_code = raw["exitCode"]
        if isinstance(exit_code, bool) or not isinstance(exit_code, int):
            raise ConfigError("report test exitCode must be an integer")
        tests.append(dict(raw))
    return tests


def _read_report(path: Path) -> dict[str, object]:
    _reject_linked_components(path, "report path")
    try:
        path_stat = path.lstat()
        if (
            not stat.S_ISREG(path_stat.st_mode)
            or stat.S_ISLNK(path_stat.st_mode)
            or bool(getattr(path_stat, "st_file_attributes", 0) & _REPARSE_POINT)
        ):
            raise ConfigError("report path must be a regular non-linked file")
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8"))
    except ConfigError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ConfigError(f"unable to read report: {error}") from error
    if not isinstance(data, dict):
        raise ConfigError("report must be a JSON object")
    keys = set(data)
    if keys - _REQUIRED_REPORT_KEYS - _OPTIONAL_REPORT_KEYS or _REQUIRED_REPORT_KEYS - keys:
        raise ConfigError("report has unexpected or missing fields")
    if data["lifecycleState"] != "handoff-pending":
        raise ConfigError("report lifecycleState must be handoff-pending")
    _nonempty_string(data["summary"], "summary")
    data["items"] = _validate_items(data["items"])
    data["tests"] = _validate_tests(data["tests"])
    for field in ("risks", "documentImpact", "memoryReasons"):
        data[field] = _string_list(data[field], field)
    if "updates" in data:
        data["updates"] = _string_list(data["updates"], "updates")
    if not isinstance(data["memoryCandidate"], bool):
        raise ConfigError("report memoryCandidate must be a boolean")
    _nonempty_string(data["verificationProfile"], "verificationProfile")
    return data


def _reject_linked_components(path: Path, field: str) -> None:
    candidate = path.absolute()
    for component in reversed((candidate, *candidate.parents)):
        try:
            component_stat = component.lstat()
        except FileNotFoundError:
            continue
        except OSError as error:
            raise ConfigError(f"unable to inspect {field}: {error}") from error
        if stat.S_ISLNK(component_stat.st_mode) or bool(
            getattr(component_stat, "st_file_attributes", 0) & _REPARSE_POINT
        ):
            raise ConfigError(f"{field} must not traverse a linked directory")


def _private_scope(path: str) -> bool:
    folded = path.replace(chr(92), "/").casefold()
    return any(
        paths_overlap(folded, private_root)
        for private_root in (
            ".agent-coordination/runtime",
            ".agent-coordination/handoffs",
            ".agent-coordination/archive",
            "agent_work_log.md",
        )
    )


def _claim_facts(
    root: Path, work_key: str, claim: object, handoff_head: str
) -> tuple[list[str], str]:
    if claim is None:
        return [], handoff_head
    if not isinstance(claim, dict):
        raise ConfigError("claim metadata must be an object")
    unexpected = set(claim) - _CLAIM_KEYS
    if unexpected:
        raise ConfigError("claim metadata contains unexpected fields")
    if "workKey" in claim and claim["workKey"] != work_key:
        raise ConfigError("claim Work-Key does not match handoff")
    raw_paths = claim.get("paths")
    if not isinstance(raw_paths, (list, tuple)) or not raw_paths:
        raise ConfigError("claim paths must be a nonempty list")
    paths: list[str] = []
    for raw_path in raw_paths:
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise ConfigError("claim paths must contain nonempty strings")
        if "\x00" in raw_path:
            raise ConfigError("claim paths must not contain NUL")
        normalized = normalize_repo_path(root, raw_path, os.name == "nt")
        if _private_scope(normalized):
            raise ConfigError("claim paths must be public")
        paths.append(normalized)
    if len(set(paths)) != len(paths):
        raise ConfigError("claim paths must not contain duplicates")
    base_head = claim.get("baseHead", handoff_head)
    if not isinstance(base_head, str) or not _OBJECT_ID.fullmatch(base_head):
        raise ConfigError("claim baseHead must be a Git object id")
    return sorted(paths), base_head


def _safe_output_path(root: Path, work_key: str) -> Path:
    coordination = root / ".agent-coordination"
    handoffs = coordination / "handoffs"
    runtime = coordination / "runtime"
    locks = runtime / "locks"
    for path in (coordination, handoffs, runtime, locks):
        if path.exists():
            path_stat = path.lstat()
            if (
                stat.S_ISLNK(path_stat.st_mode)
                or bool(getattr(path_stat, "st_file_attributes", 0) & _REPARSE_POINT)
                or not stat.S_ISDIR(path_stat.st_mode)
            ):
                raise ConfigError("unsafe handoff directory")
    target = handoffs / f"{work_key}.md"
    if target.exists() and (target.is_symlink() or not target.is_file()):
        raise ConfigError("unsafe handoff target")
    return target


def _validate_existing(path: Path, work_key: str) -> None:
    if not path.exists():
        return
    try:
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            raise ValueError("missing front matter")
        front = text[4:].split("\n---\n", 1)[0]
        metadata = json.loads(front)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ConflictError("existing handoff is not safely replaceable") from error
    if (
        not isinstance(metadata, dict)
        or metadata.get("workKey") != work_key
        or metadata.get("lifecycle") != "handoff-pending"
    ):
        raise ConflictError("existing handoff is not safely replaceable")


def create_handoff(
    repo: Path,
    work_key: str,
    report_path: Path,
    claim_metadata: object = None,
) -> Path:
    """Create or safely refresh one metadata-only handoff artifact."""
    validated_key = _validated_work_key(work_key)
    if validated_key is None:
        raise ConfigError("Work-Key must be a safe identifier")
    try:
        resolved_report_path = Path(report_path)
    except TypeError as error:
        raise ConfigError("report path must be path-like") from error
    report = _read_report(resolved_report_path)
    snapshot = capture_snapshot(Path(repo))
    root = Path(repo).resolve(strict=True)
    claim_scope, base_head = _claim_facts(
        root, validated_key, claim_metadata, snapshot["head"]
    )
    metadata: dict[str, Any] = {
        "schemaVersion": 1,
        "workKey": validated_key,
        "recordedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "lifecycle": "handoff-pending",
        "verificationResult": "unverified",
        "items": report["items"],
        "tests": report["tests"],
        "risks": report["risks"],
        "documentImpact": report["documentImpact"],
        "memoryCandidate": report["memoryCandidate"],
        "memoryReasons": report["memoryReasons"],
        "profile": report["verificationProfile"],
        "updates": report.get("updates", []),
        "claimScope": claim_scope,
        "baseHead": base_head,
        "handoffHead": snapshot["head"],
        "snapshot": snapshot,
    }
    text = (
        "---\n"
        + json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True)
        + f"\n---\n# Handoff {validated_key}\n\n{report['summary']}\n"
    )
    target = _safe_output_path(root, validated_key)
    lock = root / ".agent-coordination" / "runtime" / "locks" / f"handoff-{validated_key}.lock"
    try:
        with exclusive_lock(lock):
            _validate_existing(target, validated_key)
            atomic_write_text(target, text)
    except ConflictError:
        raise
    except OSError as error:
        raise ConfigError(f"unable to write handoff: {error}") from error
    return target
