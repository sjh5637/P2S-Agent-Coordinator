import hashlib
import json
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from conftest import git
from p2s_coord.claims import ClaimRequest, ClaimService
from p2s_coord.config import default_config
from p2s_coord.doctor import DoctorResult, Issue, run_doctor
from p2s_coord.finalize_service import finalize
from p2s_coord.legacy import reopen, build_migration_plan
from p2s_coord.planning import apply_plan
from p2s_coord.state_store import ActiveIndexStore
from test_finalize import publish, success_evidence, active_record, report
from p2s_coord.handoff_service import create_handoff


def write(repo, relative, text):
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


@pytest.fixture
def repo(git_repo):
    write(git_repo, ".agent-coordination/config.json", json.dumps(default_config()))
    return git_repo


def claim(repo, key="work", paths=("src/a.py",), expired=False):
    return ClaimService(repo).claim(ClaimRequest(
        key, "agent", paths, "private summary", git(repo, "rev-parse", "HEAD"),
        "2000-01-01T00:00:00Z", "2000-01-02T00:00:00Z" if expired else "2999-01-01T00:00:00Z",
    ))


def codes(repo):
    return {issue.code for issue in run_doctor(repo).issues}


def hashes(repo):
    return {p.relative_to(repo).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in repo.rglob("*") if p.is_file()}


def test_stale_claim_and_duplicate_work_key(repo):
    claim(repo, expired=True)
    write(repo, "AGENT_WORK_LOG.md", "- Work-Key: work\n")
    assert {"STALE_CLAIM", "DUPLICATE_WORK_KEY"} <= codes(repo)


def test_clean_read_only_and_stable_result(repo):
    before = hashes(repo)
    result = run_doctor(repo)
    assert result.issues == () and result.exit_code == 0
    assert result.to_json() == '{"issues": []}'
    assert hashes(repo) == before
    assert not (repo / ".agent-coordination/runtime").exists()
    assert run_doctor(repo).to_json() == result.to_json()


def test_result_is_immutable_and_status_is_setup_sensitive():
    issue = Issue("STALE_CLAIM", "Expired", "claim.json")
    with pytest.raises(FrozenInstanceError):
        issue.code = "changed"
    assert DoctorResult((issue,)).exit_code == 1
    result = DoctorResult((issue, Issue("INVALID_CONFIG", "Invalid")))
    assert result.exit_code == 2
    assert len(json.loads(result.to_json())["issues"]) == 2


@pytest.mark.parametrize("value", [None, "broken", "[]", '{"schemaVersion": 9}'])
def test_invalid_config(git_repo, value):
    if value is not None:
        write(git_repo, ".agent-coordination/config.json", value)
    assert "INVALID_CONFIG" in codes(git_repo)
    assert run_doctor(git_repo).exit_code == 2


@pytest.mark.parametrize("field,value,code", [
    ("coordinationVersion", "9.0.0", "VERSION_MISMATCH"),
    ("contextBytes", 8193, "CONTEXT_BUDGET"),
])
def test_config_contract(repo, field, value, code):
    config = default_config()
    (config["outputBudget"] if field == "contextBytes" else config)[field] = value
    write(repo, ".agent-coordination/config.json", json.dumps(config))
    assert code in codes(repo)
    assert run_doctor(repo).exit_code == 2


def test_missing_routes_and_root_line_budget(repo):
    config = default_config()
    config["rootInstructionPaths"] = ["AGENTS.md", "missing.md"]
    config["documentRoutes"] = [{"changeType": "code", "pathGlobs": ["src/**"],
        "read": ["routing.md"], "priority": 1, "updateWhen": "changed", "verificationProfile": "read-only"}]
    write(repo, ".agent-coordination/config.json", json.dumps(config))
    write(repo, "AGENTS.md", "line\n" * 481)
    assert {"ROOT_INSTRUCTION_BUDGET", "MISSING_DOCUMENT_ROUTE"} <= codes(repo)


@pytest.mark.parametrize("text", [
    "<!-- P2S-COORD:START -->", "<!-- P2S-COORD:END -->\n<!-- P2S-COORD:START -->",
    "inline <!-- P2S-COORD:START -->\n<!-- P2S-COORD:END -->",
    "<!-- P2S-COORD:START -->\n<!-- P2S-COORD:END -->\n" * 2,
])
def test_malformed_marker(repo, text):
    write(repo, "CLAUDE.md", text)
    assert "MALFORMED_MARKER" in codes(repo)


