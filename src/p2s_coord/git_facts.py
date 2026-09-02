"""Bounded, display-safe facts from a repository's current Git state."""

from dataclasses import dataclass
from pathlib import Path
import subprocess

from .bounded_subprocess import OutputTooLarge, run_bounded
from .errors import GitError


STATUS_LIMIT = 40
_MAX_STATUS_BYTES = 4096 * (16 * 1024 + 16)
_PUBLIC_STATUS_PATHS = (
    ".",
    ":(top,icase,exclude).agent-coordination/runtime",
    ":(top,icase,exclude).agent-coordination/runtime/**",
    ":(top,icase,exclude).agent-coordination/handoffs",
    ":(top,icase,exclude).agent-coordination/handoffs/**",
    ":(top,icase,exclude).agent-coordination/archive",
    ":(top,icase,exclude).agent-coordination/archive/**",
    ":(top,icase,exclude)AGENT_WORK_LOG.md",
)


@dataclass(frozen=True)
class GitFacts:
    head: str
    status_lines: tuple[str, ...]


def _git(repo: Path, *args: str, max_output: int | None = None) -> str:
    try:
        command = [
                "git",
                "-C",
                str(repo),
                "-c",
                "core.quotepath=false",
                "-c",
                "color.status=false",
                *args,
            ]
        if max_output is None:
            completed = subprocess.run(
                command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="backslashreplace",
            )
            return completed.stdout
        bounded = run_bounded(command, stdout_limit=max_output)
        return bounded.stdout.decode("utf-8", errors="backslashreplace")
    except OutputTooLarge as error:
        raise GitError("Unable to read Git facts: output is too large") from error
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", None)
        detail = detail.strip() if isinstance(detail, str) else str(error)
        raise GitError(f"Unable to read Git facts: {detail}") from error


def collect_git_facts(repo: Path) -> GitFacts:
    root = Path(repo)
    head = _git(root, "rev-parse", "HEAD").strip()
    status = _git(
        root,
        "status",
        "--short",
        "--untracked-files=all",
        "--",
        *_PUBLIC_STATUS_PATHS,
        max_output=_MAX_STATUS_BYTES,
    )
    return GitFacts(head=head, status_lines=tuple(status.splitlines()[:STATUS_LIMIT]))


read_git_facts = collect_git_facts
