"""Content-free evidence snapshots of the public Git working state."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath
import stat
import subprocess
from typing import Any

from .errors import ConfigError, GitError


_PUBLIC_PATHS = (
    ".",
    ":(top,icase,exclude).agent-coordination/runtime/**",
    ":(top,icase,exclude).agent-coordination/handoffs/**",
    ":(top,icase,exclude).agent-coordination/archive/**",
    ":(top,icase,exclude)AGENT_WORK_LOG.md",
)
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def _git(repo: Path, *args: str) -> bytes:
    try:
        completed = subprocess.run(
            [
                "git",
                "-C",
                str(repo),
                "-c",
                "core.quotepath=false",
                "-c",
                "color.status=false",
                *args,
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", b"")
        if isinstance(detail, bytes):
            detail = detail.decode("utf-8", errors="replace").strip()
        raise GitError(f"Unable to capture Git snapshot: {detail or error}") from error
    return completed.stdout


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
    fields = data.split(b"\0")
    if fields and fields[-1] == b"":
        fields.pop()
    result: dict[str, str] = {}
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
        result[destination] = classification
        index += 1
        if any(code in classification for code in "RC"):
            if index >= len(fields):
                raise GitError("Unable to capture Git snapshot: incomplete rename entry")
            source = _normalized_status_path(fields[index])
            result[source] = classification
            index += 1
    return result


def _is_reparse(path_stat: os.stat_result) -> bool:
    return bool(getattr(path_stat, "st_file_attributes", 0) & _REPARSE_POINT)


def _file_hash(root: Path, relative: str) -> str:
    candidate = root.joinpath(*PurePosixPath(relative).parts)
    try:
        path_stat = candidate.lstat()
        if (
            not stat.S_ISREG(path_stat.st_mode)
            or stat.S_ISLNK(path_stat.st_mode)
            or _is_reparse(path_stat)
        ):
            return "missing"
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root)
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(candidate, flags)
        try:
            opened_stat = os.fstat(descriptor)
            if not stat.S_ISREG(opened_stat.st_mode) or _is_reparse(opened_stat):
                return "missing"
            digest = hashlib.sha256()
            with os.fdopen(descriptor, "rb", closefd=False) as source:
                while chunk := source.read(1024 * 1024):
                    digest.update(chunk)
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
