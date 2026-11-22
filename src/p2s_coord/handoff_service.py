"""Validate and atomically publish itemized evidence handoffs."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from typing import Any

from .atomic import (
    atomic_write_text,
    create_text_exclusive,
    recoverable_lock as exclusive_lock,
)
from .context_service import _validated_work_key
from .errors import ConfigError, ConflictError, StateConsistencyError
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
_OBJECT_ID = re.compile(r"[0-9a-fA-F]+\Z")
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_MAX_REPORT_BYTES = 256 * 1024
_MAX_REPORT_STRING_BYTES = 16 * 1024
_MAX_REPORT_COLLECTION = 256
_MAX_JSON_DEPTH = 64
_MAX_JSON_INTEGER_DIGITS = 20
_MAX_HANDOFF_BYTES = 1024 * 1024
_READ_CHUNK_BYTES = 64 * 1024


def _stat_identity(value: os.stat_result) -> tuple[int, int, int, int, int]:
    return (
        value.st_dev,
        value.st_ino,
        stat.S_IFMT(value.st_mode),
        value.st_size,
        value.st_mtime_ns,
    )


def _parent_identities(path: Path) -> tuple[tuple[int, int, int], ...]:
    identities: list[tuple[int, int, int]] = []
    current = path.absolute().parent
    while True:
        current_stat = current.lstat()
        if (
            not stat.S_ISDIR(current_stat.st_mode)
            or stat.S_ISLNK(current_stat.st_mode)
            or bool(getattr(current_stat, "st_file_attributes", 0) & _REPARSE_POINT)
            or current_stat.st_ino == 0
        ):
            raise OSError("unsafe parent binding")
        identities.append(
            (
                current_stat.st_dev,
                current_stat.st_ino,
                stat.S_IFMT(current_stat.st_mode),
            )
        )
        if current.parent == current:
            break
        current = current.parent
    return tuple(identities)


def _read_regular_bounded(path: Path, limit: int, field: str) -> bytes:
    """Read at most limit+1 bytes from one identity-bound regular-file descriptor."""
    _reject_linked_components(path, field)
    parents_before = _parent_identities(path)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags)
    try:
        opened = os.fstat(descriptor)
        path_stat = path.lstat()
        if (
            not stat.S_ISREG(opened.st_mode)
            or not stat.S_ISREG(path_stat.st_mode)
            or stat.S_ISLNK(path_stat.st_mode)
            or bool(getattr(opened, "st_file_attributes", 0) & _REPARSE_POINT)
            or bool(getattr(path_stat, "st_file_attributes", 0) & _REPARSE_POINT)
            or _stat_identity(opened) != _stat_identity(path_stat)
            or _parent_identities(path) != parents_before
        ):
            raise OSError("unsafe file binding")
        before = _stat_identity(opened)
        chunks: list[bytes] = []
        total = 0
        with os.fdopen(descriptor, "rb", closefd=False) as source:
            while total <= limit:
                chunk = source.read(min(_READ_CHUNK_BYTES, limit + 1 - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
        if total > limit:
            raise OverflowError("bounded input exceeded")
        after = os.fstat(descriptor)
        final_path = path.lstat()
        if (
            _stat_identity(after) != before
            or _stat_identity(final_path) != before
            or stat.S_ISLNK(final_path.st_mode)
            or bool(getattr(final_path, "st_file_attributes", 0) & _REPARSE_POINT)
            or _parent_identities(path) != parents_before
        ):
            raise OSError("file binding changed while reading")
        return b"".join(chunks)
    finally:
        os.close(descriptor)


def _validate_json_depth(text: str) -> None:
    depth = 0
    in_string = False
    escaped = False
    for character in text:
        if in_string:
            if escaped:
                escaped = False
            elif ord(character) == 92:
                escaped = True
            elif character == '"':
                in_string = False
        elif character == '"':
            in_string = True
        elif character in "[{":
            depth += 1
            if depth > _MAX_JSON_DEPTH:
                raise ValueError("JSON nesting limit exceeded")
        elif character in "]}":
            depth -= 1


def _bounded_json_int(value: str) -> int:
    if len(value.removeprefix("-")) > _MAX_JSON_INTEGER_DIGITS:
        raise ValueError("JSON integer digit limit exceeded")
    return int(value)


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"unsupported JSON constant: {value}")


def _nonempty_string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"report {field} must be a nonempty string")
    if "\x00" in value:
        raise ConfigError(f"report {field} must not contain NUL")
    try:
        encoded = value.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ConfigError(f"report {field} contains invalid Unicode") from error
    if len(encoded) > _MAX_REPORT_STRING_BYTES:
        raise ConfigError(f"report {field} exceeds UTF-8 byte limit")
    return value


def _string_list(value: object, field: str) -> list[str]:
    if not isinstance(value, list):
        raise ConfigError(f"report {field} must be a list")
    if len(value) > _MAX_REPORT_COLLECTION:
        raise ConfigError(f"report {field} has too many entries")
    return [_nonempty_string(item, f"{field} item") for item in value]


def _validate_items(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list) or not value:
        raise ConfigError("report items must be a nonempty list")
    if len(value) > _MAX_REPORT_COLLECTION:
        raise ConfigError("report items has too many entries")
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
    if len(value) > _MAX_REPORT_COLLECTION:
        raise ConfigError("report tests has too many entries")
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
    try:
        raw = _read_regular_bounded(path, _MAX_REPORT_BYTES, "report path")
        decoded = raw.decode("utf-8")
        _validate_json_depth(decoded)
        data = json.loads(
            decoded,
            parse_int=_bounded_json_int,
            parse_constant=_reject_json_constant,
        )
    except ConfigError:
        raise
    except OverflowError as error:
        raise ConfigError("report is too large") from error
    except OSError as error:
        raise ConfigError("unable to read report") from error
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as error:
        raise ConfigError("invalid report JSON") from error
    if not isinstance(data, dict):
        raise ConfigError("report must be a JSON object")
    keys = set(data)
    if keys - _REQUIRED_REPORT_KEYS - _OPTIONAL_REPORT_KEYS or _REQUIRED_REPORT_KEYS - keys:
        raise ConfigError("report has unexpected or missing fields")
    if data["lifecycleState"] not in {"handoff-pending", "blocked", "paused"}:
        raise ConfigError(
            "report lifecycleState must be handoff-pending, blocked, or paused"
        )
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


def _git_result(root: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            ["git", "-C", str(root), *args],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except OSError as error:
        raise ConfigError("unable to validate Git object provenance") from error


def _object_id_length(root: Path) -> int:
    format_result = _git_result(root, "rev-parse", "--show-object-format")
    if format_result.returncode == 0:
        try:
            object_format = format_result.stdout.decode("ascii").strip()
        except UnicodeDecodeError as error:
            raise ConfigError("unsupported Git object format") from error
        lengths = {"sha1": 40, "sha256": 64}
        if object_format not in lengths:
            raise ConfigError("unsupported Git object format")
        return lengths[object_format]

    head_result = _git_result(root, "rev-parse", "HEAD")
    if head_result.returncode != 0:
        raise ConfigError("unable to determine Git object format")
    try:
        head = head_result.stdout.decode("ascii").strip()
    except UnicodeDecodeError as error:
        raise ConfigError("unable to determine Git object format") from error
    if len(head) in {40, 64} and _OBJECT_ID.fullmatch(head):
        return len(head)
    raise ConfigError("unsupported Git object format")


def _validated_commit_id(root: Path, value: object) -> str:
    expected_length = _object_id_length(root)
    if (
        not isinstance(value, str)
        or len(value) != expected_length
        or not _OBJECT_ID.fullmatch(value)
    ):
        raise ConfigError("claim baseHead does not match repository object format")
    normalized = value.lower()
    commit_result = _git_result(root, "cat-file", "-e", f"{normalized}^{{commit}}")
    if commit_result.returncode != 0:
        raise ConfigError("claim baseHead must identify an existing commit")
    return normalized


def _claim_facts(
    root: Path, work_key: str, claim: object, handoff_head: str
) -> tuple[list[str], str, str | None]:
    if claim is None:
        return [], handoff_head, None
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
    base_head = _validated_commit_id(root, claim.get("baseHead", handoff_head))
    owner = claim.get("owner")
    if not isinstance(owner, str) or not owner.strip() or chr(0) in owner:
        raise ConfigError("claim owner must be a nonempty string")
    return sorted(paths), base_head, owner


def _directory_identity(path: Path) -> tuple[int, int, int]:
    try:
        path_stat = path.lstat()
    except OSError as error:
        raise ConfigError("unsafe handoff directory") from error
    device = getattr(path_stat, "st_dev", None)
    inode = getattr(path_stat, "st_ino", None)
    if (
        not isinstance(device, int)
        or not isinstance(inode, int)
        or inode == 0
        or stat.S_ISLNK(path_stat.st_mode)
        or bool(getattr(path_stat, "st_file_attributes", 0) & _REPARSE_POINT)
        or not stat.S_ISDIR(path_stat.st_mode)
    ):
        raise ConfigError("unsafe handoff directory")
    return device, inode, stat.S_IFMT(path_stat.st_mode)


def _safe_output_path(
    root: Path, work_key: str
) -> tuple[Path, tuple[Path, ...], tuple[tuple[int, int, int], ...]]:
    coordination = root / ".agent-coordination"
    handoffs = coordination / "handoffs"
    runtime = coordination / "runtime"
    locks = runtime / "locks"
    directories = (root, coordination, handoffs, runtime, locks)
    for path in directories[1:]:
        try:
            path.mkdir(exist_ok=True)
        except OSError as error:
            raise ConfigError("unsafe handoff directory") from error
        _directory_identity(path)
    target = handoffs / f"{work_key}.md"
    if target.exists() and (target.is_symlink() or not target.is_file()):
        raise ConfigError("unsafe handoff target")
    identities = tuple(_directory_identity(path) for path in directories)
    return target, directories, identities


def _validated_reopen_history(
    root: Path, work_key: str, value: object
) -> list[dict[str, str]]:
    try:
        from .finalize_service import _read_archive, _validate_reopen_history

        _validate_reopen_history(value, work_key)
        if not isinstance(value, list):
            raise ConflictError("existing active handoff has invalid reopen history")
        history = [dict(event) for event in value if isinstance(event, dict)]
        archived, _ = _read_archive(root / Path(history[-1]["archive"]), work_key)
    except (ConfigError, OSError, OverflowError, UnicodeError, ValueError) as error:
        raise ConflictError("existing active handoff has invalid reopen archive") from error
    archived_history = archived.get("reopenHistory", [])
    if not isinstance(archived_history, list) or history[:-1] != archived_history:
        raise ConflictError("existing active handoff has invalid reopen archive")
    return history


def _read_existing(
    root: Path, path: Path, work_key: str
) -> tuple[dict[str, Any], str, str] | None:
    if not path.exists():
        return None
    try:
        raw = _read_regular_bounded(path, _MAX_HANDOFF_BYTES, "existing handoff")
        text = raw.decode("utf-8")
        if not text.startswith("---\n"):
            raise ValueError("missing front matter")
        front, body = text[4:].split("\n---\n", 1)
        _validate_json_depth(front)
        metadata = json.loads(
            front,
            parse_int=_bounded_json_int,
            parse_constant=_reject_json_constant,
        )
    except (
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ValueError,
        OverflowError,
        RecursionError,
    ) as error:
        raise ConflictError("existing handoff is not safely replaceable") from error
    if not isinstance(metadata, dict) or metadata.get("workKey") != work_key:
        raise ConflictError("existing handoff is not safely replaceable")
    lifecycle = metadata.get("lifecycle")
    if lifecycle == "active":
        try:
            from .finalize_service import _artifact_fingerprint, _read_handoff

            metadata, body, strict_path, _ = _read_handoff(root, work_key)
        except (ConfigError, OSError, OverflowError, UnicodeError, ValueError) as error:
            raise ConflictError("existing active handoff is not safely replaceable") from error
        if strict_path != path:
            raise ConflictError("existing active handoff path is invalid")
        if "reopenHistory" in metadata:
            _validated_reopen_history(root, work_key, metadata["reopenHistory"])
        elif not (
            metadata.get("verificationResult") == "partial"
            and metadata.get("finalizeFingerprint")
            == _artifact_fingerprint(metadata, body)
        ):
            raise ConflictError("existing active handoff has invalid reopen history")
    elif lifecycle not in {"handoff-pending", "blocked", "paused"}:
        raise ConflictError("existing handoff is not safely replaceable")
    return metadata, body, text


def _same_evidence(
    existing: tuple[dict[str, Any], str, str], metadata: dict[str, Any], body: str
) -> bool:
    existing_metadata, existing_body, _ = existing
    stable_existing = dict(existing_metadata)
    stable_current = dict(metadata)
    stable_existing.pop("recordedAt", None)
    stable_current.pop("recordedAt", None)
    return stable_existing == stable_current and existing_body == body


def _require_matching_provenance(
    existing: dict[str, Any], metadata: dict[str, Any]
) -> None:
    current_scope = metadata["claimScope"]
    if not current_scope:
        raise ConflictError("handoff provenance does not allow claimless overwrite")
    existing_scope = existing.get("claimScope")
    if not isinstance(existing_scope, list) or any(
        not isinstance(path, str) for path in existing_scope
    ):
        raise ConflictError("existing handoff provenance is invalid")
    existing_provenance = (
        existing.get("baseHead"),
        tuple(existing_scope),
        existing.get("claimOwner"),
    )
    current_provenance = (
        metadata["baseHead"],
        tuple(current_scope),
        metadata["claimOwner"],
    )
    if existing_provenance != current_provenance:
        raise ConflictError("handoff provenance does not match existing publication")


def _create_handoff_from_report(
    repo: Path,
    work_key: str,
    report: dict[str, object],
    claim_metadata: object = None,
) -> Path:
    validated_key = _validated_work_key(work_key)
    if validated_key is None:
        raise ConfigError("Work-Key must be a safe identifier")
    snapshot = capture_snapshot(Path(repo))
    root = Path(repo).resolve(strict=True)
    claim_scope, base_head, claim_owner = _claim_facts(
        root, validated_key, claim_metadata, snapshot["head"]
    )
    metadata: dict[str, Any] = {
        "schemaVersion": 1,
        "workKey": validated_key,
        "recordedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "lifecycle": report["lifecycleState"],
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
        "claimOwner": claim_owner,
        "baseHead": base_head,
        "handoffHead": snapshot["head"],
        "snapshot": snapshot,
    }
    body = f"# Handoff {validated_key}\n\n{report['summary']}\n"
    text = "---\n" + json.dumps(
        metadata, ensure_ascii=False, indent=2, sort_keys=True
    ) + f"\n---\n{body}"
    try:
        text_bytes = text.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ConfigError("handoff contains invalid Unicode") from error
    if len(text_bytes) > _MAX_HANDOFF_BYTES:
        raise ConfigError("handoff is too large")
    target, output_directories, output_identities = _safe_output_path(
        root, validated_key
    )
    def validate_output_directories() -> None:
        current = tuple(_directory_identity(path) for path in output_directories)
        if current != output_identities:
            raise ConfigError("unsafe handoff directory identity changed")

    lock = root / ".agent-coordination" / "runtime" / "locks" / f"handoff-{validated_key}.lock"
    try:
        with exclusive_lock(lock, validate=validate_output_directories):
            existing = _read_existing(root, target, validated_key)
            if existing is None:
                try:
                    create_text_exclusive(
                        target, text, validate=validate_output_directories
                    )
                except FileExistsError as error:
                    raise ConflictError("handoff was published concurrently") from error
            elif (
                existing[0].get("lifecycle") == "active"
                or "reopenHistory" in existing[0]
            ):
                if "reopenHistory" in existing[0]:
                    metadata["reopenHistory"] = _validated_reopen_history(
                        root, validated_key, existing[0]["reopenHistory"]
                    )
                text = "---\n" + json.dumps(
                    metadata, ensure_ascii=False, indent=2, sort_keys=True
                ) + f"\n---\n{body}"
                if len(text.encode("utf-8")) > _MAX_HANDOFF_BYTES:
                    raise ConfigError("handoff is too large")
                if _same_evidence(existing, metadata, body):
                    return target
                prior_text = existing[2]
                atomic_write_text(
                    target, text, validate=validate_output_directories
                )
                try:
                    from .finalize_service import _update_active

                    _update_active(
                        root,
                        validated_key,
                        "handoff-pending",
                        "unverified",
                        list(metadata["items"]),
                        str(metadata["recordedAt"]),
                    )
                except BaseException as primary_error:
                    try:
                        atomic_write_text(
                            target,
                            prior_text,
                            validate=validate_output_directories,
                        )
                    except BaseException as rollback_error:
                        raise StateConsistencyError(
                            "active handoff refresh",
                            primary_error,
                            rollback_error,
                        ) from rollback_error
                    raise
            elif _same_evidence(existing, metadata, body):
                return target
            else:
                _require_matching_provenance(existing[0], metadata)
                atomic_write_text(
                    target, text, validate=validate_output_directories
                )
            validate_output_directories()
    except ConflictError:
        raise
    except OSError as error:
        raise ConfigError(f"unable to write handoff: {error}") from error
    return target


def _validated_report_path(report_path: Path) -> dict[str, object]:
    try:
        resolved_report_path = Path(report_path)
    except TypeError as error:
        raise ConfigError("report path must be path-like") from error
    return _read_report(resolved_report_path)


def create_handoff(
    repo: Path,
    work_key: str,
    report_path: Path,
    claim_metadata: object = None,
) -> Path:
    """Create or safely refresh one metadata-only handoff artifact."""
    report = _validated_report_path(report_path)
    if report["lifecycleState"] != "handoff-pending":
        raise ConfigError("report lifecycleState must be handoff-pending")
    return _create_handoff_from_report(repo, work_key, report, claim_metadata)


def create_handoff_with_lifecycle(
    repo: Path,
    work_key: str,
    report_path: Path,
    claim_metadata: object = None,
    *,
    keep_claim: bool,
) -> tuple[Path, str]:
    """Publish from one validated report read and return its claim lifecycle."""
    report = _validated_report_path(report_path)
    lifecycle = str(report["lifecycleState"])
    expected = {"blocked", "paused"} if keep_claim else {"handoff-pending"}
    if lifecycle not in expected:
        detail = "blocked or paused" if keep_claim else "handoff-pending"
        raise ConfigError(f"report lifecycleState must be {detail}")
    target = _create_handoff_from_report(repo, work_key, report, claim_metadata)
    return target, lifecycle
