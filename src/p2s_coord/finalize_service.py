"""Safely consume, verify, and finalize one selected handoff."""

from __future__ import annotations

from contextlib import nullcontext
import hashlib
import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
from typing import Any, Callable

from .atomic import (
    atomic_write_bytes,
    atomic_write_text,
    create_text_exclusive,
    recoverable_lock,
    unlink_if_unchanged,
)
from .config import load_config
from .context_service import _validated_work_key
from .errors import ConfigError, ConflictError, StateConsistencyError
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
from .snapshots import _repository_root, capture_snapshot
from .state_store import ACTIVE_RECORD_LIMIT, ActiveIndexStore


TERMINAL_ITEM_RESULTS = {"complete", "accepted-no-change", "superseded"}
_FINAL_RESULTS = TERMINAL_ITEM_RESULTS | {"partial"}
_MEMORY_DISPOSITIONS = {"updated", "not-required", "failed"}
_DURABLE_REASONS = {
    "architecture", "data-contract", "security-rule",
    "durable-user-decision", "project-rule", "persistent-risk",
}
_MAX_HANDOFF_BYTES = 1024 * 1024
_MAX_EVIDENCE_BYTES = 1024 * 1024
_MAX_LEDGER_BYTES = 1024 * 1024
_MAX_ITEMS = 256
_MAX_FILES = 4096
_HASH = re.compile(r"[0-9a-f]{64}\Z")
_ARCHIVE_MONTH = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])\Z")
_LEDGER_HEADER = "# P2S Coordination Ledger\n\n| Timestamp | Event | Details |\n| --- | --- | --- |\n"
_FROM_ISOFORMAT = datetime.fromisoformat
_HANDOFF_BASE_KEYS = {
    "schemaVersion", "workKey", "recordedAt", "lifecycle",
    "verificationResult", "items", "tests", "risks", "documentImpact",
    "memoryCandidate", "memoryReasons", "profile", "updates", "claimScope",
    "claimOwner", "baseHead", "handoffHead", "snapshot",
}
_HANDOFF_FINAL_KEYS = {
    "memoryDisposition", "evidence", "finalizedAt", "finalizeFingerprint",
}
_HANDOFF_OPTIONAL_KEYS = {"reopenHistory"}


@dataclass(frozen=True)
class ConsumeResult:
    metadata: dict[str, object]
    snapshot_matches: bool
    changed_paths: tuple[str, ...]
    head_matches: bool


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


def _read_handoff(
    root: Path, key: str
) -> tuple[dict[str, object], str, Path, os.stat_result]:
    path = root / ".agent-coordination" / "handoffs" / f"{key}.md"
    try:
        before = path.lstat()
        raw = _read_regular_bounded(path, _MAX_HANDOFF_BYTES, "handoff")
        after = path.lstat()
        if _stat_identity(before) != _stat_identity(after):
            raise OSError("handoff identity changed while reading")
        text = raw.decode("utf-8")
        if not text.startswith("---\n"):
            raise ValueError("missing frontmatter")
        front, body = text[4:].split("\n---\n", 1)
        metadata = _json(
            front.encode("utf-8"), "handoff", reject_duplicates=True
        )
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
    accepted = {
        frozenset(canonical),
        frozenset(canonical | _HANDOFF_OPTIONAL_KEYS),
        frozenset(canonical | _HANDOFF_FINAL_KEYS),
        frozenset(canonical | _HANDOFF_FINAL_KEYS | _HANDOFF_OPTIONAL_KEYS),
    }
    if frozenset(metadata_keys) not in accepted:
        raise ConfigError("handoff metadata fields are invalid")
    if metadata.get("schemaVersion") != 1:
        raise ConfigError("handoff schemaVersion must be 1")
    lifecycle = metadata.get("lifecycle")
    if lifecycle not in {"handoff-pending", "active", "blocked", "paused"}:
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
    _validate_reopen_history(metadata.get("reopenHistory"), key)
    return metadata, body, path, before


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