def test_tracked_runtime(repo):
    write(repo, ".agent-coordination/runtime/state.json", "{}")
    git(repo, "add", ".agent-coordination/runtime/state.json")
    assert "TRACKED_RUNTIME" in codes(repo)


def test_valid_multipath_claim_is_not_overlap(repo):
    claim(repo, paths=("src", "src/a.py", "tests/test_a.py"))
    assert run_doctor(repo).issues == ()


def test_broken_claim_does_not_hide_stale_claim_or_leak_secrets(repo):
    data = claim(repo, expired=True)
    write(repo, ".agent-coordination/runtime/claims/broken.json", "broken SECRET")
    before = hashes(repo)
    result = run_doctor(repo)
    assert {"INVALID_JSON", "STALE_CLAIM"} <= {i.code for i in result.issues}
    assert hashes(repo) == before
    assert "SECRET" not in result.to_json() and data["ownerToken"] not in result.to_json()
    assert "private summary" not in result.to_json()


@pytest.mark.parametrize("field,value", [("updatedAt", "yesterday"), ("paths", []), ("ownerToken", 5)])
def test_malformed_claim_schema(repo, field, value):
    data = claim(repo)
    data[field] = value
    ClaimService(repo)._claim_path("work").write_text(json.dumps(data), encoding="utf-8")
    assert "INVALID_JSON" in codes(repo)


def test_overlap_and_diverged_base(repo):
    claim(repo, "first", ("src",))
    second = claim(repo, "second", ("elsewhere",))
    second["paths"] = ["src/child.py"]
    second["baseHead"] = "0" * 40
    ClaimService(repo)._claim_path("second").write_text(json.dumps(second), encoding="utf-8")
    assert {"OVERLAPPING_CLAIM", "BASE_HEAD_DIVERGED"} <= codes(repo)


def test_repository_root_claim_overlaps_every_descendant(repo):
    claim(repo, "first", ("src",))
    second = claim(repo, "second", ("elsewhere",))
    second["paths"] = ["."]
    ClaimService(repo)._claim_path("second").write_text(json.dumps(second), encoding="utf-8")

    assert "OVERLAPPING_CLAIM" in codes(repo)


def test_orphan_active_and_malformed_entry_are_both_reported(repo):
    claim(repo)
    ClaimService(repo)._claim_path("work").unlink()
    path = repo / ".agent-coordination/runtime/active.json"
    data = json.loads(path.read_text())
    data["records"].insert(0, {"bad": "PRIVATE"})
    path.write_text(json.dumps(data), encoding="utf-8")
    assert {"INVALID_JSON", "ORPHAN_ACTIVE_RECORD"} <= codes(repo)


def test_non_git_setup_still_diagnoses_config_and_markers(tmp_path):
    write(tmp_path, "AGENTS.md", "<!-- P2S-COORD:END -->")
    result = run_doctor(tmp_path)
    assert result.exit_code == 2
    assert {"INVALID_CONFIG", "MALFORMED_MARKER"} <= {i.code for i in result.issues}


def test_handoff_drift_and_malformed_neighbor_are_read_only(repo):
    publish(repo)
    write(repo, ".agent-coordination/handoffs/broken.md", "PRIVATE BODY")
    write(repo, "new.txt", "drift")
    before = hashes(repo)
    result = run_doctor(repo)
    assert {"MALFORMED_HANDOFF", "SNAPSHOT_DRIFT"} <= {i.code for i in result.issues}
    assert "PRIVATE BODY" not in result.to_json()
    assert hashes(repo) == before


def test_finalized_archive_requires_exact_ledger_and_generation(repo):
    publish(repo)
    finalize(repo, "work", "complete", "not-required", success_evidence(repo), None)
    assert run_doctor(repo).issues == ()
    ledger = repo / ".agent-coordination/ledger.md"
    original = ledger.read_text()
    ledger.write_text(original.replace("Work-Key=work;", "Work-Key=work-other;"))
    assert "ARCHIVE_LEDGER_MISMATCH" in codes(repo)
    ledger.write_text(original.replace("generation=0", "generation=1"))
    assert "ARCHIVE_LEDGER_MISMATCH" in codes(repo)
    ledger.unlink()
    assert "MISSING_LEDGER_ROW" in codes(repo)


