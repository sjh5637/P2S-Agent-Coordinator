import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import pytest

from conftest import git
from p2s_coord.errors import ConfigError, ConflictError, GitError
from p2s_coord.handoff_service import create_handoff
from p2s_coord.snapshots import capture_snapshot


def report(**updates: object) -> dict[str, object]:
    value: dict[str, object] = {
        "lifecycleState": "handoff-pending",
        "summary": "Implemented itemized evidence handoff.",
        "items": [
            {
                "id": "ITEM-1",
                "summary": "Capture public changes",
                "required": True,
                "verification": "unverified",
            }
        ],
        "tests": [{"command": "pytest tests/test_handoff.py", "exitCode": 0}],
        "risks": ["No known remaining risk"],
        "documentImpact": ["No documentation change"],
        "memoryCandidate": False,
        "memoryReasons": ["Implementation detail only"],
        "verificationProfile": "targeted-change",
    }
    value.update(updates)
    return value


def write_report(repo: Path, value: object | None = None) -> Path:
    path = repo / "report.json"
    path.write_text(json.dumps(report() if value is None else value), encoding="utf-8")
    return path


def metadata(path: Path) -> dict[str, object]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    front_matter, body = text[4:].split("\n---\n", 1)
    data = json.loads(front_matter)
    assert body == f"# Handoff {data['workKey']}\n\nImplemented itemized evidence handoff.\n"
    return data


def test_snapshot_captures_head_hashes_and_xy_classifications(git_repo: Path) -> None:
    library = git_repo / "lib"
    library.mkdir()
    tracked = library / "a.txt"
    tracked.write_text("base\n", encoding="utf-8")
    git(git_repo, "add", "lib/a.txt")
    git(git_repo, "commit", "--quiet", "-m", "add library")
    tracked.write_text("staged\n", encoding="utf-8")
    git(git_repo, "add", "lib/a.txt")
    tracked.write_text("worktree\n", encoding="utf-8")
    untracked = git_repo / "odd 눈 file.txt"
    untracked.write_bytes(b"new\x00bytes")

    snapshot = capture_snapshot(git_repo)

    assert snapshot["head"] == git(git_repo, "rev-parse", "HEAD")
    assert list(snapshot["files"]) == sorted(snapshot["files"])
    assert snapshot["files"]["lib/a.txt"] == {
        "classification": "MM",
        "sha256": hashlib.sha256(tracked.read_bytes()).hexdigest(),
    }
    assert snapshot["files"]["odd 눈 file.txt"] == {
        "classification": "??",
        "sha256": hashlib.sha256(b"new\x00bytes").hexdigest(),
    }


def test_snapshot_includes_both_rename_endpoints_and_deleted_missing(git_repo: Path) -> None:
    (git_repo / "old name.txt").write_text("rename me", encoding="utf-8")
    (git_repo / "deleted.txt").write_text("delete me", encoding="utf-8")
    git(git_repo, "add", "old name.txt", "deleted.txt")
    git(git_repo, "commit", "--quiet", "-m", "tracked files")
    git(git_repo, "mv", "old name.txt", "new name.txt")
    (git_repo / "deleted.txt").unlink()

    files = capture_snapshot(git_repo)["files"]

    assert files["old name.txt"] == {"classification": "R ", "sha256": "missing"}
    assert files["new name.txt"]["classification"] == "R "
    assert files["deleted.txt"] == {"classification": " D", "sha256": "missing"}