def _consume_metadata(root: Path, metadata: dict[str, object]) -> ConsumeResult:
    files, snapshot_head = _snapshot_files(root, metadata)
    current = capture_snapshot(root)
    current_files = current["files"]
    changed = tuple(
        sorted(
            relative
            for relative in set(files) | set(current_files)
            if files.get(relative) != current_files.get(relative)
        )
    )
    handoff_head = metadata.get("handoffHead")
    if not isinstance(handoff_head, str) or not handoff_head:
        raise ConfigError("handoffHead is invalid")
    head_matches = current["head"] == snapshot_head == handoff_head
    return ConsumeResult(
        metadata,
        not changed and head_matches,
        changed,
        head_matches,
    )


def consume(repo: Path, work_key: str) -> ConsumeResult:
    key = _validated_work_key(work_key)
    if key is None:
        raise ConfigError("Work-Key must be a safe identifier")
    root = _repository_root(Path(repo))
    metadata, _, _, _ = _read_handoff(root, key)
    return _consume_metadata(root, metadata)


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


def _artifact_fingerprint(metadata: dict[str, object], body: str) -> str:
    canonical = dict(metadata)
    canonical.pop("finalizeFingerprint", None)
    canonical.pop("finalizedAt", None)
    payload = {"metadata": canonical, "body": body}
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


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


def _ledger_row(
    timestamp: str,
    key: str,
    verification: str,
    relative: str,
    fingerprint: str,
    generation: int = 0,
) -> str:
    return (
        f"| {timestamp} | finalized | Work-Key={key}; generation={generation}; "
        f"result={verification}; archive={relative}; evidence={fingerprint} |\n"
    )


def _ledger_generation(line: str) -> int:
    marker = "generation="
    if marker not in line:
        return 0
    value = line.split(marker, 1)[1].split(";", 1)[0]
    if not value.isascii() or not value.isdigit() or len(value) > 3:
        raise ConflictError("ledger generation is invalid")
    generation = int(value)
    if generation > 256:
        raise ConflictError("ledger generation is invalid")
    return generation


def _append_ledger(
    path: Path,
    row: str,
    key: str,
    fingerprint: str,
    validate: Callable[[], None],
    generation: int = 0,
) -> None:
    text = _ledger_text(path)
    matches = [line for line in text.splitlines() if f"Work-Key={key};" in line]
    if matches:
        if len(matches) != 1:
            raise ConflictError("ledger already contains conflicting Work-Key")
        old_generation = _ledger_generation(matches[0])
        if old_generation == generation and f"evidence={fingerprint}" in matches[0]:
            return
        if generation != old_generation + 1:
            raise ConflictError("ledger already contains conflicting Work-Key")
        lines = text.splitlines()
        lines[lines.index(matches[0])] = row.rstrip("\n")
        try:
            atomic_write_text(path, "\n".join(lines) + "\n", validate=validate)
        except OSError as error:
            raise ConfigError("unable to update ledger") from error
        return
    try:
        atomic_write_text(path, text + row, validate=validate)
    except OSError as error:
        raise ConfigError("unable to update ledger") from error


def _read_archive(path: Path, key: str) -> tuple[dict[str, object], str]:
    try:
        raw = _read_regular_bounded(path, _MAX_HANDOFF_BYTES, "archive")
        text = raw.decode("utf-8")
        if not text.startswith("---\n"):
            raise ValueError("missing frontmatter")
        front, body = text[4:].split("\n---\n", 1)
        data = _json(front.encode("utf-8"), "archive", reject_duplicates=True)
    except (ConfigError, OSError, OverflowError, UnicodeError, ValueError) as error:
        raise ConflictError("existing archive conflicts with finalization") from error
    if not isinstance(data, dict) or data.get("workKey") != key:
        raise ConflictError("existing archive conflicts with finalization")
    expected = _HANDOFF_BASE_KEYS | _HANDOFF_FINAL_KEYS
    if "verificationProfile" in data:
        expected = (expected - {"profile"}) | {"verificationProfile"}
    if set(data) not in (expected, expected | _HANDOFF_OPTIONAL_KEYS) or data.get("lifecycle") != "archived":
        raise ConflictError("existing archive conflicts with finalization")
    if _canonical_timestamp(data.get("finalizedAt")) is None:
        raise ConflictError("existing archive conflicts with finalization")
    try:
        _validate_reopen_history(data.get("reopenHistory"), key)
    except ConfigError as error:
        raise ConflictError("existing archive reopen history is invalid") from error
    return data, body