def test_old_archive_generations_and_reopened_state_are_clean(repo):
    publish(repo)
    proof = success_evidence(repo)
    finalize(repo, "work", "complete", "not-required", proof, None)
    reopen(repo, "work", "more work")
    assert run_doctor(repo).issues == ()
    finalize(repo, "work", "complete", "not-required", proof, None)
    assert len(list((repo / ".agent-coordination/archive").rglob("*.md"))) == 2
    before = hashes(repo)
    assert run_doctor(repo).issues == ()
    assert hashes(repo) == before


def test_partial_handoff_active_mismatch(repo):
    publish(repo)
    ActiveIndexStore(repo).replace([active_record()])
    finalize(repo, "work", "partial", "not-required", success_evidence(repo), "blocked")
    assert run_doctor(repo).issues == ()
    ActiveIndexStore(repo).replace([active_record()])
    assert "ACTIVE_HANDOFF_MISMATCH" in codes(repo)


def test_claim_pause_with_pending_handoff_is_reported_as_mismatch(repo):
    claim(repo)
    report_path = write(repo, "report.json", json.dumps(report()))
    create_handoff(repo, "work", report_path, ClaimService(repo).public_metadata("work"))
    records = ActiveIndexStore(repo).load()
    records[0]["lifecycleState"] = "blocked"
    ActiveIndexStore(repo).replace(records)
    assert "ACTIVE_HANDOFF_MISMATCH" in codes(repo)


def test_doctor_snapshot_does_not_refresh_git_index(repo):
    import os
    tracked = write(repo, "tracked.txt", "unchanged")
    git(repo, "add", "tracked.txt")
    git(repo, "commit", "-m", "tracked")
    publish(repo)
    stat = tracked.stat()
    os.utime(tracked, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))
    before = hashes(repo)
    assert run_doctor(repo).issues == ()
    assert hashes(repo) == before


def test_legacy_migration_candidate_is_not_a_finalized_archive(repo):
    write(repo, "AGENT_WORK_LOG.md", "- Work-Key: done\n- 상태: verified-complete\n")
    apply_plan(build_migration_plan(repo))
    assert "ARCHIVE_LEDGER_MISMATCH" not in codes(repo)
    assert "INVALID_JSON" not in codes(repo)


def test_missing_document_routes_keep_distinct_paths(repo):
    config = default_config()
    config["rootInstructionPaths"] = ["missing-one.md", "missing-two.md"]
    write(repo, ".agent-coordination/config.json", json.dumps(config))
    issues = [issue for issue in run_doctor(repo).issues if issue.code == "MISSING_DOCUMENT_ROUTE"]
    assert {issue.path for issue in issues} == {"missing-one.md", "missing-two.md"}


def test_linked_handoff_collection_is_not_followed(repo, tmp_path):
    target = tmp_path / "outside"
    target.mkdir()
    (target / "secret.md").write_text("PRIVATE BODY")
    link = repo / ".agent-coordination/handoffs"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation unavailable")
    before = (target / "secret.md").read_bytes()
    result = run_doctor(repo)
    assert "MALFORMED_HANDOFF" in {issue.code for issue in result.issues}
    assert "PRIVATE BODY" not in result.to_json()
    assert (target / "secret.md").read_bytes() == before


def test_bad_claim_does_not_hide_legacy_duplicate_of_finalized_archive(repo):
    publish(repo)
    finalize(repo, "work", "complete", "not-required", success_evidence(repo), None)
    write(repo, "AGENT_WORK_LOG.md", "- Work-Key: work\n")
    write(repo, ".agent-coordination/runtime/claims/broken.json", "INVALID PRIVATE")
    assert {"INVALID_JSON", "DUPLICATE_WORK_KEY"} <= codes(repo)
    ActiveIndexStore(repo).replace([active_record()])
    assert "ORPHAN_ACTIVE_RECORD" in codes(repo)


