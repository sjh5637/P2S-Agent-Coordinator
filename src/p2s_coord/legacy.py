"""Read-only legacy discovery plus reviewed migration, detach, and reopen flows."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
import re
import stat

from .atomic import create_text_exclusive, recoverable_lock
from .context_service import _validated_work_key
from .errors import ConfigError, ConflictError
from .finalize_service import (
    TERMINAL_ITEM_RESULTS,
    _existing_archives,
    _ledger_text,
    _read_archive,
    _read_handoff,
    _safe_ledger_archive,
    _update_active,
)
from .handoff_service import (
    _directory_identity,
    _read_regular_bounded,
    _reject_linked_components,
)
from .markers import remove_marker
from .planning import FileMutation, FileObservation, MutationPlan


_MAX_SOURCE_BYTES = 1024 * 1024
_MAX_ENTRIES = 1024
_MAX_P2S_FILES = 4096
_MAX_REOPEN_HISTORY = 256
_MAX_REASON_BYTES = 4096
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_KEY_FIELD = re.compile(r"^[ \t]*(?:[-*][ \t]+)?Work-Key:[ \t]*(.*?)[ \t]*$")
_KEY_VALUE = re.compile(r"`?([a-z0-9](?:[a-z0-9-]{0,126}[a-z0-9])?)`?")
_FINAL_FIELDS = {
    "memoryDisposition",
    "evidence",
    "finalizedAt",
    "finalizeFingerprint",
}
_ARCHIVE_MONTH = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])")
_GENERATION_ARCHIVE = re.compile(r"(.+)\.r([1-9][0-9]{0,2})")


def _safe_key(value: str) -> str:
    try:
        key = _validated_work_key(value)
    except ConfigError:
        raise
    if key is None:
        raise ConfigError("Work-Key must be a safe identifier")
    return key


def _read_optional(repo: Path, name: str, field: str) -> str | None:
    path = repo / name
    try:
        _reject_linked_components(path, field)
        if not path.exists():
            return None
        raw = _read_regular_bounded(path, _MAX_SOURCE_BYTES, field)
        return raw.decode("utf-8")
    except ConfigError:
        raise
    except OverflowError as error:
        raise ConfigError(f"{field} is too large for bounded processing") from error
    except (OSError, UnicodeError) as error:
        raise ConfigError(f"unable to read {field} safely") from error


def _key_occurrences(source: str, field: str) -> list[tuple[str, int]]:
    matches: list[tuple[str, int]] = []
    offset = 0
    for line in source.splitlines(keepends=True):
        match = _KEY_FIELD.fullmatch(line.rstrip("\r\n"))
        if match is not None:
            value = match.group(1)
            key_match = _KEY_VALUE.fullmatch(value)
            if key_match is None:
                raise ConfigError(f"{field} contains an unsafe Work-Key")
            matches.append((_safe_key(key_match.group(1)), offset))
            if len(matches) > _MAX_ENTRIES:
                raise ConfigError(f"{field} contains too many Work-Key entries")
        offset += len(line)
    return matches


def _blocks_from_source(source: str) -> dict[str, tuple[str, ...]]:
    matches = _key_occurrences(source, "legacy log")
    grouped: dict[str, list[str]] = {}
    for index, (key, start) in enumerate(matches):
        end = matches[index + 1][1] if index + 1 < len(matches) else len(source)
        grouped.setdefault(key, []).append(source[start:end])
    return {key: tuple(values) for key, values in grouped.items()}


def _blocks(repo: Path) -> dict[str, tuple[str, ...]]:
    source = _read_optional(repo, "AGENT_WORK_LOG.md", "legacy log")
    return {} if source is None else _blocks_from_source(source)


def legacy_keys(repo: Path) -> set[str]:
    return set(_blocks(Path(repo)))


def _ledger_keys_from_source(source: str) -> set[str]:
    keys = {key for key, _ in _key_occurrences(source, "legacy ledger")}
    for line in source.splitlines():
        marker = "Work-Key="
        if marker not in line:
            continue
        candidate = line.split(marker, 1)[1].split(";", 1)[0].strip()
        keys.add(_safe_key(candidate))
        if len(keys) > _MAX_ENTRIES:
            raise ConfigError("legacy ledger contains too many Work-Key entries")
    return keys


def _ledger_keys(repo: Path) -> set[str]:
    source = _read_optional(repo, "AGENT_WORK_LEDGER.md", "legacy ledger")
    return set() if source is None else _ledger_keys_from_source(source)


def _safe_p2s_keys(repo: Path) -> set[str]:
    handoffs = repo / ".agent-coordination" / "handoffs"
    keys: set[str] = set()
    if handoffs.exists():
        _directory_identity(handoffs)
        try:
            children = list(handoffs.iterdir())
        except OSError as error:
            raise ConfigError("unable to inspect P2S handoffs safely") from error
        if len(children) > _MAX_P2S_FILES:
            raise ConfigError("P2S handoff collection is too large")
        for child in children:
            if child.suffix != ".md":
                continue
            try:
                child_stat = child.lstat()
            except OSError as error:
                raise ConfigError("unable to inspect P2S handoff safely") from error
            if (
                stat.S_ISLNK(child_stat.st_mode)
                or not stat.S_ISREG(child_stat.st_mode)
                or bool(
                    getattr(child_stat, "st_file_attributes", 0)
                    & _REPARSE_POINT
                )
            ):
                raise ConfigError("P2S handoff must be a regular non-linked file")
            generation_match = _GENERATION_ARCHIVE.fullmatch(child.stem)
            if generation_match is None:
                keys.add(_safe_key(child.stem))
            else:
                if int(generation_match.group(2)) > _MAX_REOPEN_HISTORY:
                    raise ConfigError("P2S archive generation is invalid")
                keys.add(_safe_key(generation_match.group(1)))
        _directory_identity(handoffs)
    archive_root = repo / ".agent-coordination" / "archive"
    if not archive_root.exists():
        return keys
    _directory_identity(archive_root)
    try:
        months = list(archive_root.iterdir())
    except OSError as error:
        raise ConfigError("unable to inspect P2S archive safely") from error
    if len(months) > _MAX_P2S_FILES:
        raise ConfigError("P2S archive collection is too large")
    file_count = 0
    for month in months:
        if _ARCHIVE_MONTH.fullmatch(month.name) is None:
            continue
        _directory_identity(month)
        try:
            children = list(month.iterdir())
        except OSError as error:
            raise ConfigError("unable to inspect P2S archive safely") from error
        file_count += len(children)
        if file_count > _MAX_P2S_FILES:
            raise ConfigError("P2S archive collection is too large")
        for child in children:
            if child.suffix != ".md":
                continue
            child_stat = child.lstat()
            if (
                stat.S_ISLNK(child_stat.st_mode)
                or not stat.S_ISREG(child_stat.st_mode)
                or bool(
                    getattr(child_stat, "st_file_attributes", 0)
                    & _REPARSE_POINT
                )
            ):
                raise ConfigError("P2S archive must be a regular non-linked file")
            generation_match = _GENERATION_ARCHIVE.fullmatch(child.stem)
            if generation_match is None:
                keys.add(_safe_key(child.stem))
            else:
                if int(generation_match.group(2)) > _MAX_REOPEN_HISTORY:
                    raise ConfigError("P2S archive generation is invalid")
                keys.add(_safe_key(generation_match.group(1)))
        _directory_identity(month)
    _directory_identity(archive_root)
    return keys


def p2s_keys(repo: Path) -> set[str]:
    return _safe_p2s_keys(Path(repo))


def detect_duplicate_keys(repo: Path) -> tuple[str, ...]:
    root = Path(repo)
    return tuple(sorted(legacy_keys(root) & p2s_keys(root)))


def _classify(
    blocks: dict[str, tuple[str, ...]], ledger: set[str]
) -> dict[str, str]:
    classifications: dict[str, str] = {}
    for key, pieces in blocks.items():
        latest = pieces[-1].casefold()
        if "verified-complete" in latest:
            classification = "terminal"
        elif any(state in latest for state in ("reported", "partial", "active")):
            classification = "active"
        elif "ignored" in latest:
            classification = "ignored"
        elif key in ledger:
            classification = "terminal"
        else:
            classification = "ambiguous"
        classifications[key] = classification
    return classifications


def classify_legacy_entries(repo: Path) -> dict[str, str]:
    root = Path(repo)
    return _classify(_blocks(root), _ledger_keys(root))


def build_migration_plan(repo: Path) -> MutationPlan:
    root = Path(repo)
    log_source = _read_optional(root, "AGENT_WORK_LOG.md", "legacy log")
    ledger_source = _read_optional(root, "AGENT_WORK_LEDGER.md", "legacy ledger")
    blocks = {} if log_source is None else _blocks_from_source(log_source)
    ledger = set() if ledger_source is None else _ledger_keys_from_source(ledger_source)
    classifications = _classify(blocks, ledger)
    duplicates = tuple(sorted(set(blocks) & p2s_keys(root)))
    if duplicates:
        raise ConflictError(
            "Work-Key exists in legacy and P2S: " + ", ".join(duplicates)
        )
    mutations: list[FileMutation] = []
    for key, classification in sorted(classifications.items()):
        if classification != "terminal":
            continue
        relative = f".agent-coordination/archive/legacy/{key}.md"
        target = root / Path(relative)
        _reject_linked_components(target, "legacy migration target")
        metadata = {
            "schemaVersion": 1,
            "workKey": key,
            "source": "AGENT_WORK_LOG.md",
            "migrationClassification": classification,
        }
        body = (
            "---\n"
            + json.dumps(metadata, ensure_ascii=False, sort_keys=True)
            + "\n---\n"
            + f"# Legacy migration candidate: {key}\n\n"
            + "".join(blocks[key])
        )
        if len(body.encode("utf-8")) > _MAX_SOURCE_BYTES:
            raise ConfigError("legacy migration candidate is too large")
        mutations.append(FileMutation.capture(root, relative, body))
    review = tuple(
        key
        for key, value in sorted(classifications.items())
        if value in {"active", "ambiguous"}
    )
    metadata = {
        "classifications": classifications,
        "requiresUserReview": review,
        "sourcePreserved": True,
        "sourceHashes": {
            "AGENT_WORK_LOG.md": None
            if log_source is None
            else hashlib.sha256(log_source.encode("utf-8")).hexdigest(),
            "AGENT_WORK_LEDGER.md": None
            if ledger_source is None
            else hashlib.sha256(ledger_source.encode("utf-8")).hexdigest(),
        },
    }
    observations = (
        FileObservation.from_bytes(
            root,
            "AGENT_WORK_LOG.md",
            b"" if log_source is None else log_source.encode("utf-8"),
            existed=log_source is not None,
        ),
        FileObservation.from_bytes(
            root,
            "AGENT_WORK_LEDGER.md",
            b"" if ledger_source is None else ledger_source.encode("utf-8"),
            existed=ledger_source is not None,
        ),
    )
    return MutationPlan.create(root, tuple(mutations), metadata, observations)


def build_detach_plan(repo: Path) -> MutationPlan:
    root = Path(repo)
    mutations: list[FileMutation] = []
    for name in ("AGENTS.md", "CLAUDE.md"):
        source = _read_optional(root, name, name)
        if source is None:
            continue
        updated = remove_marker(source)
        if updated != source:
            mutations.append(FileMutation.capture(root, name, updated))
    return MutationPlan.create(
        root,
        tuple(mutations),
        {"recordsPreserved": True, "markerFiles": tuple(item.relative_path for item in mutations)},
    )


def ensure_new_key_allowed(repo: Path, work_key: str, legacy_state: str) -> None:
    key = _safe_key(work_key)
    if legacy_state not in {"legacy-active", "transition", "p2s-active"}:
        raise ConfigError("legacy state is invalid")
    if legacy_state == "legacy-active":
        raise ConflictError("P2S writes are disabled while legacy-active")
    legacy = legacy_keys(Path(repo))
    p2s = p2s_keys(Path(repo))
    if key in legacy and key in p2s:
        raise ConflictError(f"Work-Key exists in legacy and P2S: {key}")
    if legacy_state == "transition" and key in legacy:
        raise ConflictError(f"legacy Work-Key must finish or migrate first: {key}")


def _reason(value: str) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value.encode("utf-8")) > _MAX_REASON_BYTES
        or any(ord(character) < 32 for character in value)
    ):
        raise ConfigError("reopen reason must be nonempty bounded text")
    return value.strip()


def _history(value: object) -> list[dict[str, str]]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > _MAX_REOPEN_HISTORY:
        raise ConflictError("archive reopen history is invalid")
    result: list[dict[str, str]] = []
    for event in value:
        if not isinstance(event, dict) or set(event) != {"reason", "reopenedAt", "archive"}:
            raise ConflictError("archive reopen history is invalid")
        if any(not isinstance(event[field], str) for field in event):
            raise ConflictError("archive reopen history is invalid")
        result.append(dict(event))
    return result


def _render(metadata: dict[str, object], body: str) -> str:
    text = (
        "---\n"
        + json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True)
        + "\n---\n"
        + body
    )
    if len(text.encode("utf-8")) > _MAX_SOURCE_BYTES:
        raise ConfigError("reopened handoff is too large")
    return text


def _read_reopened(root: Path, key: str) -> tuple[dict[str, object], str]:
    try:
        metadata, body, _, _ = _read_handoff(root, key)
    except (ConfigError, OSError, OverflowError, UnicodeError, ValueError) as error:
        raise ConflictError("existing handoff conflicts with reopen") from error
    return metadata, body


def _same_reopen(
    existing: tuple[dict[str, object], str],
    expected: dict[str, object],
    body: str,
    reason: str,
    archive: str,
) -> bool:
    metadata, existing_body = existing
    if existing_body != body or metadata.get("lifecycle") != "active":
        return False
    existing_history = _history(metadata.get("reopenHistory"))
    if not existing_history:
        return False
    last = existing_history[-1]
    if last["reason"] != reason or last["archive"] != archive:
        return False
    stable_existing = dict(metadata)
    stable_expected = dict(expected)
    stable_existing.pop("reopenHistory", None)
    stable_expected.pop("reopenHistory", None)
    return stable_existing == stable_expected


def _canonical_archive(root: Path, key: str) -> Path:
    ledger = root / ".agent-coordination" / "ledger.md"
    text = _ledger_text(ledger)
    matches = [line for line in text.splitlines() if f"Work-Key={key};" in line]
    if len(matches) > 1:
        raise ConflictError("ledger contains ambiguous Work-Key rows")
    if matches:
        archive = _safe_ledger_archive(root, key, matches[0])
        _read_archive(archive, key)
        return archive
    archives = _existing_archives(root, key)
    if len(archives) != 1:
        raise ConflictError(f"expected one canonical archive, found {len(archives)}")
    return archives[0]


def reopen(repo: Path, work_key: str, reason: str) -> Path:
    root = Path(repo).resolve(strict=True)
    key = _safe_key(work_key)
    explanation = _reason(reason)
    archive = _canonical_archive(root, key)
    archived, body = _read_archive(archive, key)
    history = _history(archived.get("reopenHistory"))
    if len(history) >= _MAX_REOPEN_HISTORY:
        raise ConflictError("archive reopen history limit reached")
    reopened = {field: value for field, value in archived.items() if field not in _FINAL_FIELDS}
    reopened["lifecycle"] = "active"
    reopened["verificationResult"] = "partial"
    relative_archive = archive.relative_to(root).as_posix()
    timestamp = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    reopened["reopenHistory"] = [
        *history,
        {"reason": explanation, "reopenedAt": timestamp, "archive": relative_archive},
    ]
    text = _render(reopened, body)

    from .handoff_service import _safe_output_path

    target, directories, identities = _safe_output_path(root, key)

    def validate() -> None:
        if tuple(_directory_identity(path) for path in directories) != identities:
            raise ConfigError("unsafe handoff directory identity changed")

    lock = root / ".agent-coordination" / "runtime" / "locks" / f"handoff-{key}.lock"
    with recoverable_lock(lock, validate=validate):
        if target.exists():
            if not _same_reopen(
                _read_reopened(root, key),
                reopened,
                body,
                explanation,
                relative_archive,
            ):
                raise ConflictError("existing handoff conflicts with reopen")
            existing, _ = _read_reopened(root, key)
            timestamp = _history(existing["reopenHistory"])[-1]["reopenedAt"]
            reopened = existing
        else:
            try:
                create_text_exclusive(target, text, validate=validate)
            except FileExistsError as error:
                raise ConflictError("handoff was published concurrently") from error
        items = reopened.get("items")
        if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
            raise ConflictError("archive items are invalid")
        summary = next((line.strip("# ") for line in body.splitlines() if line.strip()), key)
        _update_active(
            root,
            key,
            "active",
            "partial",
            [dict(item) for item in items],
            timestamp,
            claimless_metadata=reopened,
            summary=summary,
        )
        validate()
    return target
