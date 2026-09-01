"""Build bounded public coordination context without scanning private history."""

import hashlib
import os
from pathlib import Path
import re
import stat
from typing import Any, Iterable

from .errors import ConfigError
from .git_facts import collect_git_facts
from .paths import normalize_repo_path, paths_overlap
from .state_store import ActiveIndexStore


_WORK_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
_HANDOFF_TRUNCATION = "\n...[HANDOFF TRUNCATED]\n"
_HANDOFF_LIMIT = 2048
_TRUNCATION_LINE = "...[TRUNCATED]"
_STATUS_ITEM_BYTES = 256
_ACTIVE_WORK_KEY_BYTES = 128
_ACTIVE_OWNER_BYTES = 32
_ACTIVE_SCOPE_BYTES = 64
_ACTIVE_SUMMARY_BYTES = 64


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


def _render_sections(sections: list[str]) -> bytes:
    return ("\n\n".join(sections) + "\n").encode("utf-8")


def _fits_budget(sections: list[str], budget: int) -> bool:
    return len(_render_sections(sections)) <= budget


def _compose_context(
    root_paths: list[object],
    mandatory_sections: list[str],
    handoff_section: str | None,
    handoff_key: str | None,
    budget: int,
) -> bytes:
    read_lines = ["READ ALWAYS"]
    base_sections = ["\n".join(read_lines), *mandatory_sections]
    if not _fits_budget(base_sections, budget):
        raise ConfigError("mandatory context exceeds 8192-byte budget")

    handoff_marker = (
        f"HANDOFF {handoff_key}\n{_TRUNCATION_LINE}"
        if handoff_section is not None
        else None
    )
    root_lines = [f"- {_line_safe(path)}" for path in root_paths]
    omitted_roots = False
    for index, line in enumerate(root_lines):
        candidate_lines = [*read_lines, line]
        reserved_lines = (
            [*candidate_lines, _TRUNCATION_LINE]
            if index < len(root_lines) - 1
            else candidate_lines
        )
        candidate_sections = ["\n".join(reserved_lines), *mandatory_sections]
        if handoff_marker is not None:
            candidate_sections.append(handoff_marker)
        if not _fits_budget(candidate_sections, budget):
            omitted_roots = True
            break
        read_lines = candidate_lines

    if omitted_roots:
        marked_sections = [
            "\n".join([*read_lines, _TRUNCATION_LINE]),
            *mandatory_sections,
        ]
        if handoff_marker is not None:
            marked_sections.append(handoff_marker)
        if not _fits_budget(marked_sections, budget):
            raise ConfigError("mandatory context leaves no truncation marker budget")
        read_lines.append(_TRUNCATION_LINE)
    sections = ["\n".join(read_lines), *mandatory_sections]
    if handoff_section is not None:
        if _fits_budget([*sections, handoff_section], budget):
            sections.append(handoff_section)
        elif handoff_marker is not None and _fits_budget(
            [*sections, handoff_marker], budget
        ):
            sections.append(handoff_marker)
        else:
            raise ConfigError("mandatory context leaves no handoff marker budget")
    return _render_sections(sections)


def _line_safe(value: object) -> str:
    return str(value).replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n")


def _bounded_text(text: str, limit: int, marker: str = _TRUNCATION_LINE) -> str:
    return _bounded_utf8(text, limit, marker).decode("utf-8")


def _display_work_key(value: object) -> str:
    work_key = _line_safe(value)
    encoded = work_key.encode("utf-8")
    if len(encoded) <= _ACTIVE_WORK_KEY_BYTES:
        return work_key
    fingerprint = hashlib.sha256(encoded).hexdigest()[:12]
    return _bounded_text(
        work_key,
        _ACTIVE_WORK_KEY_BYTES,
        f"...[TRUNCATED:{fingerprint}]",
    )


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


def _active_line(record: dict[str, Any], *, compact: bool = False) -> str:
    scope = ", ".join(_line_safe(path) for path in record["scope"])
    summary = _line_safe(record["summary"][:120])
    if compact:
        return (
            f"- {_display_work_key(record['workKey'])}|"
            f"{_line_safe(record['lifecycleState'])}|"
            f"{_bounded_text(_line_safe(record['owner']), _ACTIVE_OWNER_BYTES)}|"
            f"{_bounded_text(scope, _ACTIVE_SCOPE_BYTES)}|"
            f"{_bounded_text(summary, _ACTIVE_SUMMARY_BYTES)}"
        )
    return (
        f"- {_line_safe(record['workKey'])} | {_line_safe(record['lifecycleState'])} | "
        f"owner: {_line_safe(record['owner'])} | scope: {scope} | {summary}"
    )