def _canonical_timestamp(value: object) -> str | None:
    if not isinstance(value, str) or not value.endswith("Z") or any(
        ord(character) < 32 for character in value
    ):
        return None
    try:
        parsed = _FROM_ISOFORMAT(value[:-1] + "+00:00")
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    canonical = parsed.astimezone(UTC).isoformat().replace("+00:00", "Z")
    return value if value == canonical else None


def _validate_reopen_history(value: object, key: str) -> None:
    if value is None:
        return
    if not isinstance(value, list) or not value or len(value) > 256:
        raise ConfigError("reopen history must contain 1-256 events")
    for index, event in enumerate(value):
        if not isinstance(event, dict) or set(event) != {
            "reason",
            "reopenedAt",
            "archive",
        }:
            raise ConfigError("reopen history event fields are invalid")
        reason = event.get("reason")
        if (
            not isinstance(reason, str)
            or not reason.strip()
            or len(reason.encode("utf-8")) > 4096
            or any(ord(character) < 32 for character in reason)
        ):
            raise ConfigError("reopen history reason is invalid")
        if _canonical_timestamp(event.get("reopenedAt")) is None:
            raise ConfigError("reopen history timestamp is invalid")
        archive = event.get("archive")
        if not isinstance(archive, str) or chr(92) in archive:
            raise ConfigError("reopen history archive path is invalid")
        windows = PureWindowsPath(archive)
        parts = PurePosixPath(archive).parts
        expected_name = f"{key}.md" if index == 0 else f"{key}.r{index}.md"
        if (
            PurePosixPath(archive).is_absolute()
            or windows.drive
            or windows.root
            or ".." in parts
            or len(parts) != 4
            or parts[:2] != (".agent-coordination", "archive")
            or not _ARCHIVE_MONTH.fullmatch(parts[2])
            or parts[3] != expected_name
        ):
            raise ConfigError("reopen history archive path is invalid")


def _safe_ledger_archive(root: Path, key: str, line: str) -> Path:
    marker = "archive="
    if marker not in line:
        raise ConflictError("ledger archive path is missing")
    relative = line.split(marker, 1)[1].split(";", 1)[0]
    windows = PureWindowsPath(relative)
    parts = PurePosixPath(relative).parts
    generation = _ledger_generation(line)
    expected_name = f"{key}.md" if generation == 0 else f"{key}.r{generation}.md"
    if (
        not relative
        or chr(92) in relative
        or PurePosixPath(relative).is_absolute()
        or windows.drive
        or windows.root
        or ".." in parts
        or len(parts) != 4
        or parts[:2] != (".agent-coordination", "archive")
        or not _ARCHIVE_MONTH.fullmatch(parts[2])
        or parts[3] != expected_name
        or normalize_repo_path(root, relative, False) != relative
    ):
        raise ConflictError("ledger archive path is unsafe")
    return root.joinpath(*parts)


