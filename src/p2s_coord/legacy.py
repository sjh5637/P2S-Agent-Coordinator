"""Read-only legacy discovery plus reviewed migration, detach, and reopen flows."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
import re
import subprocess

from .atomic import create_text_exclusive, recoverable_lock
from .bounded_subprocess import OutputTooLarge, run_bounded
from .claims import ClaimService
from .context_service import _validated_work_key
from .errors import ConfigError, ConflictError
from .finalize_service import (
    TERMINAL_ITEM_RESULTS,
    _ledger_text,
    _json,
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
from .planning import (
    FileMutation,
    FileObservation,
    MutationPlan,
    RepositoryObservation,
)
from .state_store import ActiveIndexStore


_MAX_SOURCE_BYTES = 1024 * 1024
_MAX_ENTRIES = 1024
_MAX_P2S_FILES = 4096
_MAX_REOPEN_HISTORY = 256
_MAX_REASON_BYTES = 4096
_MAX_GIT_STATUS_BYTES = 8 * 1024 * 1024
_MAX_RECORDED_COMMITS = 256
_MAX_LEGACY_LINE_BYTES = 16 * 1024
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
_TOP_LEVEL_STATUS = re.compile(
    r"^-[ \t]+상태:[ \t]*`?([a-z]+(?:-[a-z]+)*)`?(?:[ \t].*)?$"
)
_RECORDED_COMMIT = re.compile(
    r"(?<![0-9A-Za-z])([0-9a-f]{7,64})(?![0-9A-Za-z])", re.IGNORECASE
)
_EXPLICIT_GIT_CONTEXT = re.compile(
    r"(?:현재[ \t]+HEAD|\bHEAD\b|\bcommits?\b|커밋|\bBASE\b|Git[ \t]*상태)",
    re.IGNORECASE,
)
_LABELED_COMMIT = re.compile(
    r"(?:현재[ \t]+HEAD|\bHEAD\b|\bcommits?\b|커밋|\bBASE\b)"
    r"[ \t]*(?::|=|#)?[ \t]*`?"
    r"([0-9a-f]{7,64})`?(?![0-9A-Za-z])",
    re.IGNORECASE,
)
_QUOTED_COMMIT = re.compile(r"`([0-9a-f]{7,64})`")
_P2S_LEDGER_KEY = re.compile(
    r"^\|[^|]*\|[ \t]*finalized[ \t]*\|[ \t]*Work-Key=([^;]+);"
)
_CLAIM_KEYS = {
    "workKey", "owner", "ownerToken", "paths", "summary", "baseHead",
    "claimedAt", "updatedAt", "expiresAt",
}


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


def _read_path(path: Path, field: str, limit: int = _MAX_SOURCE_BYTES) -> bytes:
    try:
        _reject_linked_components(path, field)
        return _read_regular_bounded(path, limit, field)
    except OverflowError as error:
        raise ConfigError(f"{field} is too large for bounded processing") from error
    except (OSError, UnicodeError) as error:
        raise ConfigError(f"unable to read {field} safely") from error


def _children(path: Path, field: str) -> list[Path]:
    _reject_linked_components(path, field)
    if not path.exists():
        return []
    before = _directory_identity(path)
    try:
        children = list(path.iterdir())
    except OSError as error:
        raise ConfigError(f"unable to inspect {field} safely") from error
    if len(children) > _MAX_P2S_FILES:
        raise ConfigError(f"{field} collection is too large")
    if _directory_identity(path) != before:
        raise ConfigError(f"{field} directory identity changed")
    return children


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


def _unquote_cell(value: str) -> str:
    return (
        value[1:-1]
        if len(value) >= 2 and value.startswith("`") and value.endswith("`")
        else value
    )


def _ledger_entries_from_source(
    source: str,
) -> dict[str, tuple[tuple[str | None, str], ...]]:
    entries: dict[str, list[tuple[str | None, str]]] = {}
    for key, offset in _key_occurrences(source, "legacy ledger"):
        end = source.find("\n", offset)
        end = len(source) if end < 0 else end + 1
        entries.setdefault(key, []).append((None, source[offset:end]))
    in_work_key_table = False
    for original_line in source.splitlines(keepends=True):
        line = original_line.rstrip("\r\n")
        if len(line.encode("utf-8")) > _MAX_LEGACY_LINE_BYTES:
            raise ConfigError("legacy ledger line is too large for bounded parsing")
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [cell.strip() for cell in stripped[1:-1].split("|")]
            if len(cells) >= 2 and cells[0] == "Work-Key":
                in_work_key_table = True
                continue
            if in_work_key_table and cells:
                if re.fullmatch(r":?-{3,}:?", cells[0]) is not None:
                    continue
                key = _safe_key(_unquote_cell(cells[0]))
                state = _unquote_cell(cells[1]) if len(cells) >= 2 else None
                entries.setdefault(key, []).append((state, original_line))
                if len(entries) > _MAX_ENTRIES:
                    raise ConfigError(
                        "legacy ledger contains too many Work-Key entries"
                    )
                continue
        elif stripped:
            in_work_key_table = False
        marker = "Work-Key="
        if marker not in line:
            continue
        candidate = line.split(marker, 1)[1].split(";", 1)[0].strip()
        key = _safe_key(candidate)
        entries.setdefault(key, []).append((None, original_line))
        if len(entries) > _MAX_ENTRIES:
            raise ConfigError("legacy ledger contains too many Work-Key entries")
    return {key: tuple(values) for key, values in entries.items()}


def _ledger_keys_from_source(source: str) -> set[str]:
    return set(_ledger_entries_from_source(source))


def _ledger_keys(repo: Path) -> set[str]:
    source = _read_optional(repo, "AGENT_WORK_LEDGER.md", "legacy ledger")
    return set() if source is None else _ledger_keys_from_source(source)


def _ledger_entries(repo: Path) -> dict[str, tuple[tuple[str | None, str], ...]]:
    source = _read_optional(repo, "AGENT_WORK_LEDGER.md", "legacy ledger")
    return {} if source is None else _ledger_entries_from_source(source)


def _file_key(path: Path, *, allow_generation: bool) -> str:
    if path.suffix != ".md":
        raise ConfigError("P2S record filename is invalid")
    stem = path.stem
    generation_match = _GENERATION_ARCHIVE.fullmatch(stem) if allow_generation else None
    if generation_match is not None:
        generation = int(generation_match.group(2))
        if generation > _MAX_REOPEN_HISTORY:
            raise ConfigError("P2S archive generation is invalid")
        stem = generation_match.group(1)
    return _safe_key(stem)


def _record_file_key(path: Path, field: str, *, allow_generation: bool) -> str:
    _read_path(path, field)
    return _file_key(path, allow_generation=allow_generation)


def _p2s_ledger_keys(root: Path) -> set[str]:
    path = root / ".agent-coordination" / "ledger.md"
    _reject_linked_components(path, "P2S ledger")
    if not path.exists():
        return set()
    text = _ledger_text(path)
    keys: set[str] = set()
    for line in text.splitlines():
        match = _P2S_LEDGER_KEY.match(line)
        if match is None:
            continue
        keys.add(_safe_key(match.group(1)))
        if len(keys) > _MAX_ENTRIES:
            raise ConfigError("P2S ledger contains too many Work-Key entries")
    return keys


def _active_keys(root: Path) -> set[str]:
    path = root / ".agent-coordination" / "runtime" / "active.json"
    _reject_linked_components(path, "active index")
    if not path.exists():
        return set()
    data = _json(_read_path(path, "active index"), "active index", reject_duplicates=True)
    if not isinstance(data, dict) or set(data) != {"records"}:
        raise ConfigError("malformed active index")
    records = data["records"]
    ActiveIndexStore(root)._validate(records, persisted=True)
    assert isinstance(records, list)
    return {_safe_key(record["workKey"]) for record in records}


def _claim_keys(root: Path) -> set[str]:
    claims = root / ".agent-coordination" / "runtime" / "claims"
    keys: set[str] = set()
    service = ClaimService(root)
    for path in _children(claims, "P2S claims"):
        if path.suffix != ".json":
            raise ConfigError("claim filename is invalid")
        data = _json(_read_path(path, "claim"), "claim", reject_duplicates=True)
        if not isinstance(data, dict) or set(data) not in (
            _CLAIM_KEYS,
            _CLAIM_KEYS | {"previousOwner", "reason"},
        ):
            raise ConfigError("malformed claim file: fields are invalid")
        key = _safe_key(data.get("workKey"))
        for field in ("owner", "ownerToken"):
            if not isinstance(data.get(field), str) or not data[field].strip():
                raise ConfigError(f"malformed claim file: {field} is invalid")
        for field in ("summary", "baseHead"):
            if not isinstance(data.get(field), str):
                raise ConfigError(f"malformed claim file: {field} is invalid")
        paths = data.get("paths")
        if not isinstance(paths, list) or not paths or any(
            not isinstance(item, str) or not item.strip() for item in paths
        ):
            raise ConfigError("malformed claim file: paths are invalid")
        for field in ("claimedAt", "updatedAt", "expiresAt"):
            service._validate_iso_timestamp(data.get(field), field, malformed=True)
        if path != service._claim_path(key):
            raise ConfigError("malformed claim file: Work-Key does not match filename")
        keys.add(key)
    return keys


def _safe_p2s_keys(repo: Path) -> set[str]:
    handoffs = repo / ".agent-coordination" / "handoffs"
    keys: set[str] = set()
    for child in _children(handoffs, "P2S handoffs"):
        keys.add(_record_file_key(child, "P2S handoff", allow_generation=False))
    archive_root = repo / ".agent-coordination" / "archive"
    file_count = 0
    for month in _children(archive_root, "P2S archive"):
        if _ARCHIVE_MONTH.fullmatch(month.name) is None:
            continue
        children = _children(month, "P2S archive month")
        file_count += len(children)
        if file_count > _MAX_P2S_FILES:
            raise ConfigError("P2S archive collection is too large")
        for child in children:
            keys.add(_record_file_key(child, "P2S archive", allow_generation=True))
    keys.update(_p2s_ledger_keys(repo))
    keys.update(_active_keys(repo))
    keys.update(_claim_keys(repo))
    return keys


def p2s_keys(repo: Path) -> set[str]:
    return _safe_p2s_keys(Path(repo))


def detect_duplicate_keys(repo: Path) -> tuple[str, ...]:
    root = Path(repo)
    legacy = legacy_keys(root) | _ledger_keys(root)
    return tuple(sorted(legacy & p2s_keys(root)))


def _state_classification(state: str | None) -> str:
    if state in {"verified-complete", "accepted-no-change", "superseded"}:
        return "terminal"
    if state in {"reported", "partial", "verified-partial", "active"}:
        return "active"
    if state == "ignored":
        return "ignored"
    return "ambiguous"


def _ledger_classification(
    entries: tuple[tuple[str | None, str], ...] | None,
) -> str:
    if not entries:
        return "ambiguous"
    states = {state for state, _ in entries}
    if len(states) != 1:
        return "ambiguous"
    classifications = {_state_classification(state) for state, _ in entries}
    if "ambiguous" in classifications or len(classifications) != 1:
        return "ambiguous"
    return next(iter(classifications))


def _classify(
    blocks: dict[str, tuple[str, ...]],
    ledger: dict[str, tuple[tuple[str | None, str], ...]],
) -> dict[str, str]:
    classifications: dict[str, str] = {}
    for key in sorted(set(blocks) | set(ledger)):
        pieces = blocks.get(key)
        if pieces is not None:
            latest = pieces[-1]
            states = [
                match.group(1)
                for line in latest.splitlines()
                if (match := _TOP_LEVEL_STATUS.fullmatch(line)) is not None
            ]
        else:
            states = []
        if len(states) > 1:
            classification = "ambiguous"
        elif states:
            classification = _state_classification(states[0])
        else:
            classification = _ledger_classification(ledger.get(key))
        classifications[key] = classification
    return classifications


def classify_legacy_entries(repo: Path) -> dict[str, str]:
    root = Path(repo)
    return _classify(_blocks(root), _ledger_entries(root))


def _git_output(root: Path, *args: str, limit: int = 64 * 1024) -> bytes:
    command = [
        "git", "-C", str(root), "-c", "core.quotepath=false",
        "-c", "color.status=false", *args,
    ]
    try:
        return run_bounded(command, stdout_limit=limit).stdout
    except OutputTooLarge as error:
        raise ConfigError("Git output is too large for migration planning") from error
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", b"")
        if isinstance(detail, bytes):
            detail = detail.decode("utf-8", errors="replace").strip()
        raise ConfigError(f"Git repository is required for migration: {detail or error}") from error


def _migration_git_state(root: Path) -> bytes:
    resolved = root.resolve(strict=True)
    top = _git_output(resolved, "rev-parse", "--show-toplevel").decode(
        "utf-8", errors="strict"
    ).strip()
    if Path(top).resolve(strict=True) != resolved:
        raise ConfigError("Git migration root must be the worktree root")
    head = _git_output(resolved, "rev-parse", "HEAD").strip()
    branch = _git_output(resolved, "rev-parse", "--abbrev-ref", "HEAD").strip()
    status = _git_output(
        resolved,
        "status", "--porcelain=v1", "-z", "--untracked-files=all",
        limit=_MAX_GIT_STATUS_BYTES,
    )
    return b"head\0" + head + b"\0branch\0" + branch + b"\0status\0" + status


def _git_facts(root: Path, state: bytes) -> dict[str, object]:
    fields = state.split(b"\0", 5)
    if len(fields) != 6 or fields[:1] != [b"head"] or fields[2:3] != [b"branch"] or fields[4:5] != [b"status"]:
        raise ConfigError("Git migration state is malformed")
    status = fields[5]
    status_entries = status.count(b"\0")
    return {
        "head": fields[1].decode("ascii", errors="strict"),
        "branch": fields[3].decode("utf-8", errors="backslashreplace"),
        "status": {
            "clean": not status,
            "entryCount": status_entries,
            "sha256": hashlib.sha256(status).hexdigest(),
        },
    }


def _commit_reachable(root: Path, commit: str) -> bool:
    command = ["git", "-C", str(root), "merge-base", "--is-ancestor", commit, "HEAD"]
    try:
        run_bounded(command, stdout_limit=1024, stderr_limit=4096)
        return True
    except subprocess.CalledProcessError:
        return False
    except OutputTooLarge as error:
        raise ConfigError("Git reachability output is too large") from error
    except OSError as error:
        raise ConfigError("unable to check Git commit reachability") from error


def _recorded_commits(
    root: Path, blocks: dict[str, tuple[str, ...]]
) -> dict[str, tuple[dict[str, object], ...]]:
    result: dict[str, tuple[dict[str, object], ...]] = {}
    total = 0
    for key, entries in sorted(blocks.items()):
        seen: set[str] = set()
        commits: list[dict[str, object]] = []
        for entry in entries:
            candidates: list[str] = []
            for line in entry.splitlines():
                if _EXPLICIT_GIT_CONTEXT.search(line) is None:
                    continue
                candidates.extend(match.group(1) for match in _LABELED_COMMIT.finditer(line))
                candidates.extend(match.group(1) for match in _QUOTED_COMMIT.finditer(line))
                candidates.extend(
                    match.group(1)
                    for match in _RECORDED_COMMIT.finditer(line)
                    if any(character.isdigit() for character in match.group(1))
                    and any(character.lower() in "abcdef" for character in match.group(1))
                )
            for commit in candidates:
                commit = commit.lower()
                if commit in seen:
                    continue
                seen.add(commit)
                total += 1
                if total > _MAX_RECORDED_COMMITS:
                    raise ConfigError("legacy log contains too many recorded commits")
                commits.append(
                    {"commit": commit, "reachable": _commit_reachable(root, commit)}
                )
        result[key] = tuple(commits)
    return result


def build_migration_plan(repo: Path) -> MutationPlan:
    root = Path(repo).resolve(strict=True)
    git_state = _migration_git_state(root)
    log_source = _read_optional(root, "AGENT_WORK_LOG.md", "legacy log")
    ledger_source = _read_optional(root, "AGENT_WORK_LEDGER.md", "legacy ledger")
    blocks = {} if log_source is None else _blocks_from_source(log_source)
    ledger_entries = (
        {} if ledger_source is None else _ledger_entries_from_source(ledger_source)
    )
    ledger = set(ledger_entries)
    classifications = _classify(blocks, ledger_entries)
    recorded_sources = dict(blocks)
    for key, entries in ledger_entries.items():
        recorded_sources[key] = (
            *recorded_sources.get(key, ()),
            *(row for _, row in entries),
        )
    recorded_commits = _recorded_commits(root, recorded_sources)
    for key, commits in recorded_commits.items():
        if classifications.get(key) == "terminal" and any(
            not commit["reachable"] for commit in commits
        ):
            classifications[key] = "ambiguous"
    duplicates = tuple(sorted((set(blocks) | ledger) & p2s_keys(root)))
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
        sources: list[str] = []
        preserved: list[str] = []
        if key in blocks:
            sources.append("AGENT_WORK_LOG.md")
            preserved.append(
                "## Source: AGENT_WORK_LOG.md\n\n" + "".join(blocks[key])
            )
        if key in ledger_entries:
            sources.append("AGENT_WORK_LEDGER.md")
            preserved.append(
                "## Source: AGENT_WORK_LEDGER.md\n\n"
                + "".join(row for _, row in ledger_entries[key])
            )
        metadata = {
            "schemaVersion": 1,
            "workKey": key,
            "source": " + ".join(sources),
            "migrationClassification": classification,
        }
        body = (
            "---\n"
            + json.dumps(metadata, ensure_ascii=False, sort_keys=True)
            + "\n---\n"
            + f"# Legacy migration candidate: {key}\n\n"
            + "\n\n".join(preserved)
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
        "gitFacts": _git_facts(root, git_state),
        "recordedCommits": recorded_commits,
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
    git_observation = RepositoryObservation.from_bytes(
        "migration-git-state", git_state, _migration_git_state
    )
    return MutationPlan.create(
        root,
        tuple(mutations),
        metadata,
        observations,
        repository_observations=(git_observation,),
    )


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
    legacy = legacy_keys(Path(repo)) | _ledger_keys(Path(repo))
    p2s = p2s_keys(Path(repo))
    if key in legacy and key in p2s:
        raise ConflictError(f"Work-Key exists in legacy and P2S: {key}")
    if legacy_state in {"transition", "p2s-active"} and key in legacy:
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
    _reject_linked_components(ledger, "P2S ledger")
    text = _ledger_text(ledger)
    matches = [line for line in text.splitlines() if f"Work-Key={key};" in line]
    if len(matches) > 1:
        raise ConflictError("ledger contains ambiguous Work-Key rows")
    if matches:
        archive = _safe_ledger_archive(root, key, matches[0])
        _read_archive(archive, key)
        return archive
    archive_root = root / ".agent-coordination" / "archive"
    generations: dict[int, list[Path]] = {}
    for month in _children(archive_root, "P2S archive"):
        if _ARCHIVE_MONTH.fullmatch(month.name) is None:
            continue
        for candidate in _children(month, "P2S archive month"):
            if candidate.suffix != ".md":
                continue
            if candidate.name == f"{key}.md":
                generation = 0
            else:
                match = _GENERATION_ARCHIVE.fullmatch(candidate.stem)
                if match is None or match.group(1) != key:
                    continue
                generation = int(match.group(2))
                if generation > _MAX_REOPEN_HISTORY:
                    raise ConflictError("archive generation exceeds reopen limit")
            generations.setdefault(generation, []).append(candidate)
    if not generations:
        raise ConflictError("expected one canonical archive, found 0")
    latest = max(generations)
    if set(generations) != set(range(latest + 1)) or any(
        len(paths) != 1 for paths in generations.values()
    ):
        raise ConflictError("archive generations do not prove one canonical latest archive")
    previous_history: list[dict[str, str]] = []
    for generation in range(latest + 1):
        candidate = generations[generation][0]
        metadata, _ = _read_archive(candidate, key)
        history = _history(metadata.get("reopenHistory"))
        if len(history) != generation:
            raise ConflictError("archive generation history is incomplete")
        if generation:
            if history[:-1] != previous_history:
                raise ConflictError("archive generation history diverges")
            expected_previous = generations[generation - 1][0].relative_to(root).as_posix()
            if history[-1]["archive"] != expected_previous:
                raise ConflictError("archive generation history does not identify predecessor")
        previous_history = history
    return generations[latest][0]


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