def _status_sections(
    head: str,
    active: list[str],
    status_lines: tuple[str, ...],
    budget: int,
    reserved_sections: list[str],
) -> list[str]:
    rendered = [
        _bounded_text(f"- {line}", _STATUS_ITEM_BYTES) for line in status_lines
    ]
    if not rendered:
        return ["GIT STATUS", "- clean"]

    fixed = ["READ ALWAYS", f"HEAD\n{head}", "\n".join(active)]

    def fits(lines: list[str]) -> bool:
        sections = [fixed[0], fixed[1], "\n".join(["GIT STATUS", *lines]), fixed[2]]
        sections.extend(reserved_sections)
        return _fits_budget(sections, budget)

    if fits(rendered):
        return ["GIT STATUS", *rendered]
    for shown_count in range(len(rendered) - 1, -1, -1):
        marker = f"...[{len(rendered) - shown_count} GIT STATUS ITEMS OMITTED]"
        candidate = [*rendered[:shown_count], marker]
        if fits(candidate):
            return ["GIT STATUS", *candidate]
    raise ConfigError("mandatory context exceeds 8192-byte budget")


def _is_link_or_reparse(file_stat: os.stat_result) -> bool:
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    attributes = getattr(file_stat, "st_file_attributes", 0)
    return stat.S_ISLNK(file_stat.st_mode) or bool(attributes & reparse_flag)


def _handoff_components(
    repo: Path, work_key: str
) -> tuple[Path, Path, os.stat_result] | None:
    try:
        canonical_repo = repo.resolve(strict=True)
    except OSError as error:
        raise ConfigError(f"Unable to resolve repository: {error}") from error
    coordination = canonical_repo / ".agent-coordination"
    handoffs = coordination / "handoffs"
    path = handoffs / f"{work_key}.md"
    components = (coordination, handoffs, path)
    try:
        component_stats = tuple(component.lstat() for component in components)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ConfigError(f"Unable to inspect handoff for {work_key}: {error}") from error
    if any(_is_link_or_reparse(item) for item in component_stats):
        raise ConfigError(f"unsafe handoff path for {work_key}")
    try:
        canonical_handoffs = handoffs.resolve(strict=True)
        canonical_path = path.resolve(strict=True)
        canonical_handoffs.relative_to(canonical_repo)
        canonical_path.relative_to(canonical_handoffs)
    except (OSError, ValueError) as error:
        raise ConfigError(f"unsafe handoff path for {work_key}") from error
    if canonical_path.parent != canonical_handoffs:
        raise ConfigError(f"unsafe handoff path for {work_key}")
    return handoffs, path, component_stats[-1]


def _read_handoff(repo: Path, work_key: str) -> bytes | None:
    inspected = _handoff_components(repo, work_key)
    if inspected is None:
        return None
    handoffs, path, expected_path_stat = inspected
    try:
        expected_parent_stat = handoffs.lstat()
        with path.open("rb") as stream:
            opened_stat = os.fstat(stream.fileno())
            current_parent_stat = handoffs.lstat()
            current_path_stat = path.lstat()
            expected_identity = (expected_path_stat.st_dev, expected_path_stat.st_ino)
            if (
                _is_link_or_reparse(current_parent_stat)
                or _is_link_or_reparse(current_path_stat)
                or (expected_parent_stat.st_dev, expected_parent_stat.st_ino)
                != (current_parent_stat.st_dev, current_parent_stat.st_ino)
                or expected_identity
                != (current_path_stat.st_dev, current_path_stat.st_ino)
                or expected_identity != (opened_stat.st_dev, opened_stat.st_ino)
            ):
                raise ConfigError(f"unsafe handoff path for {work_key}")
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
    facts = collect_git_facts(root)
    records = ActiveIndexStore(root, case_insensitive=case_insensitive).load()[:20]
    records = [record for record in records if _matches_paths(record, selected_paths)]
    if selected_key is not None:
        records = [record for record in records if record["workKey"] == selected_key]

    root_paths = config.get("rootInstructionPaths", [])
    budget = config.get("outputBudget", {}).get("contextBytes", 8192)
    if budget != 8192:
        raise ConfigError("outputBudget.contextBytes must be 8192")
    active = ["ACTIVE WORK", *([_active_line(record) for record in records] or ["- none"])]
    handoff_section = None
    handoff_marker = None
    if selected_key is not None:
        handoff = _read_handoff(root, selected_key)
        if handoff is not None:
            handoff_section = f"HANDOFF {selected_key}\n" + handoff.decode("utf-8")
            handoff_marker = f"HANDOFF {selected_key}\n{_TRUNCATION_LINE}"

    reserved_sections = []
    if root_paths:
        reserved_sections.append(_TRUNCATION_LINE)
    if handoff_marker is not None:
        reserved_sections.append(handoff_marker)

    minimum_status = (
        f"...[{len(facts.status_lines)} GIT STATUS ITEMS OMITTED]"
        if facts.status_lines
        else "- clean"
    )
    minimum_sections = [
        "READ ALWAYS",
        f"HEAD\n{facts.head}",
        f"GIT STATUS\n{minimum_status}",
        "\n".join(active),
    ]
    minimum_sections.extend(reserved_sections)
    if not _fits_budget(minimum_sections, budget) and records:
        active = ["ACTIVE WORK", *[_active_line(record, compact=True) for record in records]]

    status = _status_sections(
        facts.head,
        active,
        facts.status_lines,
        budget,
        reserved_sections,
    )
    mandatory_sections = [
        f"HEAD\n{facts.head}",
        "\n".join(status),
        "\n".join(active),
    ]

    return _compose_context(
        root_paths,
        mandatory_sections,
        handoff_section,
        selected_key,
        budget,
    )
