"""Bounded, display-safe facts from a repository's current Git state."""

from dataclasses import dataclass
from pathlib import Path
import subprocess

from .errors import GitError


STATUS_LIMIT = 40


@dataclass(frozen=True)
class GitFacts:
    head: str
    status_lines: tuple[str, ...]


def _git(repo: Path, *args: str) -> str:
    try:
        completed = subprocess.run(
            ["git", "-C", str(repo), "-c", "core.quotepath=false", *args],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="backslashreplace",
        )
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", None)
        detail = detail.strip() if isinstance(detail, str) else str(error)
        raise GitError(f"Unable to read Git facts: {detail}") from error
    return completed.stdout


def read_git_facts(repo: Path) -> GitFacts:
    root = Path(repo)
    head = _git(root, "rev-parse", "HEAD").strip()
    status = _git(root, "status", "--short", "--untracked-files=all")
    return GitFacts(head=head, status_lines=tuple(status.splitlines()[:STATUS_LIMIT]))
