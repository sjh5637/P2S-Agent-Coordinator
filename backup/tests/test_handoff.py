import hashlib
import json
import os
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import pytest

from conftest import git
import p2s_coord.snapshots as snapshots
import p2s_coord.handoff_service as handoff_module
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
    original_bounded = snapshots.run_bounded
    calls: list[tuple[str, ...]] = []

    def recording_run(args: list[str], **kwargs: object):
        calls.append(tuple(args))
        return original_bounded(args, **kwargs)

    monkeypatch.setattr(snapshots, "run_bounded", recording_run)
    files = capture_snapshot(git_repo)["files"]

    assert set(files) == set(public_names)
    status_args = next(args for args in calls if "status" in args)
    assert "--porcelain=v1" in status_args and "-z" in status_args
    assert "-c" in status_args and "core.quotepath=false" in status_args
    assert ":(top,icase,exclude)AGENT_WORK_LOG.md" in status_args
    assert {
        ":(top,icase,exclude).agent-coordination/runtime",
        ":(top,icase,exclude).agent-coordination/handoffs",
        ":(top,icase,exclude).agent-coordination/archive",
    }.issubset(status_args)


@pytest.mark.parametrize(
    "private_relative",
    [
        ".agent-coordination/runtime",
        ".Agent-Coordination/Handoffs",
        ".AGENT-COORDINATION/Archive",
    ],
)
def test_snapshot_excludes_exact_private_root_regular_files_before_collection(
    git_repo: Path, private_relative: str
) -> None:
    private = git_repo / private_relative
    private.parent.mkdir(parents=True, exist_ok=True)
    private.write_text("tracked private", encoding="utf-8")
    git(git_repo, "add", "-f", private_relative)
    git(git_repo, "commit", "--quiet", "-m", "add exact private root")
    private.write_text("modified private", encoding="utf-8")
    public = git_repo / f"{private.name}-public"
    public.write_text("public", encoding="utf-8")

    files = capture_snapshot(git_repo)["files"]

    assert private_relative not in files
    assert public.relative_to(git_repo).as_posix() in files