def _existing_archives(
    root: Path, key: str, generation: int = 0
) -> list[Path]:
    archive_root = root / ".agent-coordination" / "archive"
    if not archive_root.exists():
        return []
    _directory_identity(archive_root)
    matches: list[Path] = []
    try:
        children = list(archive_root.iterdir())
    except OSError as error:
        raise ConfigError("unable to inspect archive") from error
    if len(children) > _MAX_FILES:
        raise ConfigError("archive has too many month directories")
    for child in children:
        if not _ARCHIVE_MONTH.fullmatch(child.name):
            continue
        _directory_identity(child)
        name = f"{key}.md" if generation == 0 else f"{key}.r{generation}.md"
        candidate = child / name
        if candidate.exists():
            matches.append(candidate)
    if len(matches) > 1:
        raise ConflictError("multiple archives conflict with finalization")
    return matches


def _update_active(
    root: Path,
    key: str,
    lifecycle: str | None,
    verification: str,
    items: list[dict[str, object]],
    timestamp: str,
    *,
    claimless_metadata: dict[str, object] | None = None,
    summary: str = "",
    ttl_minutes: int = 120,
    locked: bool = False,
) -> None:
    store = ActiveIndexStore(root)
    with (nullcontext() if locked else recoverable_lock(store.lock_path)):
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
        if lifecycle is not None and not found:
            if claimless_metadata is None:
                raise ConflictError("active index no longer contains Work-Key")
            if len(updated) >= ACTIVE_RECORD_LIMIT:
                raise ConflictError("active index is limited to 20 records")
            snapshot_files = dict(dict(claimless_metadata["snapshot"])["files"])
            scope = sorted(snapshot_files) or ["."]
            scope = [normalize_repo_path(root, path, store.case_insensitive) for path in scope]
            expires = (
                _FROM_ISOFORMAT(timestamp.replace("Z", "+00:00"))
                + timedelta(minutes=ttl_minutes)
            ).isoformat().replace("+00:00", "Z")
            updated.append({
                "workKey": key,
                "lifecycleState": lifecycle,
                "verificationResult": verification,
                "owner": "claimless",
                "scope": scope,
                "baseHead": str(claimless_metadata["baseHead"]),
                "claimedAt": timestamp,
                "expiresAt": expires,
                "updatedAt": timestamp,
                "summary": (summary.strip() or key)[:120],
                "itemCounts": {"total": len(items), "terminal": terminal_count},
            })
        try:
            store.replace(updated, locked=True)
        except OSError as error:
            raise ConfigError("unable to update active index") from error


def _remove_handoff(
    path: Path,
    expected: os.stat_result,
    validate: Callable[[], None] | None = None,
) -> None:
    try:
        _reject_linked_components(path, "handoff")
        unlink_if_unchanged(path, expected, validate=validate)
    except FileNotFoundError:
        return
    except ConflictError:
        raise
    except OSError as error:
        raise ConfigError("unable to remove finalized handoff") from error


def _retry_terminal(
    root: Path,
    key: str,
    verification: str,
    memory_disposition: str,
    evidence_data: dict[str, object],
    generation: int | None = None,
) -> tuple[dict[str, object], str] | None:
    ledger = root / ".agent-coordination" / "ledger.md"
    text = _ledger_text(ledger)
    matches = [line for line in text.splitlines() if f"Work-Key={key};" in line]
    if not matches:
        return None
    if len(matches) != 1:
        raise ConflictError("ledger already contains conflicting Work-Key")
    if generation is not None and _ledger_generation(matches[0]) != generation:
        return None
    archive = _safe_ledger_archive(root, key, matches[0])
    metadata, body = _read_archive(archive, key)
    fingerprint = _validate_archive_request(
        metadata, body, verification, memory_disposition, evidence_data
    )
    if f"evidence={fingerprint}" not in matches[0]:
        raise ConflictError("existing archive conflicts with finalization")
    return metadata, body


def _reopen_generation(metadata: dict[str, object]) -> int:
    history = metadata.get("reopenHistory")
    return len(history) if isinstance(history, list) else 0


