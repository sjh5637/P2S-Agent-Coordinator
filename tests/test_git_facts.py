from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from conftest import git
from p2s_coord.errors import GitError
from p2s_coord.git_facts import GitFacts, read_git_facts


def test_git_facts_reports_exact_head_and_is_frozen(git_repo: Path) -> None:
    facts = read_git_facts(git_repo)
    assert facts.head == git(git_repo, "rev-parse", "HEAD")
    assert facts.status_lines == ()
    with pytest.raises(FrozenInstanceError):
        facts.head = "changed"  # type: ignore[misc]


def test_git_facts_reports_bounded_dirty_status_with_safely_escaped_names(git_repo: Path) -> None:
    (git_repo / "README.md").write_text("changed\n", encoding="utf-8")
    odd_name = "odd 눈.txt"
    (git_repo / odd_name).write_text("new\n", encoding="utf-8")
    for number in range(45):
        (git_repo / f"untracked-{number:02}.txt").write_text("x", encoding="utf-8")

    facts = read_git_facts(git_repo)
    assert isinstance(facts, GitFacts)
    assert len(facts.status_lines) == 40
    rendered = "\n".join(facts.status_lines)
    assert "README.md" in rendered
    assert "눈" in rendered
    assert odd_name in rendered
    assert all("\n" not in line and "\r" not in line for line in facts.status_lines)


def test_git_facts_wraps_non_repository_failure(tmp_path: Path) -> None:
    with pytest.raises(GitError, match="Unable to read Git facts"):
        read_git_facts(tmp_path)