@pytest.mark.parametrize(
    "private_relative",
    [
        ".agent-coordination/runtime",
        ".Agent-Coordination/Handoffs",
        ".AGENT-COORDINATION/Archive",
    ],
)
def test_snapshot_excludes_deleted_gitlinks_at_exact_private_roots(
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
    public = git_repo / ".agent-coordination" / "runtime-public"
    public.parent.mkdir(parents=True, exist_ok=True)
    public.write_text("public", encoding="utf-8")

    files = capture_snapshot(git_repo)["files"]

    assert private_relative not in files
    assert ".agent-coordination/runtime-public" in files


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


def test_snapshot_rejects_final_file_swap_to_external_symlink(
    git_repo: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    victim = git_repo / "victim.txt"
    victim.write_bytes(b"safe")
    external = tmp_path_factory.mktemp("external-final-race") / "secret.txt"
    external.write_bytes(b"EXTERNAL-FINAL-SECRET")
    original_open = os.open
    swapped = False

    def racing_open(path: object, flags: int, *args: object, **kwargs: object) -> int:
        nonlocal swapped
        if Path(path) == victim and not swapped:
            swapped = True
            victim.unlink()
            victim.symlink_to(external)
        return original_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(snapshots.os, "O_NOFOLLOW", 0, raising=False)
    monkeypatch.setattr(snapshots.os, "open", racing_open)

    entry = capture_snapshot(git_repo)["files"]["victim.txt"]

    assert swapped
    assert entry["sha256"] == "missing"
    assert hashlib.sha256(b"EXTERNAL-FINAL-SECRET").hexdigest() not in str(entry)


def test_snapshot_rejects_parent_swap_to_external_directory(
    git_repo: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parent = git_repo / "public-dir"
    parent.mkdir()
    victim = parent / "victim.txt"
    victim.write_bytes(b"safe")
    external = tmp_path_factory.mktemp("external-parent-race")
    (external / "victim.txt").write_bytes(b"EXTERNAL-PARENT-SECRET")
    parked = git_repo / "parked-public-dir"
    original_open = os.open
    swapped = False

    def racing_open(path: object, flags: int, *args: object, **kwargs: object) -> int:
        nonlocal swapped
        if Path(path) == victim and not swapped:
            swapped = True
            parent.rename(parked)
            parent.symlink_to(external, target_is_directory=True)
        return original_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(snapshots.os, "O_NOFOLLOW", 0, raising=False)
    monkeypatch.setattr(snapshots.os, "open", racing_open)

    entry = capture_snapshot(git_repo)["files"]["public-dir/victim.txt"]

    assert swapped
    assert entry["sha256"] == "missing"
    assert hashlib.sha256(b"EXTERNAL-PARENT-SECRET").hexdigest() not in str(entry)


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
            {"workKey": "WK-8", "paths": [claim_path], "owner": "agent-a"},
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
        {"workKey": "WK-8", "paths": [claim_path], "owner": "agent-a"},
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


def test_report_swap_at_read_boundary_never_serializes_external_content(
    git_repo: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    report_path = write_report(git_repo)
    parked = git_repo / "report-parked.json"
    external = tmp_path_factory.mktemp("external-report-boundary") / "report.json"
    external.write_text(
        json.dumps(report(summary="EXTERNAL SECRET MUST NOT SERIALIZE")),
        encoding="utf-8",
    )
    original_read_bytes = Path.read_bytes
    original_fdopen = os.fdopen
    swapped = False

    def swap_once() -> None:
        nonlocal swapped
        if swapped:
            return
        swapped = True
        report_path.rename(parked)
        try:
            report_path.symlink_to(external)
        except OSError:
            parked.rename(report_path)
            pytest.skip("file symlinks unavailable")

    def racing_read_bytes(path: Path) -> bytes:
        if path == report_path:
            swap_once()
        return original_read_bytes(path)

    def racing_fdopen(descriptor: int, *args: object, **kwargs: object):
        swap_once()
        return original_fdopen(descriptor, *args, **kwargs)

    monkeypatch.setattr(Path, "read_bytes", racing_read_bytes)
    monkeypatch.setattr(handoff_module.os, "fdopen", racing_fdopen)

    with pytest.raises(ConfigError, match="report"):
        create_handoff(git_repo, "WK-8", report_path)

    assert swapped
    target = git_repo / ".agent-coordination" / "handoffs" / "WK-8.md"
    assert not target.exists() or "EXTERNAL SECRET" not in target.read_text(encoding="utf-8")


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


def test_handoff_revalidates_coordination_identity_before_lock(
    git_repo: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordination = git_repo / ".agent-coordination"
    (coordination / "handoffs").mkdir(parents=True)
    (coordination / "runtime" / "locks").mkdir(parents=True)
    parked = git_repo / ".agent-coordination-parked"
    external = tmp_path_factory.mktemp("external-coordination-race")
    (external / "handoffs").mkdir()
    (external / "runtime" / "locks").mkdir(parents=True)
    original_lock = handoff_module.exclusive_lock
    swapped = False

    @contextmanager
    def racing_lock(path: Path, **kwargs: object):
        nonlocal swapped
        if not swapped:
            swapped = True
            coordination.rename(parked)
            coordination.symlink_to(external, target_is_directory=True)
        with original_lock(path, **kwargs):
            yield

    monkeypatch.setattr(handoff_module, "exclusive_lock", racing_lock)

    with pytest.raises(ConfigError, match="unsafe handoff"):
        create_handoff(git_repo, "WK-8", write_report(git_repo))

    assert swapped
    assert not (external / "handoffs" / "WK-8.md").exists()
    assert not list((external / "runtime" / "locks").iterdir())


def test_handoff_revalidates_handoffs_identity_inside_atomic_write(
    git_repo: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordination = git_repo / ".agent-coordination"
    handoffs = coordination / "handoffs"
    handoffs.mkdir(parents=True)
    (coordination / "runtime" / "locks").mkdir(parents=True)
    parked = coordination / "handoffs-parked"
    external = tmp_path_factory.mktemp("external-handoffs-race")
    original_write = handoff_module.create_text_exclusive
    swapped = False

    def racing_write(path: Path, text: str, **kwargs: object) -> None:
        nonlocal swapped
        if not swapped:
            swapped = True
            handoffs.rename(parked)
            handoffs.symlink_to(external, target_is_directory=True)
        original_write(path, text, **kwargs)

    monkeypatch.setattr(handoff_module, "create_text_exclusive", racing_write)

    with pytest.raises(ConfigError, match="unsafe handoff"):
        create_handoff(git_repo, "WK-8", write_report(git_repo))

    assert swapped
    assert not (external / "WK-8.md").exists()


def test_handoff_atomic_failure_leaves_prior_intact(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    claim = claim_metadata(git_repo)
    target = create_handoff(git_repo, "WK-8", write_report(git_repo), claim)
    prior = target.read_bytes()
    changed = report(risks=["Different risk evidence"])

    def fail_replace(path: Path, text: str, **kwargs: object) -> None:
        raise OSError("replace failed")

    monkeypatch.setattr("p2s_coord.handoff_service.atomic_write_text", fail_replace)
    with pytest.raises(ConfigError, match="write handoff"):
        create_handoff(git_repo, "WK-8", write_report(git_repo, changed), claim)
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


def claim_metadata(git_repo: Path, owner: str = "agent-a") -> dict[str, object]:
    return {
        "workKey": "WK-8",
        "paths": ["lib/a.txt"],
        "baseHead": git(git_repo, "rev-parse", "HEAD"),
        "owner": owner,
        "ownerToken": "NEVER-SERIALIZE",
    }


def test_claimless_handoff_cannot_overwrite_claimed_pending_handoff(
    git_repo: Path,
) -> None:
    report_path = write_report(git_repo)
    target = create_handoff(git_repo, "WK-8", report_path, claim_metadata(git_repo))
    prior = target.read_bytes()
    changed = report(items=[{
        "id": "ITEM-1",
        "summary": "Different evidence",
        "required": True,
        "verification": "unverified",
    }])

    with pytest.raises(ConflictError, match="provenance"):
        create_handoff(git_repo, "WK-8", write_report(git_repo, changed))

    assert target.read_bytes() == prior
    assert metadata(target)["claimScope"] == ["lib/a.txt"]


def test_claimed_refresh_rejects_different_stable_owner(git_repo: Path) -> None:
    report_path = write_report(git_repo)
    target = create_handoff(
        git_repo, "WK-8", report_path, claim_metadata(git_repo, "agent-a")
    )
    prior = target.read_bytes()

    with pytest.raises(ConflictError, match="provenance"):
        create_handoff(
            git_repo, "WK-8", report_path, claim_metadata(git_repo, "agent-b")
        )

    assert target.read_bytes() == prior
    assert "NEVER-SERIALIZE" not in target.read_text(encoding="utf-8")


def test_claim_metadata_requires_stable_owner_before_any_publication(
    git_repo: Path,
) -> None:
    report_path = write_report(git_repo)
    target = git_repo / ".agent-coordination" / "handoffs" / "WK-8.md"
    first = claim_metadata(git_repo)
    first.pop("owner")
    first["ownerToken"] = "token-a"
    second = dict(first)
    second["ownerToken"] = "token-b"

    for claim in (first, second):
        with pytest.raises(ConfigError, match="claim owner"):
            create_handoff(git_repo, "WK-8", report_path, claim)
        assert not target.exists()


def test_same_evidence_retry_is_byte_for_byte_idempotent(git_repo: Path) -> None:
    report_path = write_report(git_repo)
    claim = claim_metadata(git_repo)
    target = create_handoff(git_repo, "WK-8", report_path, claim)
    prior = target.read_bytes()

    retried = create_handoff(git_repo, "WK-8", report_path, claim)

    assert retried == target
    assert target.read_bytes() == prior


def test_claimless_different_evidence_cannot_replace_first_publication(
    git_repo: Path,
) -> None:
    target = create_handoff(git_repo, "WK-8", write_report(git_repo))
    prior = target.read_bytes()
    changed = report(risks=["Different risk evidence"])

    with pytest.raises(ConflictError, match="provenance"):
        create_handoff(git_repo, "WK-8", write_report(git_repo, changed))

    assert target.read_bytes() == prior


def test_handoff_rejects_report_over_byte_limit_before_json_parse(
    git_repo: Path,
) -> None:
    path = git_repo / "report.json"
    path.write_bytes(b" " * (256 * 1024 + 1))

    with pytest.raises(ConfigError, match="report is too large"):
        create_handoff(git_repo, "WK-8", path)


def test_handoff_rejects_huge_json_integer_with_controlled_error(
    git_repo: Path,
) -> None:
    raw = json.dumps(report()).replace('"exitCode": 0', '"exitCode": ' + "9" * 5000)
    path = git_repo / "report.json"
    path.write_text(raw, encoding="utf-8")

    with pytest.raises(ConfigError, match="invalid report JSON"):
        create_handoff(git_repo, "WK-8", path)


def test_handoff_rejects_deep_json_with_controlled_error(git_repo: Path) -> None:
    path = git_repo / "report.json"
    path.write_text("[" * 200 + "0" + "]" * 200, encoding="utf-8")

    with pytest.raises(ConfigError, match="invalid report JSON"):
        create_handoff(git_repo, "WK-8", path)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        (
            "items",
            [
                {
                    "id": f"ITEM-{index}",
                    "summary": "bounded",
                    "required": True,
                    "verification": "unverified",
                }
                for index in range(257)
            ],
        ),
        ("tests", [{"command": "pytest", "exitCode": 0}] * 257),
        ("risks", ["risk"] * 257),
        ("documentImpact", ["none"] * 257),
        ("memoryReasons", ["none"] * 257),
        ("updates", ["update"] * 257),
    ],
)
def test_handoff_rejects_overlong_report_collections(
    git_repo: Path, field: str, value: object
) -> None:
    with pytest.raises(ConfigError, match=rf"report {field} has too many entries"):
        create_handoff(git_repo, "WK-8", write_report(git_repo, report(**{field: value})))


def test_handoff_string_limit_is_utf8_byte_exact(git_repo: Path) -> None:
    exact = "가" * 5461 + "a"
    target = create_handoff(
        git_repo, "WK-exact", write_report(git_repo, report(summary=exact))
    )
    assert exact in target.read_text(encoding="utf-8")

    over = exact + "가"
    with pytest.raises(ConfigError, match="report summary exceeds UTF-8 byte limit"):
        create_handoff(
            git_repo, "WK-over", write_report(git_repo, report(summary=over))
        )


def test_handoff_rejects_total_serialized_output_over_limit(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(handoff_module, "_MAX_HANDOFF_BYTES", 128, raising=False)

    with pytest.raises(ConfigError, match="handoff is too large"):
        create_handoff(git_repo, "WK-8", write_report(git_repo))

    assert not (git_repo / ".agent-coordination" / "handoffs" / "WK-8.md").exists()


def test_snapshot_rejects_status_over_entry_limit(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(snapshots, "_MAX_SNAPSHOT_FILES", 2, raising=False)
    for index in range(3):
        (git_repo / f"dirty-{index}.txt").write_text("dirty", encoding="utf-8")

    with pytest.raises(ConfigError, match="snapshot has too many changed paths"):
        capture_snapshot(git_repo)


def test_snapshot_rejects_over_limit_before_splitting_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class SplitForbidden(bytes):
        def split(self, *args: object, **kwargs: object) -> list[bytes]:
            raise AssertionError("oversized status must be bounded before split")

    monkeypatch.setattr(snapshots, "_MAX_SNAPSHOT_FILES", 2)
    data = SplitForbidden(b"?? a\0?? b\0?? c\0")

    with pytest.raises(ConfigError, match="snapshot has too many changed paths"):
        snapshots._parse_status(data)


def test_existing_handoff_size_is_bounded_before_read(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report_path = write_report(git_repo)
    target = create_handoff(git_repo, "WK-8", report_path)
    target.write_bytes(b" " * (1024 * 1024 + 1))
    original_read_text = Path.read_text

    def guarded_read_text(path: Path, *args: object, **kwargs: object) -> str:
        if path == target:
            raise AssertionError("oversized handoff must not be read")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", guarded_read_text)

    with pytest.raises(ConflictError, match="safely replaceable"):
        create_handoff(git_repo, "WK-8", report_path)


def test_existing_handoff_huge_integer_is_controlled(git_repo: Path) -> None:
    report_path = write_report(git_repo)
    target = create_handoff(git_repo, "WK-8", report_path)
    target.write_text(
        '---\n{"workKey":"WK-8","lifecycle":"handoff-pending","n":'
        + "9" * 5000
        + "}\n---\nbody",
        encoding="utf-8",
    )

    with pytest.raises(ConflictError, match="safely replaceable"):
        create_handoff(git_repo, "WK-8", report_path)


@pytest.mark.parametrize("length", [41, 63, 64])
def test_handoff_rejects_object_id_length_not_matching_sha1_repository(
    git_repo: Path, length: int
) -> None:
    claim = claim_metadata(git_repo)
    claim["baseHead"] = "a" * length

    with pytest.raises(ConfigError, match="object format"):
        create_handoff(git_repo, "WK-8", write_report(git_repo), claim)


def test_handoff_rejects_nonexistent_full_length_base_head(git_repo: Path) -> None:
    claim = claim_metadata(git_repo)
    claim["baseHead"] = "f" * 40

    with pytest.raises(ConfigError, match="existing commit"):
        create_handoff(git_repo, "WK-8", write_report(git_repo), claim)


def test_handoff_rejects_existing_non_commit_base_head(git_repo: Path) -> None:
    blob = git(git_repo, "hash-object", "-w", "README.md")
    claim = claim_metadata(git_repo)
    claim["baseHead"] = blob

    with pytest.raises(ConfigError, match="existing commit"):
        create_handoff(git_repo, "WK-8", write_report(git_repo), claim)


def test_handoff_normalizes_valid_base_head_case(git_repo: Path) -> None:
    claim = claim_metadata(git_repo)
    claim["baseHead"] = str(claim["baseHead"]).upper()

    target = create_handoff(git_repo, "WK-8", write_report(git_repo), claim)

    assert metadata(target)["baseHead"] == git(git_repo, "rev-parse", "HEAD")


def test_handoff_accepts_exact_sha256_commit_id(tmp_path: Path) -> None:
    repo = tmp_path / "sha256-repo"
    repo.mkdir()
    git(repo, "init", "--quiet", "--object-format=sha256")
    git(repo, "config", "user.name", "P2S Tests")
    git(repo, "config", "user.email", "p2s-tests@example.invalid")
    (repo / "README.md").write_text("initial\n", encoding="utf-8")
    git(repo, "add", "README.md")
    git(repo, "commit", "--quiet", "-m", "initial")
    head = git(repo, "rev-parse", "HEAD")
    assert len(head) == 64
    claim = {
        "workKey": "WK-256",
        "paths": ["README.md"],
        "baseHead": head.upper(),
        "owner": "agent-a",
    }

    target = create_handoff(repo, "WK-256", write_report(repo), claim)

    assert metadata(target)["baseHead"] == head
