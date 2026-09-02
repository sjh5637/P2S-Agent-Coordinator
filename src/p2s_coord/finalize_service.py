"""Safely consume, verify, and finalize one selected handoff."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
from typing import Any, Callable

from .atomic import atomic_write_text, create_text_exclusive, exclusive_lock
from .config import load_config
from .context_service import _validated_work_key
from .errors import ConfigError, ConflictError
from .handoff_service import (
    _directory_identity,
    _validate_items,
    _read_regular_bounded,
    _reject_linked_components,
    _stat_identity,
    _validate_json_depth,
)
from .paths import normalize_repo_path, paths_overlap
from .routing import validate_profile_evidence
from .snapshots import _file_hash, _git, _repository_root
from .state_store import ActiveIndexStore


TERMINAL_ITEM_RESULTS = {"complete", "accepted-no-change", "superseded"}
_FINAL_RESULTS = TERMINAL_ITEM_RESULTS | {"partial"}
_MEMORY_DISPOSITIONS = {"updated", "not-required", "failed"}
_DURABLE_REASONS = {
    "architecture", "data-contract", "security-rule",
    "durable-user-decision", "persistent-risk",
}
_MAX_HANDOFF_BYTES = 1024 * 1024
_MAX_EVIDENCE_BYTES = 1024 * 1024
_MAX_LEDGER_BYTES = 1024 * 1024
_MAX_ITEMS = 256
_MAX_FILES = 4096
_HASH = re.compile(r"[0-9a-f]{64}\Z")
_LEDGER_HEADER = "# P2S Coordination Ledger\n\n| Timestamp | Event | Details |\n| --- | --- | --- |\n"
_HANDOFF_BASE_KEYS = {
    "schemaVersion", "workKey", "recordedAt", "lifecycle",
    "verificationResult", "items", "tests", "risks", "documentImpact",
    "memoryCandidate", "memoryReasons", "profile", "updates", "claimScope",
    "claimOwner", "baseHead", "handoffHead", "snapshot",
}
_HANDOFF_FINAL_KEYS = {
    "memoryDisposition", "evidence", "finalizedAt", "finalizeFingerprint",
}


@dataclass(frozen=True)
class ConsumeResult:
    metadata: dict[str, object]
    snapshot_matches: bool
    changed_paths: tuple[str, ...]


def _json(raw: bytes, field: str, *, reject_duplicates: bool = False) -> object:
    try:
        text = raw.decode("utf-8")
        _validate_json_depth(text)
        def pairs(values: list[tuple[str, object]]) -> dict[str, object]:
            result: dict[str, object] = {}
            for key, value in values:
                if reject_duplicates and key in result:
                    raise ValueError("duplicate JSON key")
                result[key] = value
            return result
        return json.loads(
            text,
            object_pairs_hook=pairs,
            parse_int=lambda value: int(value) if len(value.removeprefix("-")) <= 20 else (_ for _ in ()).throw(ValueError("integer too large")),
            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f"invalid constant {value}")),
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as error:
        raise ConfigError(f"invalid {field} JSON") from error


def _read_handoff(root: Path, key: str) -> tuple[dict[str, object], str, Path]:
    path = root / ".agent-coordination" / "handoffs" / f"{key}.md"
    try:
        raw = _read_regular_bounded(path, _MAX_HANDOFF_BYTES, "handoff")
        text = raw.decode("utf-8")
        if not text.startswith("---\n"):
            raise ValueError("missing frontmatter")
        front, body = text[4:].split("\n---\n", 1)
        metadata = _json(front.encode("utf-8"), "handoff")
    except ConfigError:
        raise
    except (OSError, OverflowError, UnicodeError, ValueError) as error:
        raise ConfigError("unable to read handoff safely") from error
    if not isinstance(metadata, dict) or metadata.get("workKey") != key:
        raise ConfigError("handoff metadata or Work-Key is invalid")
    metadata_keys = set(metadata)
    canonical = set(_HANDOFF_BASE_KEYS)
    if "verificationProfile" in metadata_keys:
        canonical.remove("profile")
        canonical.add("verificationProfile")
    if metadata_keys != canonical and metadata_keys != canonical | _HANDOFF_FINAL_KEYS:
        raise ConfigError("handoff metadata fields are invalid")
    if metadata.get("schemaVersion") != 1:
        raise ConfigError("handoff schemaVersion must be 1")
    lifecycle = metadata.get("lifecycle")
    if lifecycle not in {"handoff-pending", "active", "blocked"}:
        raise ConfigError("handoff lifecycle is invalid")
    items = metadata.get("items")
    if not isinstance(items, list) or not items or len(items) > _MAX_ITEMS:
        raise ConfigError("handoff items are invalid")
    _validate_items(items)
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
            raise ConfigError("handoff item is invalid")
        if item["id"] in seen:
            raise ConfigError("handoff contains duplicate item id")
        seen.add(item["id"])
        if not isinstance(item.get("required"), bool) or item.get("verification") not in _FINAL_RESULTS | {"unverified"}:
            raise ConfigError("handoff item is invalid")
    first_profile = metadata.get("profile")
    legacy_profile = metadata.get("verificationProfile")
    if first_profile is not None and legacy_profile is not None and first_profile != legacy_profile:
        raise ConfigError("handoff verification profile fields conflict")
    if not isinstance(first_profile if first_profile is not None else legacy_profile, str):
        raise ConfigError("handoff verification profile is invalid")
    return metadata, body, path


def _private_path(relative: str) -> bool:
    folded = relative.casefold()
    return any(paths_overlap(folded, value) for value in (
        ".agent-coordination/runtime", ".agent-coordination/handoffs",
        ".agent-coordination/archive", "agent_work_log.md",
    ))


def _snapshot_files(root: Path, metadata: dict[str, object]) -> tuple[dict[str, dict[str, str]], str]:
    snapshot = metadata.get("snapshot")
    if not isinstance(snapshot, dict) or set(snapshot) != {"head", "files"}:
        raise ConfigError("handoff snapshot is invalid")
    head = snapshot.get("head")
    files = snapshot.get("files")
    if not isinstance(head, str) or not head or not isinstance(files, dict) or len(files) > _MAX_FILES:
        raise ConfigError("handoff snapshot is invalid")
    result: dict[str, dict[str, str]] = {}
    for relative, record in files.items():
        windows = PureWindowsPath(relative) if isinstance(relative, str) else None
        if (
            not isinstance(relative, str) or not relative or chr(92) in relative
            or PurePosixPath(relative).is_absolute() or windows is None or windows.drive or windows.root
            or ".." in PurePosixPath(relative).parts
        ):
            raise ConfigError("unsafe snapshot path")
        normalized = normalize_repo_path(root, relative, False)
        if normalized != relative or _private_path(relative):
            raise ConfigError("unsafe snapshot path")
        if not isinstance(record, dict) or set(record) != {"classification", "sha256"}:
            raise ConfigError("snapshot file record is invalid")
        classification, digest = record.get("classification"), record.get("sha256")
        if not isinstance(classification, str) or len(classification) != 2:
            raise ConfigError("snapshot classification is invalid")
        if not isinstance(digest, str) or (digest != "missing" and not _HASH.fullmatch(digest)):
            raise ConfigError("snapshot hash is invalid")
        result[relative] = {"classification": classification, "sha256": digest}
    return result, head


def consume(repo: Path, work_key: str) -> ConsumeResult:
    key = _validated_work_key(work_key)
    if key is None:
        raise ConfigError("Work-Key must be a safe identifier")
    root = _repository_root(Path(repo))
    metadata, _, _ = _read_handoff(root, key)
    files, snapshot_head = _snapshot_files(root, metadata)
    changed = tuple(sorted(relative for relative, record in files.items() if _file_hash(root, relative) != record["sha256"]))
    current_head = _git(root, "rev-parse", "HEAD", max_output=256).decode("ascii", errors="strict").strip()
    handoff_head = metadata.get("handoffHead")
    if not isinstance(handoff_head, str) or not handoff_head:
        raise ConfigError("handoffHead is invalid")
    return ConsumeResult(
        metadata,
        not changed and current_head == snapshot_head == handoff_head,
        changed,
    )


def memory_required(metadata: dict[str, object]) -> bool:
    reasons = metadata.get("memoryReasons", [])
    return isinstance(reasons, list) and bool(_DURABLE_REASONS.intersection(value for value in reasons if isinstance(value, str)))


def _read_evidence(path: Path) -> dict[str, object]:
    try:
        raw = _read_regular_bounded(Path(path), _MAX_EVIDENCE_BYTES, "evidence")
    except (OSError, OverflowError) as error:
        raise ConfigError("unable to read bounded evidence") from error
    data = _json(raw, "evidence", reject_duplicates=True)
    if not isinstance(data, dict) or set(data) != {"items", "tests"}:
        raise ConfigError("evidence fields must be items and tests")
    if not isinstance(data["items"], dict) or len(data["items"]) > _MAX_ITEMS:
        raise ConfigError("evidence items are invalid")
    if not isinstance(data["tests"], list) or len(data["tests"]) > _MAX_ITEMS:
        raise ConfigError("evidence tests are invalid")
    for record in data["tests"]:
        if not isinstance(record, dict) or set(record) != {"command", "exitCode", "executedAt"}:
            raise ConfigError("evidence test record is invalid")
    return data


def _render(metadata: dict[str, object], body: str) -> str:
    text = "---\n" + json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True) + "\n---\n" + body
    try:
        encoded = text.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ConfigError("finalized artifact contains invalid Unicode") from error
    if len(encoded) > _MAX_HANDOFF_BYTES:
        raise ConfigError("finalized artifact is too large")
    return text


def _fingerprint(key: str, verification: str, memory: str, evidence_data: dict[str, object]) -> str:
    payload = {"workKey": key, "verification": verification, "memoryDisposition": memory, "evidence": evidence_data}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _validate_directories(paths: tuple[Path, ...], expected: tuple[tuple[int, int, int], ...]) -> None:
    if tuple(_directory_identity(path) for path in paths) != expected:
        raise ConfigError("coordination directory identity changed")


def _output_paths(root: Path, month: str) -> tuple[Path, Path, tuple[Path, ...], tuple[tuple[int, int, int], ...]]:
    coordination = root / ".agent-coordination"
    archive_root = coordination / "archive"
    archive_month = archive_root / month
    runtime = coordination / "runtime"
    locks = runtime / "locks"
    directories = (root, coordination, archive_root, archive_month, runtime, locks)
    for path in directories[1:]:
        try:
            path.mkdir(exist_ok=True)
        except OSError as error:
            raise ConfigError("unsafe coordination directory") from error
        _directory_identity(path)
    identities = tuple(_directory_identity(path) for path in directories)
    return coordination / "ledger.md", archive_month, directories, identities


def _ledger_text(path: Path) -> str:
    if not path.exists():
        return _LEDGER_HEADER
    try:
        text = _read_regular_bounded(path, _MAX_LEDGER_BYTES, "ledger").decode("utf-8")
    except (OSError, OverflowError, UnicodeError) as error:
        raise ConfigError("unable to read bounded ledger") from error
    if not text.startswith(_LEDGER_HEADER):
        raise ConflictError("ledger schema conflicts with P2S finalization")
    return text


def _ledger_row(timestamp: str, key: str, verification: str, relative: str, fingerprint: str) -> str:
    return f"| {timestamp} | finalized | Work-Key={key}; result={verification}; archive={relative}; evidence={fingerprint} |\n"


def _append_ledger(path: Path, row: str, key: str, fingerprint: str, validate: Callable[[], None]) -> None:
    text = _ledger_text(path)
    matches = [line for line in text.splitlines() if f"Work-Key={key};" in line]
    if matches:
        if len(matches) == 1 and f"evidence={fingerprint}" in matches[0]:
            return
        raise ConflictError("ledger already contains conflicting Work-Key")
    try:
        atomic_write_text(path, text + row, validate=validate)
    except OSError as error:
        raise ConfigError("unable to update ledger") from error


def _archive_metadata(path: Path, key: str) -> dict[str, object]:
    try:
        raw = _read_regular_bounded(path, _MAX_HANDOFF_BYTES, "archive")
        text = raw.decode("utf-8")
        if not text.startswith("---\n"):
            raise ValueError("missing frontmatter")
        front, _ = text[4:].split("\n---\n", 1)
        data = _json(front.encode("utf-8"), "archive")
    except (OSError, OverflowError, UnicodeError, ValueError) as error:
        raise ConflictError("existing archive conflicts with finalization") from error
    if not isinstance(data, dict) or data.get("workKey") != key:
        raise ConflictError("existing archive conflicts with finalization")
    return data


def _update_active(root: Path, key: str, lifecycle: str | None, verification: str, items: list[dict[str, object]], timestamp: str) -> None:
    store = ActiveIndexStore(root)
    with exclusive_lock(store.lock_path):
        records = store.load()
        found = False
        updated: list[dict[str, Any]] = []
        terminal_count = sum(item.get("verification") in TERMINAL_ITEM_RESULTS for item in items)
        for original in records:
            record = dict(original)
            if record["workKey"] == key:
                found = True
                if lifecycle is None:
                    continue
                record["lifecycleState"] = lifecycle
                record["verificationResult"] = verification
                record["updatedAt"] = timestamp
                record["itemCounts"] = {"total": len(items), "terminal": terminal_count}
            updated.append(record)
        try:
            store.replace(updated, locked=True)
        except OSError as error:
            raise ConfigError("unable to update active index") from error


def _remove_handoff(path: Path, expected: os.stat_result) -> None:
    try:
        _reject_linked_components(path, "handoff")
        current = path.lstat()
        if _stat_identity(current) != _stat_identity(expected) or not stat.S_ISREG(current.st_mode):
            raise ConflictError("handoff changed before removal")
        path.unlink()
    except FileNotFoundError:
        return
    except ConflictError:
        raise
    except OSError as error:
        raise ConfigError("unable to remove finalized handoff") from error


def _retry_terminal(root: Path, key: str, fingerprint: str) -> bool:
    ledger = root / ".agent-coordination" / "ledger.md"
    text = _ledger_text(ledger)
    matches = [line for line in text.splitlines() if f"Work-Key={key};" in line]
    if not matches:
        return False
    if len(matches) != 1 or f"evidence={fingerprint}" not in matches[0]:
        raise ConflictError("ledger already contains conflicting Work-Key")
    marker = "archive="
    relative = matches[0].split(marker, 1)[1].split(";", 1)[0]
    if not relative.startswith(".agent-coordination/archive/") or ".." in PurePosixPath(relative).parts:
        raise ConflictError("ledger archive path is unsafe")
    archive = root.joinpath(*PurePosixPath(relative).parts)
    metadata = _archive_metadata(archive, key)
    if metadata.get("finalizeFingerprint") != fingerprint:
        raise ConflictError("existing archive conflicts with finalization")
    _update_active(root, key, None, str(metadata.get("verificationResult")), list(metadata.get("items", [])), str(metadata.get("finalizedAt")))
    return True


def finalize(
    repo: Path,
    work_key: str,
    verification: str,
    memory_disposition: str,
    evidence_path: Path,
    next_lifecycle: str | None,
) -> None:
    key = _validated_work_key(work_key)
    if key is None:
        raise ConfigError("Work-Key must be a safe identifier")
    if verification not in _FINAL_RESULTS:
        raise ConfigError("verification result is invalid")
    if memory_disposition not in _MEMORY_DISPOSITIONS:
        raise ConfigError("memory disposition is invalid")
    if verification == "partial":
        if next_lifecycle not in {"active", "blocked"}:
            raise ConfigError("partial requires next lifecycle active or blocked")
    elif next_lifecycle is not None:
        raise ConfigError("terminal verification must not set next lifecycle")
    if memory_disposition == "failed" and verification != "partial":
        raise ConfigError("failed memory disposition requires partial verification")
    evidence_data = _read_evidence(Path(evidence_path))
    fingerprint = _fingerprint(key, verification, memory_disposition, evidence_data)
    root = _repository_root(Path(repo))
    coordination = root / ".agent-coordination"
    runtime = coordination / "runtime"
    locks = runtime / "locks"
    for path in (coordination, runtime, locks):
        try:
            path.mkdir(exist_ok=True)
        except OSError as error:
            raise ConfigError("unsafe coordination directory") from error
        _directory_identity(path)
    lock_directories = (root, coordination, runtime, locks)
    lock_identities = tuple(_directory_identity(path) for path in lock_directories)
    validate_lock = lambda: _validate_directories(lock_directories, lock_identities)
    lock = locks / "finalize.lock"
    with exclusive_lock(lock, validate=validate_lock):
        handoff_path = coordination / "handoffs" / f"{key}.md"
        if not handoff_path.exists():
            if verification == "partial" or not _retry_terminal(root, key, fingerprint):
                raise ConfigError("selected handoff does not exist")
            return
        result = consume(root, key)
        metadata, body, handoff_path = _read_handoff(root, key)
        handoff_stat = handoff_path.lstat()
        if not result.snapshot_matches and verification != "partial":
            raise ConflictError("handoff snapshot differs from current repository")
        items = [dict(item) for item in metadata["items"]]
        known = {str(item["id"]): item for item in items}
        item_results = evidence_data["items"]
        for item_id, item_result in item_results.items():
            if item_id not in known:
                raise ConfigError(f"evidence contains unknown item: {item_id}")
            if item_result not in TERMINAL_ITEM_RESULTS:
                raise ConfigError("evidence item result must be terminal")
            known[item_id]["verification"] = item_result
        terminal = verification in TERMINAL_ITEM_RESULTS
        if terminal and any(item.get("required", True) and item.get("verification") not in TERMINAL_ITEM_RESULTS for item in items):
            raise ConfigError("required item is not terminal")
        profile_name = metadata.get("profile", metadata.get("verificationProfile"))
        config = load_config(coordination / "config.json")
        profiles = config.get("verificationProfiles")
        if not isinstance(profiles, dict) or profile_name not in profiles:
            raise ConfigError("handoff verification profile does not exist")
        profile_ok, failures = validate_profile_evidence(profiles[profile_name], evidence_data["tests"])
        if terminal and not profile_ok:
            raise ConfigError(f"verification profile failed: {failures}")
        if terminal and memory_required(metadata) and memory_disposition != "updated":
            raise ConfigError("durable memory requires updated disposition")
        timestamp = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        recorded = dict(metadata)
        recorded["items"] = items
        recorded["verificationResult"] = verification
        recorded["memoryDisposition"] = memory_disposition
        recorded["evidence"] = evidence_data
        recorded["finalizedAt"] = timestamp
        recorded["finalizeFingerprint"] = fingerprint
        if verification == "partial":
            recorded["lifecycle"] = next_lifecycle
            handoff_directories = (root, coordination, handoff_path.parent)
            handoff_identities = tuple(
                _directory_identity(path) for path in handoff_directories
            )
            validate_handoff = lambda: _validate_directories(
                handoff_directories, handoff_identities
            )
            try:
                atomic_write_text(
                    handoff_path,
                    _render(recorded, body),
                    validate=validate_handoff,
                )
            except OSError as error:
                raise ConfigError("unable to update partial handoff") from error
            _update_active(root, key, next_lifecycle, "partial", items, timestamp)
            return
        recorded["lifecycle"] = "archived"
        month = timestamp[:7]
        ledger, archive_month, directories, identities = _output_paths(root, month)
        validate_outputs = lambda: _validate_directories(directories, identities)
        archive = archive_month / f"{key}.md"
        archive_text = _render(recorded, body)
        ledger_text = _ledger_text(ledger)
        ledger_matches = [
            line for line in ledger_text.splitlines() if f"Work-Key={key};" in line
        ]
        if ledger_matches and (
            len(ledger_matches) != 1
            or f"evidence={fingerprint}" not in ledger_matches[0]
        ):
            raise ConflictError("ledger already contains conflicting Work-Key")
        if archive.exists():
            existing = _archive_metadata(archive, key)
            if existing.get("finalizeFingerprint") != fingerprint:
                raise ConflictError("existing archive conflicts with finalization")
            archived_at = existing.get("finalizedAt")
            if not isinstance(archived_at, str) or not archived_at:
                raise ConflictError("existing archive conflicts with finalization")
            timestamp = archived_at
        else:
            try:
                create_text_exclusive(archive, archive_text, validate=validate_outputs)
            except FileExistsError as error:
                raise ConflictError("archive was created concurrently") from error
            except OSError as error:
                raise ConfigError("unable to publish archive") from error
        relative = archive.relative_to(root).as_posix()
        row = _ledger_row(timestamp, key, verification, relative, fingerprint)
        _append_ledger(ledger, row, key, fingerprint, validate_outputs)
        _update_active(root, key, None, verification, items, timestamp)
        _remove_handoff(handoff_path, handoff_stat)
