"""Content-free evidence snapshots of the public Git working state."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath
import stat
import subprocess
from typing import Any

from .bounded_subprocess import OutputTooLarge, run_bounded
from .errors import ConfigError, GitError


_PUBLIC_PATHS = (
    ".",
    ":(top,icase,exclude).agent-coordination/runtime",
    ":(top,icase,exclude).agent-coordination/runtime/**",
    ":(top,icase,exclude).agent-coordination/handoffs",
    ":(top,icase,exclude).agent-coordination/handoffs/**",
    ":(top,icase,exclude).agent-coordination/archive",
    ":(top,icase,exclude).agent-coordination/archive/**",
    ":(top,icase,exclude).agent-coordination/ledger.md",
    ":(top,icase,exclude)AGENT_WORK_LOG.md",
)
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_MAX_SNAPSHOT_FILES = 4096
_MAX_STATUS_BYTES = _MAX_SNAPSHOT_FILES * (16 * 1024 + 16)


def _git(repo: Path, *args: str, max_output: int | None = None) -> bytes:
    try:
        command = [
                "git",
                "--no-optional-locks",
                "-C",
                str(repo),
                "-c",
                "core.quotepath=false",
                "-c",
                "color.status=false",
                *args,
            ]
        if max_output is not None:
            return run_bounded(command, stdout_limit=max_output).stdout
        completed = subprocess.run(
            command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        return completed.stdout
    except OutputTooLarge as error:
        raise ConfigError("snapshot Git status output is too large") from error
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", b"")
        if isinstance(detail, bytes):
            detail = detail.decode("utf-8", errors="replace").strip()
        raise GitError(f"Unable to capture Git snapshot: {detail or error}") from error


def _repository_root(repo: Path) -> Path:
    try:
        root = Path(repo).resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise GitError("Unable to capture Git snapshot: repository is unavailable") from error
    top = _git(root, "rev-parse", "--show-toplevel").decode(
        "utf-8", errors="surrogateescape"
    ).strip()
    try:
        resolved_top = Path(top).resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise GitError("Unable to capture Git snapshot: invalid repository root") from error
    if resolved_top != root:
        raise ConfigError("snapshot repository must be the Git worktree root")
    return root


def _normalized_status_path(raw: bytes) -> str:
    value = raw.decode("utf-8", errors="surrogateescape")
    path = PurePosixPath(value)
    if not value or path.is_absolute() or ".." in path.parts or "\x00" in value:
        raise GitError("Unable to capture Git snapshot: unsafe status path")
    normalized = path.as_posix()
    if normalized in {".", ""}:
        raise GitError("Unable to capture Git snapshot: unsafe status path")
    return normalized


def _parse_status(data: bytes) -> dict[str, str]:
    field_count = data.count(b"\0")
    if data and not data.endswith(b"\0"):
        field_count += 1
    if field_count > _MAX_SNAPSHOT_FILES:
        raise ConfigError("snapshot has too many changed paths")
    fields = data.split(b"\0")
    if fields and fields[-1] == b"":
        fields.pop()
    result: dict[str, str] = {}

    def add(path: str, classification: str) -> None:
        if path not in result and len(result) >= _MAX_SNAPSHOT_FILES:
            raise ConfigError("snapshot has too many changed paths")
        result[path] = classification

    index = 0
    while index < len(fields):
        entry = fields[index]
        if len(entry) < 4 or entry[2:3] != b" ":
            raise GitError("Unable to capture Git snapshot: malformed porcelain output")
        try:
            classification = entry[:2].decode("ascii")
        except UnicodeDecodeError as error:
            raise GitError(
                "Unable to capture Git snapshot: malformed porcelain status"
            ) from error
        destination = _normalized_status_path(entry[3:])
        add(destination, classification)
        index += 1
        if any(code in classification for code in "RC"):
            if index >= len(fields):
                raise GitError("Unable to capture Git snapshot: incomplete rename entry")
            source = _normalized_status_path(fields[index])
            add(source, classification)
            index += 1
    return result


def _is_reparse(path_stat: os.stat_result) -> bool:
    return bool(getattr(path_stat, "st_file_attributes", 0) & _REPARSE_POINT)


def _identity(path_stat: os.stat_result) -> tuple[int, int, int] | None:
    device = getattr(path_stat, "st_dev", None)
    inode = getattr(path_stat, "st_ino", None)
    if not isinstance(device, int) or not isinstance(inode, int) or inode == 0:
        return None
    return device, inode, stat.S_IFMT(path_stat.st_mode)


def _file_signature(path_stat: os.stat_result) -> tuple[int, ...] | None:
    identity = _identity(path_stat)
    if identity is None:
        return None
    return (
        *identity,
        path_stat.st_size,
        path_stat.st_mtime_ns,
    )


def _path_binding(
    root: Path, relative: str
) -> tuple[tuple[tuple[int, int, int], ...], tuple[int, ...]] | None:
    parts = PurePosixPath(relative).parts
    cursor = root
    parents: list[tuple[int, int, int]] = []
    try:
        for part in (None, *parts[:-1]):
            if part is not None:
                cursor /= part
            component_stat = cursor.lstat()
            identity = _identity(component_stat)
            if (
                identity is None
                or not stat.S_ISDIR(component_stat.st_mode)
                or stat.S_ISLNK(component_stat.st_mode)
                or _is_reparse(component_stat)
            ):
                return None
            parents.append(identity)
        file_stat = (cursor / parts[-1]).lstat()
        signature = _file_signature(file_stat)
        if (
            signature is None
            or not stat.S_ISREG(file_stat.st_mode)
            or stat.S_ISLNK(file_stat.st_mode)
            or _is_reparse(file_stat)
        ):
            return None
        return tuple(parents), signature
    except (FileNotFoundError, PermissionError, OSError, RuntimeError, ValueError):
        return None


def _file_hash(root: Path, relative: str) -> str:
    candidate = root.joinpath(*PurePosixPath(relative).parts)
    before = _path_binding(root, relative)
    if before is None:
        return "missing"
    try:
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(candidate, flags)
        try:
            opened_stat = os.fstat(descriptor)
            opened_signature = _file_signature(opened_stat)
            after_open = _path_binding(root, relative)
            if (
                after_open is None
                or after_open != before
                or opened_signature != after_open[1]
                or not stat.S_ISREG(opened_stat.st_mode)
                or _is_reparse(opened_stat)
            ):
                return "missing"
            digest = hashlib.sha256()
            with os.fdopen(descriptor, "rb", closefd=False) as source:
                while chunk := source.read(1024 * 1024):
                    digest.update(chunk)
            after_read = _path_binding(root, relative)
            final_signature = _file_signature(os.fstat(descriptor))
            if (
                after_read != after_open
                or final_signature != opened_signature
                or final_signature != after_open[1]
            ):
                return "missing"
            return digest.hexdigest()
        finally:
            os.close(descriptor)
    except (FileNotFoundError, PermissionError, OSError, RuntimeError, ValueError):
        return "missing"


def capture_snapshot(repo: Path) -> dict[str, Any]:
    """Capture exact HEAD and deterministic hashes for public changed paths."""
    root = _repository_root(Path(repo))
    head = _git(root, "rev-parse", "HEAD").decode("ascii", errors="strict").strip()
    if not head:
        raise GitError("Unable to capture Git snapshot: empty HEAD")
    status = _git(
        root,
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
        "--",
        *_PUBLIC_PATHS,
        max_output=_MAX_STATUS_BYTES,
    )
    classifications = _parse_status(status)
    files = {
        path: {
            "classification": classifications[path],
            "sha256": _file_hash(root, path),
        }
        for path in sorted(classifications)
    }
    return {"head": head, "files": files}