def _archive_matches_handoff(
    archive: dict[str, object],
    archive_body: str,
    handoff: dict[str, object],
    handoff_body: str,
) -> bool:
    if archive_body != handoff_body:
        return False
    ignored = {
        "lifecycle", "verificationResult", "items",
        "memoryDisposition", "evidence", "finalizedAt", "finalizeFingerprint",
    }
    if any(
        archive.get(field) != value
        for field, value in handoff.items()
        if field not in ignored
    ):
        return False
    archive_items = archive.get("items")
    handoff_items = handoff.get("items")
    if not isinstance(archive_items, list) or not isinstance(handoff_items, list):
        return False
    def stable(items: list[object]) -> list[dict[str, object]]:
        result: list[dict[str, object]] = []
        for item in items:
            if not isinstance(item, dict):
                return []
            value = dict(item)
            value.pop("verification", None)
            result.append(value)
        return result
    return stable(archive_items) == stable(handoff_items)


def _validate_archive_request(
    metadata: dict[str, object],
    body: str,
    verification: str,
    memory_disposition: str,
    evidence_data: dict[str, object],
) -> str:
    fingerprint = _artifact_fingerprint(metadata, body)
    if (
        metadata.get("finalizeFingerprint") != fingerprint
        or metadata.get("verificationResult") != verification
        or metadata.get("memoryDisposition") != memory_disposition
        or metadata.get("evidence") != evidence_data
    ):
        raise ConflictError("existing archive conflicts with finalization")
    return fingerprint


def _validate_completion_evidence(
    metadata: dict[str, object],
    evidence_data: dict[str, object],
    verification: str,
    memory_disposition: str,
    config: dict[str, object],
) -> list[dict[str, object]]:
    items = [dict(item) for item in metadata["items"]]
    known = {str(item["id"]): item for item in items}
    item_results = evidence_data["items"]
    terminal = verification in TERMINAL_ITEM_RESULTS
    for item_id, item_result in item_results.items():
        if item_id not in known:
            raise ConfigError(f"evidence contains unknown item: {item_id}")
        if item_result not in TERMINAL_ITEM_RESULTS:
            raise ConfigError("evidence item result must be terminal")
        known[item_id]["verification"] = item_result
    if terminal:
        missing_required = sorted(
            str(item["id"])
            for item in items
            if item.get("required", True) and item["id"] not in item_results
        )
        if missing_required:
            raise ConfigError(
                "required item evidence is missing: " + ", ".join(missing_required)
            )
        if any(
            item.get("required", True)
            and item.get("verification") not in TERMINAL_ITEM_RESULTS
            for item in items
        ):
            raise ConfigError("required item is not terminal")
    profile_name = metadata.get("profile", metadata.get("verificationProfile"))
    profiles = config.get("verificationProfiles")
    if not isinstance(profiles, dict) or profile_name not in profiles:
        raise ConfigError("handoff verification profile does not exist")
    profile_ok, failures = validate_profile_evidence(
        profiles[profile_name], evidence_data["tests"]
    )
    if terminal and not profile_ok:
        raise ConfigError(f"verification profile failed: {failures}")
    if terminal and memory_required(metadata) and memory_disposition != "updated":
        raise ConfigError("durable memory requires updated disposition")
    return items