def test_archive_scan_has_one_global_file_limit(tmp_path):
    from p2s_coord.doctor import _check_archives

    archive = tmp_path / ".agent-coordination/archive"
    months = [archive / "2026-01", archive / "2026-02"]

    def synthetic_children(path, code):
        if path == archive:
            return months
        return [path / f"work-{index}.md" for index in range(2049)]

    issues = []

    def add(code, message, path=None):
        issues.append((code, path))

    assert _check_archives(tmp_path, add, synthetic_children) == set()
    assert issues == [("ARCHIVE_LEDGER_MISMATCH", archive)]


def test_stranded_active_index_temporary_file_is_reported(repo):
    publish(repo)
    temporary = write(
        repo,
        ".agent-coordination/runtime/.active.json.0123456789abcdef.tmp",
        "PRIVATE PARTIAL STATE",
    )

    result = run_doctor(repo)

    issues = [issue for issue in result.issues if issue.code == "INTERRUPTED_WRITE"]
    assert [issue.path for issue in issues] == [temporary.relative_to(repo).as_posix()]
    assert "PRIVATE PARTIAL STATE" not in result.to_json()


def test_repeated_document_routes_are_read_once(repo, monkeypatch):
    import p2s_coord.doctor as doctor

    config = default_config()
    config["rootInstructionPaths"] = ["guide.md"] * 1000
    write(repo, ".agent-coordination/config.json", json.dumps(config))
    guide = write(repo, "guide.md", "short guide")
    original = doctor._read
    reads = []

    def counted(path):
        if path == guide:
            reads.append(path)
        return original(path)

    monkeypatch.setattr(doctor, "_read", counted)
    assert doctor.run_doctor(repo).issues == ()
    assert reads == [guide]


def test_claim_collection_is_capped_at_active_index_limit(repo, monkeypatch):
    import p2s_coord.doctor as doctor

    first = claim(repo)
    service = ClaimService(repo)
    for index in range(1, 21):
        data = dict(first, workKey=f"work-{index}", paths=[f"src/{index}"])
        write(repo, service._claim_path(data["workKey"]).relative_to(repo), json.dumps(data))
    original = doctor._claim
    inspected = []

    def counted(root, path):
        inspected.append(path)
        return original(root, path)

    monkeypatch.setattr(doctor, "_claim", counted)
    result = doctor.run_doctor(repo)

    assert "DIAGNOSTIC_LIMIT" in {issue.code for issue in result.issues}
    assert len(inspected) <= 20


def test_claim_scope_collection_has_one_global_limit(repo, monkeypatch):
    import p2s_coord.doctor as doctor

    claim_path = write(repo, ".agent-coordination/runtime/claims/claim.json", "{}")
    head = git(repo, "rev-parse", "HEAD")

    def oversized_claim(root, path):
        assert path == claim_path
        return {
            "workKey": "work",
            "owner": "agent",
            "ownerToken": "PRIVATE",
            "paths": [f"src/{index}" for index in range(5000)],
            "summary": "PRIVATE",
            "baseHead": head,
            "claimedAt": "2000-01-01T00:00:00Z",
            "updatedAt": "2000-01-01T00:00:00Z",
            "expiresAt": "2999-01-01T00:00:00Z",
        }

    monkeypatch.setattr(doctor, "_claim", oversized_claim)
    result = doctor.run_doctor(repo)

    assert "DIAGNOSTIC_LIMIT" in {issue.code for issue in result.issues}
    assert "PRIVATE" not in result.to_json()


def test_handoff_collection_is_capped_at_active_index_limit(repo, monkeypatch):
    import p2s_coord.doctor as doctor
    from types import SimpleNamespace

    for index in range(21):
        write(repo, f".agent-coordination/handoffs/work-{index}.md", "ignored")
    inspected = []

    def read_handoff(root, key):
        inspected.append(key)
        return ({"lifecycle": "handoff-pending", "verificationResult": "unverified"}, "", b"", None)

    monkeypatch.setattr(doctor, "_read_handoff", read_handoff)
    monkeypatch.setattr(doctor, "_consume_metadata", lambda root, metadata: SimpleNamespace(snapshot_matches=True))
    result = doctor.run_doctor(repo)

    assert "DIAGNOSTIC_LIMIT" in {issue.code for issue in result.issues}
    assert len(inspected) <= 20
