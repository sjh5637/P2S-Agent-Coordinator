from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from conftest import git
from p2s_coord.errors import GitError
from p2s_coord.git_facts import GitFacts, collect_git_facts, read_git_facts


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


def test_git_facts_excludes_private_paths_before_public_status_limit(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(45):
        private = (
            git_repo
            / ".agent-coordination"
            / "runtime"
            / "claims"
            / f"private-{number:02}.json"
        )
        private.parent.mkdir(parents=True, exist_ok=True)
        private.write_text("owner-token", encoding="utf-8")
    for relative in (
        ".agent-coordination/handoffs/WK-private.md",
        ".agent-coordination/archive/WK-old.md",
        "AGENT_WORK_LOG.md",
    ):
        path = git_repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("private", encoding="utf-8")
    (git_repo / "public-visible.txt").write_text("public", encoding="utf-8")
    original_bounded = __import__("p2s_coord.git_facts", fromlist=["run_bounded"]).run_bounded
    calls: list[tuple[str, ...]] = []

    def recording_run(args: list[str], **kwargs: object):
        calls.append(tuple(args))
        return original_bounded(args, **kwargs)

    monkeypatch.setattr("p2s_coord.git_facts.run_bounded", recording_run)
    facts = collect_git_facts(git_repo)

    rendered = "\n".join(facts.status_lines)
    assert "public-visible.txt" in rendered
    assert ".agent-coordination/runtime/" not in rendered
    assert ".agent-coordination/handoffs/" not in rendered
    assert ".agent-coordination/archive/" not in rendered
    assert "AGENT_WORK_LOG.md" not in rendered
    status_args = next(args for args in calls if "status" in args)
    assert status_args[status_args.index("--") + 1 :] == (
        ".",
        ":(top,icase,exclude).agent-coordination/runtime",
        ":(top,icase,exclude).agent-coordination/runtime/**",
        ":(top,icase,exclude).agent-coordination/handoffs",
        ":(top,icase,exclude).agent-coordination/handoffs/**",
        ":(top,icase,exclude).agent-coordination/archive",
        ":(top,icase,exclude).agent-coordination/archive/**",
        ":(top,icase,exclude)AGENT_WORK_LOG.md",
    )


@pytest.mark.parametrize(
    ("private_relative", "tracked"),
    [
        (".agent-coordination/runtime", False),
        (".Agent-Coordination/Runtime", True),
        (".AGENT-COORDINATION/Handoffs", False),
        (".agent-Coordination/HANDOFFS", True),
        (".agent-coordination/archive", False),
        (".Agent-Coordination/Archive", True),
    ],
)
def test_git_facts_excludes_exact_private_root_regular_files(
    git_repo: Path, private_relative: str, tracked: bool
) -> None:
    private = git_repo / private_relative
    private.parent.mkdir(parents=True, exist_ok=True)
    private.write_text("private initial", encoding="utf-8")
    if tracked:
        git(git_repo, "add", "-f", private_relative)
        git(git_repo, "commit", "--quiet", "-m", "add exact private root")
        private.write_text("private modified", encoding="utf-8")
    public_relative = f"{private_relative}-public"
    (git_repo / public_relative).write_text("public", encoding="utf-8")

    status_paths = {line[3:] for line in collect_git_facts(git_repo).status_lines}

    assert private_relative not in status_paths
    assert public_relative in status_paths


@pytest.mark.parametrize(
    "private_relative",
    [
        ".agent-coordination/runtime",
        ".Agent-Coordination/Handoffs",
        ".AGENT-COORDINATION/Archive",
    ],
)
def test_git_facts_excludes_deleted_gitlinks_at_exact_private_roots(
    git_repo: Path, private_relative: str
) -> None:
    head = git(git_repo, "rev-parse", "HEAD")
    git(
        git_repo,
        "update-index",
        "--add",
        "--cacheinfo",
        f"160000,{head},{private_relative}",
    )
    public_relative = ".agent-coordination/runtime-public"
    public = git_repo / public_relative
    public.parent.mkdir(parents=True, exist_ok=True)
    public.write_text("public", encoding="utf-8")

    status_paths = {line[3:] for line in collect_git_facts(git_repo).status_lines}

    assert private_relative not in status_paths
    assert public_relative in status_paths


@pytest.mark.parametrize(
    "private_relative",
    [
        ".Agent-Coordination/Runtime/Claims/private.json",
        ".AGENT-COORDINATION/Handoffs/WK-private.md",
        ".agent-COORDINATION/Archive/WK-old.md",
        "agent_work_log.md",
    ],
)
def test_git_facts_private_exclusions_are_case_insensitive(
    git_repo: Path, private_relative: str
) -> None:
    private = git_repo / private_relative
    private.parent.mkdir(parents=True, exist_ok=True)
    private.write_text("owner-token", encoding="utf-8")
    public_name = "Public odd 눈 file.txt"
    (git_repo / public_name).write_text("public", encoding="utf-8")

    rendered = "\n".join(collect_git_facts(git_repo).status_lines)

    assert private_relative not in rendered
    assert public_name in rendered


def test_git_facts_forces_status_color_off(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(git_repo, "config", "color.status", "always")
    (git_repo / "README.md").write_text("changed\n", encoding="utf-8")
    original_bounded = __import__("p2s_coord.git_facts", fromlist=["run_bounded"]).run_bounded
    calls: list[tuple[str, ...]] = []

    def recording_run(args: list[str], **kwargs: object):
        calls.append(tuple(args))
        return original_bounded(args, **kwargs)

    monkeypatch.setattr("p2s_coord.git_facts.run_bounded", recording_run)
    facts = collect_git_facts(git_repo)

    assert "\x1b" not in "\n".join(facts.status_lines)
    status_args = next(args for args in calls if "status" in args)
    assert ("-c", "color.status=false") in tuple(
        zip(status_args, status_args[1:], strict=False)
    )


def test_git_status_capture_stops_growth_before_full_communicate_allocation(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original_popen = __import__("subprocess").Popen
    spawned: list[object] = []

    class GrowingStream:
        def __init__(self) -> None:
            self.reads = 0
            self.closed = False

        def read(self, size: int = -1) -> bytes:
            assert 0 < size <= 64 * 1024
            self.reads += 1
            return b"?? growing-path\n" if self.reads < 32 else b""

        def close(self) -> None:
            self.closed = True

    class EmptyStream:
        def __init__(self) -> None:
            self.closed = False

        def read(self, size: int = -1) -> bytes:
            return b""

        def close(self) -> None:
            self.closed = True

    class GrowingProcess:
        def __init__(self, args: list[str]) -> None:
            self.args = args
            self.stdout = GrowingStream()
            self.stderr = EmptyStream()
            self.returncode = 0
            spawned.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def communicate(self, *args: object, **kwargs: object) -> tuple[bytes, bytes]:
            return b"?? growing-path\n" * 32, b""

        def poll(self) -> int:
            return self.returncode

        def wait(self, timeout: float | None = None) -> int:
            return self.returncode

        def terminate(self) -> None:
            self.returncode = -1

        def kill(self) -> None:
            self.returncode = -9

    def growing_status(args: list[str], *positional: object, **kwargs: object):
        if "status" in args:
            return GrowingProcess(args)
        return original_popen(args, *positional, **kwargs)

    monkeypatch.setattr("subprocess.Popen", growing_status)
    monkeypatch.setattr("p2s_coord.git_facts._MAX_STATUS_BYTES", 64, raising=False)

    with pytest.raises(GitError, match="output is too large"):
        collect_git_facts(git_repo)
    assert spawned
    process = spawned[0]
    assert process.stdout.closed and process.stderr.closed