def _require_archive_items(
    metadata: dict[str, object], expected_items: list[dict[str, object]]
) -> None:
    if metadata.get("items") != expected_items:
        raise ConflictError("archive item evidence conflicts with finalization")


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
    root = _repository_root(Path(repo))
    coordination = root / ".agent-coordination"
    handoffs = coordination / "handoffs"
    runtime = coordination / "runtime"
    locks = runtime / "locks"
    for path in (coordination, handoffs, runtime, locks):
        try:
            path.mkdir(exist_ok=True)
        except OSError as error:
            raise ConfigError("unsafe coordination directory") from error
        _directory_identity(path)
    lock_directories = (root, coordination, handoffs, runtime, locks)
    lock_identities = tuple(_directory_identity(path) for path in lock_directories)
    validate_lock = lambda: _validate_directories(lock_directories, lock_identities)
    lock = locks / "finalize.lock"
    handoff_lock = locks / f"handoff-{key}.lock"
    with recoverable_lock(
        handoff_lock, validate=validate_lock
    ), recoverable_lock(lock, validate=validate_lock):
        config = load_config(coordination / "config.json")
        handoff_path = handoffs / f"{key}.md"
        if not handoff_path.exists():
            recovered = None if verification == "partial" else _retry_terminal(
                root, key, verification, memory_disposition, evidence_data
            )
            if recovered is None:
                raise ConfigError("selected handoff does not exist")
            recovered_metadata, _ = recovered
            recovered_items = _validate_completion_evidence(
                recovered_metadata,
                evidence_data,
                verification,
                memory_disposition,
                config,
            )
            _require_archive_items(recovered_metadata, recovered_items)
            _update_active(
                root,
                key,
                None,
                verification,
                recovered_items,
                str(recovered_metadata["finalizedAt"]),
            )
            return
        metadata, body, handoff_path, handoff_stat = _read_handoff(root, key)
        items = _validate_completion_evidence(
            metadata,
            evidence_data,
            verification,
            memory_disposition,
            config,
        )
        generation = _reopen_generation(metadata)
        if verification in TERMINAL_ITEM_RESULTS:
            recovered = _retry_terminal(
                root,
                key,
                verification,
                memory_disposition,
                evidence_data,
                generation,
            )
            if recovered is not None:
                recovered_metadata, recovered_body = recovered
                _require_archive_items(recovered_metadata, items)
                if not _archive_matches_handoff(
                    recovered_metadata, recovered_body, metadata, body
                ):
                    raise ConflictError(
                        "existing archive does not match current handoff"
                    )
                _update_active(
                    root,
                    key,
                    None,
                    verification,
                    items,
                    str(recovered_metadata["finalizedAt"]),
                )
                _remove_handoff(handoff_path, handoff_stat, validate_lock)
                return
            orphan_archives = _existing_archives(root, key, generation)
            if orphan_archives:
                orphan = orphan_archives[0]
                orphan_metadata, orphan_body = _read_archive(orphan, key)
                fingerprint = _validate_archive_request(
                    orphan_metadata,
                    orphan_body,
                    verification,
                    memory_disposition,
                    evidence_data,
                )
                _require_archive_items(orphan_metadata, items)
                if not _archive_matches_handoff(
                    orphan_metadata, orphan_body, metadata, body
                ):
                    raise ConflictError(
                        "existing archive does not match current handoff"
                    )
                archived_at = str(orphan_metadata["finalizedAt"])
                ledger, _, directories, identities = _output_paths(
                    root, orphan.parent.name
                )
                validate_outputs = lambda: _validate_directories(
                    directories, identities
                )
                relative = orphan.relative_to(root).as_posix()
                row = _ledger_row(
                    archived_at,
                    key,
                    verification,
                    relative,
                    fingerprint,
                    generation,
                )
                _append_ledger(
                    ledger,
                    row,
                    key,
                    fingerprint,
                    validate_outputs,
                    generation,
                )
                _update_active(
                    root,
                    key,
                    None,
                    verification,
                    items,
                    archived_at,
                )
                _remove_handoff(handoff_path, handoff_stat, validate_lock)
                return
        result = _consume_metadata(root, metadata)
        if not result.snapshot_matches and verification != "partial":
            raise ConflictError("handoff snapshot differs from current repository")
        terminal = verification in TERMINAL_ITEM_RESULTS
        timestamp = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        recorded = dict(metadata)
        recorded["items"] = items
        recorded["verificationResult"] = verification
        recorded["memoryDisposition"] = memory_disposition
        recorded["evidence"] = evidence_data
        recorded["finalizedAt"] = timestamp
        if verification == "partial":
            recorded["lifecycle"] = next_lifecycle
            recorded["finalizeFingerprint"] = _artifact_fingerprint(recorded, body)
            handoff_directories = (root, coordination, handoff_path.parent)
            handoff_identities = tuple(
                _directory_identity(path) for path in handoff_directories
            )
            validate_handoff = lambda: _validate_directories(
                handoff_directories, handoff_identities
            )
            claimless = not metadata.get("claimScope") and metadata.get("claimOwner") is None
            claim_policy = config.get("claimPolicy")
            ttl_minutes = (
                int(claim_policy.get("defaultTtlMinutes", 120))
                if isinstance(claim_policy, dict)
                else 120
            )
            summary = next(
                (line.strip() for line in reversed(body.splitlines()) if line.strip()),
                key,
            )
            store = ActiveIndexStore(root)
            with recoverable_lock(store.lock_path, validate=validate_lock):
                active_existed = store.path.exists()
                active_before = store.path.read_bytes() if active_existed else b""
                handoff_before = _read_regular_bounded(
                    handoff_path, _MAX_HANDOFF_BYTES, "handoff"
                )
                try:
                    atomic_write_text(
                        handoff_path,
                        _render(recorded, body),
                        validate=validate_handoff,
                    )
                    _update_active(
                        root,
                        key,
                        next_lifecycle,
                        "partial",
                        items,
                        timestamp,
                        claimless_metadata=metadata if claimless else None,
                        summary=summary,
                        ttl_minutes=ttl_minutes,
                        locked=True,
                    )
                except BaseException as primary_error:
                    try:
                        if active_existed:
                            atomic_write_bytes(
                                store.path,
                                active_before,
                                validate=validate_lock,
                            )
                        else:
                            if store.path.exists():
                                unlink_if_unchanged(
                                    store.path,
                                    store.path.stat(follow_symlinks=False),
                                    validate=validate_lock,
                                )
                        atomic_write_bytes(
                            handoff_path,
                            handoff_before,
                            validate=validate_handoff,
                        )
                    except BaseException as rollback_error:
                        raise StateConsistencyError(
                            "partial finalization", primary_error, rollback_error
                        ) from rollback_error
                    if isinstance(primary_error, OSError):
                        raise ConfigError(
                            "unable to update partial handoff"
                        ) from primary_error
                    raise
            return
        recorded["lifecycle"] = "archived"
        fingerprint = _artifact_fingerprint(recorded, body)
        recorded["finalizeFingerprint"] = fingerprint
        month = timestamp[:7]
        ledger, archive_month, directories, identities = _output_paths(root, month)
        validate_outputs = lambda: _validate_directories(directories, identities)
        existing_archives = _existing_archives(root, key, generation)
        archive_name = f"{key}.md" if generation == 0 else f"{key}.r{generation}.md"
        archive = (
            existing_archives[0]
            if existing_archives
            else archive_month / archive_name
        )
        archive_text = _render(recorded, body)
        ledger_text = _ledger_text(ledger)
        ledger_matches = [
            line for line in ledger_text.splitlines() if f"Work-Key={key};" in line
        ]
        if ledger_matches:
            if len(ledger_matches) != 1:
                raise ConflictError("ledger already contains conflicting Work-Key")
            old_generation = _ledger_generation(ledger_matches[0])
            if old_generation == generation:
                if f"evidence={fingerprint}" not in ledger_matches[0]:
                    raise ConflictError("ledger already contains conflicting Work-Key")
            elif generation != old_generation + 1:
                raise ConflictError("ledger already contains conflicting Work-Key")
        if archive.exists():
            existing, existing_body = _read_archive(archive, key)
            archived_at = existing.get("finalizedAt")
            expected = dict(recorded)
            expected["finalizedAt"] = archived_at
            if existing != expected or existing_body != body:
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
        row = _ledger_row(
            timestamp, key, verification, relative, fingerprint, generation
        )
        _append_ledger(
            ledger,
            row,
            key,
            fingerprint,
            validate_outputs,
            generation,
        )
        _update_active(root, key, None, verification, items, timestamp)
        _remove_handoff(handoff_path, handoff_stat, validate_lock)
