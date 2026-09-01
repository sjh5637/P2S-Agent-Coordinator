"""Build bounded public coordination context without scanning private history."""

import os
from pathlib import Path
import re
from typing import Any, Iterable

from .errors import ConfigError
from .git_facts import read_git_facts
from .paths import normalize_repo_path, paths_overlap
from .state_store import ActiveIndexStore


_WORK_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
_CONTEXT_TRUNCATION = "\n...[TRUNCATED]\n"
_HANDOFF_TRUNCATION = "\n...[HANDOFF TRUNCATED]\n"
_HANDOFF_LIMIT = 2048
_FORBIDDEN_STATUS_PATHS = (
    ".agent-coordination/handoffs/",
    ".agent-coordination/archive/",
    ".agent-coordination/runtime/claims/",
    "agent_work_log.md",
)


def _default_case_insensitive() -> bool:
    return os.name == "nt"


def _bounded_utf8(text: str, limit: int, marker: str) -> bytes:
    encoded = text.encode("utf-8")
    if len(encoded) <= limit:
        return encoded
    marker_bytes = marker.encode("utf-8")
    if len(marker_bytes) >= limit:
        return marker_bytes[:limit]
    prefix = encoded[: limit - len(marker_bytes)]
    prefix = prefix.decode("utf-8", errors="ignore").encode("utf-8")
    return prefix + marker_bytes


def _line_safe(value: object) -> str:
    return str(value).replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n")


def _validated_work_key(work_key: str | None) -> str | None:
    if work_key is None:
        return None
    if (
        not isinstance(work_key, str)
        or work_key in {".", ".."}
        or not _WORK_KEY.fullmatch(work_key)
    ):
        raise ConfigError("Work-Key must be a safe identifier")
    return work_key


def _normalize_paths(
    repo: Path, paths: Iterable[str] | None, case_insensitive: bool
) -> tuple[str, ...] | None:
    if paths is None:
        return None
    if isinstance(paths, (str, bytes)):
        raise ConfigError("context paths must be a collection")
    try:
        normalized = tuple(
            normalize_repo_path(repo, path, case_insensitive) for path in paths
        )
    except (AttributeError, TypeError) as error:
        raise ConfigError("context paths must contain strings") from error
    return normalized


def _matches_paths(record: dict[str, Any], paths: tuple[str, ...] | None) -> bool:
    if paths is None:
        return True
    return any(paths_overlap(requested, scope) for requested in paths for scope in record["scope"])


def _public_status(lines: tuple[str, ...]) -> list[str]:
    return [
        line
        for line in lines
        if not any(path in line.casefold() for path in _FORBIDDEN_STATUS_PATHS)
    ]


def _active_line(record: dict[str, Any]) -> str:
    scope = ", ".join(_line_safe(path) for path in record["scope"])
    summary = _line_safe(record["summary"][:120])
    return (
        f"- {_line_safe(record['workKey'])} | {_line_safe(record['lifecycleState'])} | "
        f"owner: {_line_safe(record['owner'])} | scope: {scope} | {summary}"
    )


def _read_handoff(repo: Path, work_key: str) -> bytes | None:
    path = repo / ".agent-coordination" / "handoffs" / f"{work_key}.md"
    try:
        with path.open("rb") as stream:
            content_bytes = stream.read(_HANDOFF_LIMIT + 1)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ConfigError(f"Unable to read handoff for {work_key}: {error}") from error
    content = content_bytes.decode("utf-8", errors="replace")
    return _bounded_utf8(content, _HANDOFF_LIMIT, _HANDOFF_TRUNCATION)


def build_context(
    repo: Path,
    config: dict[str, Any],
    paths: Iterable[str] | None = None,
    work_key: str | None = None,
) -> bytes:
    root = Path(repo)
    selected_key = _validated_work_key(work_key)
    case_insensitive = _default_case_insensitive()
    selected_paths = _normalize_paths(root, paths, case_insensitive)
    facts = read_git_facts(root)
    records = ActiveIndexStore(root, case_insensitive=case_insensitive).load()[:20]
    records = [record for record in records if _matches_paths(record, selected_paths)]
    if selected_key is not None:
        records = [record for record in records if record["workKey"] == selected_key]

    root_paths = config.get("rootInstructionPaths", [])
    read_always = ["READ ALWAYS", *[f"- {_line_safe(path)}" for path in root_paths]]
    public_status = _public_status(facts.status_lines)
    status = ["GIT STATUS", *([f"- {line}" for line in public_status] or ["- clean"])]
    active = ["ACTIVE WORK", *([_active_line(record) for record in records] or ["- none"])]
    sections = [
        "\n".join(read_always),
        f"HEAD\n{facts.head}",
        "\n".join(status),
        "\n".join(active),
    ]

    if selected_key is not None:
        handoff = _read_handoff(root, selected_key)
        if handoff is not None:
            sections.append(f"HANDOFF {selected_key}\n" + handoff.decode("utf-8"))

    context = "\n\n".join(sections) + "\n"
    budget = config.get("outputBudget", {}).get("contextBytes", 8192)
    if budget != 8192:
        raise ConfigError("outputBudget.contextBytes must be 8192")
    return _bounded_utf8(context, budget, _CONTEXT_TRUNCATION)