def test_snapshot_preserves_odd_names_and_excludes_private_paths_at_git_call(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    public_names = ["unicode-눈.txt", "space name.txt"]
    if os.name != "nt":
        public_names += ["tab\tname.txt", "line\nname.txt"]
    for name in public_names:
        (git_repo / name).write_text(name, encoding="utf-8")
    for relative in (
        ".Agent-Coordination/Runtime/private.json",
        ".AGENT-COORDINATION/Handoffs/WK.md",
        ".agent-COORDINATION/Archive/old.md",
        "agent_work_log.md",
    ):
        path = git_repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("PRIVATE", encoding="utf-8")
    original_run = __import__("subprocess").run
    calls: list[tuple[str, ...]] = []

    def recording_run(args: list[str], **kwargs: object):
        calls.append(tuple(args))
        return original_run(args, **kwargs)

    monkeypatch.setattr("p2s_coord.snapshots.subprocess.run", recording_run)
    files = capture_snapshot(git_repo)["files"]

    assert set(files) == set(public_names)
    status_args = next(args for args in calls if "status" in args)
    assert "--porcelain=v1" in status_args and "-z" in status_args
    assert "-c" in status_args and "core.quotepath=false" in status_args
    assert ":(top,icase,exclude)AGENT_WORK_LOG.md" in status_args


def test_snapshot_does_not_hash_external_symlink_target(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    external = tmp_path_factory.mktemp("external") / "secret.txt"
    external.write_text("DO-NOT-DISCLOSE", encoding="utf-8")
    link = git_repo / "linked-secret"
    try:
        link.symlink_to(external)
    except OSError:
        pytest.skip("symlinks unavailable")

    entry = capture_snapshot(git_repo)["files"]["linked-secret"]

    assert entry == {"classification": "??", "sha256": "missing"}
    assert hashlib.sha256(b"DO-NOT-DISCLOSE").hexdigest() not in str(entry)


def test_snapshot_wraps_git_and_repo_errors(tmp_path: Path) -> None:
    with pytest.raises(GitError):
        capture_snapshot(tmp_path)


def test_handoff_writes_sorted_metadata_and_summary_only(git_repo: Path) -> None:
    source = git_repo / "lib" / "a.txt"
    source.parent.mkdir()
    source.write_text("SECRET-SOURCE-BODY", encoding="utf-8")
    claim = {
        "workKey": "WK-8",
        "paths": ["lib/a.txt"],
        "baseHead": git(git_repo, "rev-parse", "HEAD"),
        "ownerToken": "NEVER-SERIALIZE",
        "owner": "agent",
    }

    path = create_handoff(git_repo, "WK-8", write_report(git_repo), claim)
    data = metadata(path)

    assert path == git_repo / ".agent-coordination" / "handoffs" / "WK-8.md"
    assert data["schemaVersion"] == 1
    assert data["workKey"] == "WK-8"
    assert data["lifecycle"] == "handoff-pending"
    assert data["verificationResult"] == "unverified"
    assert data["claimScope"] == ["lib/a.txt"]
    assert data["baseHead"] == claim["baseHead"]
    assert data["handoffHead"] == data["snapshot"]["head"]
    assert data["items"][0]["id"] == "ITEM-1"
    datetime.fromisoformat(str(data["recordedAt"]).replace("Z", "+00:00"))
    text = path.read_text(encoding="utf-8")
    assert "NEVER-SERIALIZE" not in text
    assert "SECRET-SOURCE-BODY" not in text
    assert "diff --git" not in text
    front = text[4:].split("\n---\n", 1)[0]
    assert front == json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


@pytest.mark.parametrize(
    "change,match",
    [
        ({"lifecycleState": "active"}, "lifecycleState"),
        ({"items": []}, "items"),
        ({"items": [{"id": "A", "summary": "a", "required": True, "verification": "unverified"}, {"id": "A", "summary": "b", "required": False, "verification": "complete"}]}, "duplicate"),
        ({"memoryCandidate": 1}, "memoryCandidate"),
        ({"tests": "pytest"}, "tests"),
        ({"verificationProfile": ""}, "verificationProfile"),
        ({"items": [{"id": "A", "summary": "a", "required": True, "verification": []}]}, "verification"),
        ({"ownerToken": "secret"}, "unexpected"),
    ],
)
def test_handoff_rejects_invalid_report_schema(
    git_repo: Path, change: dict[str, object], match: str
) -> None:
    with pytest.raises(ConfigError, match=match):
        create_handoff(git_repo, "WK-8", write_report(git_repo, report(**change)))


def test_handoff_rejects_malformed_report_and_unsafe_inputs(git_repo: Path) -> None:
    with pytest.raises(ConfigError, match="Work-Key"):
        create_handoff(git_repo, None, write_report(git_repo))  # type: ignore[arg-type]
    with pytest.raises(ConfigError, match="report path"):
        create_handoff(git_repo, "WK-8", None)  # type: ignore[arg-type]
    malformed = git_repo / "bad.json"
    malformed.write_bytes(b"\xff")
    with pytest.raises(ConfigError, match="report"):
        create_handoff(git_repo, "WK-8", malformed)
    malformed.write_text("{", encoding="utf-8")
    with pytest.raises(ConfigError, match="report"):
        create_handoff(git_repo, "WK-8", malformed)
    for work_key in ("../escape", "a/b", "a\\b", ".", "", "key with space", "nul\x00key"):
        with pytest.raises(ConfigError, match="Work-Key"):
            create_handoff(git_repo, work_key, write_report(git_repo))
    with pytest.raises(ConfigError, match="claim"):
        create_handoff(
            git_repo,
            "WK-8",
            write_report(git_repo),
            {"workKey": "WK-other", "paths": ["../escape"], "ownerToken": "x"},
        )
    with pytest.raises(ConfigError, match="claim"):
        create_handoff(
            git_repo,
            "WK-8",
            write_report(git_repo),
            {"workKey": "WK-8", "paths": ["nul\x00path"]},
        )


def test_handoff_rejects_symlink_report(git_repo: Path) -> None:
    real = write_report(git_repo)
    link = git_repo / "linked-report.json"
    try:
        link.symlink_to(real)
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(ConfigError, match="report"):
        create_handoff(git_repo, "WK-8", link)


@pytest.mark.parametrize(
    "claim_path",
    [
        ".",
        ".agent-coordination",
        ".agent-coordination/runtime",
        ".agent-coordination/handoffs",
        ".agent-coordination/archive",
        ".agent-coordination/runtime/claims/private.json",
        r".AGENT-Coordination\Runtime",
        r".Agent-Coordination\Handoffs\WK.md",
    ],
)
def test_handoff_rejects_claim_scopes_that_encompass_private_roots(
    git_repo: Path, claim_path: str
) -> None:
    with pytest.raises(ConfigError, match="claim paths must be public"):
        create_handoff(
            git_repo,
            "WK-8",
            write_report(git_repo),
            {"workKey": "WK-8", "paths": [claim_path]},
        )


@pytest.mark.parametrize(
    "claim_path",
    [
        ".agent-coordination/runtime-public",
        ".agent-coordination/handoffs-notes",
        ".agent-coordination-archive",
        "docs/.agent-coordination/runtime",
        "AGENT_WORK_LOG.md.backup",
    ],
)
def test_handoff_allows_precisely_similar_public_claim_scopes(
    git_repo: Path, claim_path: str
) -> None:
    target = create_handoff(
        git_repo,
        "WK-8",
        write_report(git_repo),
        {"workKey": "WK-8", "paths": [claim_path]},
    )
    assert metadata(target)["claimScope"]


def test_handoff_rejects_report_through_linked_parent(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    external = tmp_path_factory.mktemp("external-report")
    (external / "report.json").write_text(json.dumps(report()), encoding="utf-8")
    linked_parent = git_repo / "linked-parent"
    try:
        linked_parent.symlink_to(external, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks unavailable")
    with pytest.raises(ConfigError, match="report"):
        create_handoff(git_repo, "WK-8", linked_parent / "report.json")


def test_handoff_rejects_linked_private_lock_directory(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    coordination = git_repo / ".agent-coordination"
    coordination.mkdir()
    external = tmp_path_factory.mktemp("external-runtime")
    runtime = coordination / "runtime"
    try:
        runtime.symlink_to(external, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks unavailable")
    with pytest.raises(ConfigError, match="unsafe handoff"):
        create_handoff(git_repo, "WK-8", write_report(git_repo))
    assert not list(external.rglob("*"))


def test_handoff_atomic_failure_leaves_prior_intact(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = create_handoff(git_repo, "WK-8", write_report(git_repo))
    prior = target.read_bytes()

    def fail_replace(path: Path, text: str) -> None:
        raise OSError("replace failed")

    monkeypatch.setattr("p2s_coord.handoff_service.atomic_write_text", fail_replace)
    with pytest.raises(ConfigError, match="write handoff"):
        create_handoff(git_repo, "WK-8", write_report(git_repo))
    assert target.read_bytes() == prior


def test_concurrent_same_key_creation_never_corrupts_handoff(git_repo: Path) -> None:
    report_path = write_report(git_repo)

    def create() -> str:
        try:
            return str(create_handoff(git_repo, "WK-8", report_path))
        except ConflictError:
            return "busy"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: create(), range(2)))

    assert any(result.endswith("WK-8.md") for result in results)
    data = metadata(git_repo / ".agent-coordination" / "handoffs" / "WK-8.md")
    assert data["workKey"] == "WK-8"
