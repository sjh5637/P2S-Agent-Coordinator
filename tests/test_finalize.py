import json
from pathlib import Path

import pytest

from conftest import git
import p2s_coord.finalize_service as finalize_module
from p2s_coord.config import default_config
from p2s_coord.errors import ConfigError, ConflictError
from p2s_coord.finalize_service import TERMINAL_ITEM_RESULTS, consume, finalize, memory_required
from p2s_coord.handoff_service import create_handoff
from p2s_coord.state_store import ActiveIndexStore

NOW = "2026-09-01T00:00:00Z"

def write_config(repo: Path, commands: tuple[str, ...] = ()) -> None:
    config = default_config()
    config["verificationProfiles"]["targeted-change"]["requiredCommands"] = list(commands)
    path = repo / ".agent-coordination" / "config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config), encoding="utf-8")

def report(**updates: object) -> dict[str, object]:
    value: dict[str, object] = {
        "lifecycleState": "handoff-pending", "summary": "Finalize safely",
        "items": [{"id": "ITEM-1", "summary": "Verify result", "required": True, "verification": "unverified"}],
        "tests": [], "risks": [], "documentImpact": [], "memoryCandidate": False,
        "memoryReasons": [], "verificationProfile": "targeted-change",
    }
    value.update(updates)
    return value

def publish(repo: Path, **updates: object) -> Path:
    report_path = repo / "report.json"
    report_path.write_text(json.dumps(report(**updates)), encoding="utf-8")
    path = create_handoff(repo, "work", report_path)
    return path

def evidence(repo: Path, value: object) -> Path:
    path = repo / "evidence.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    return path

def success_evidence(repo: Path, commands: tuple[str, ...] = ()) -> Path:
    return evidence(repo, {"items": {"ITEM-1": "complete"}, "tests": [
        {"command": command, "exitCode": 0, "executedAt": NOW} for command in commands
    ]})

def active_record() -> dict[str, object]:
    return {
        "workKey": "work", "lifecycleState": "handoff-pending", "verificationResult": "unverified",
        "owner": "agent", "scope": ["readme.md"], "baseHead": "a" * 40,
        "claimedAt": NOW, "expiresAt": "2026-09-01T02:00:00Z", "updatedAt": NOW,
        "summary": "Finalize safely", "itemCounts": {"total": 1, "terminal": 0},
    }

def rewrite_metadata(path: Path, mutate) -> None:
    text = path.read_text(encoding="utf-8")
    front, body = text[4:].split("\n---\n", 1)
    metadata = json.loads(front)
    mutate(metadata)
    path.write_text(
        "---\n" + json.dumps(metadata, sort_keys=True) + "\n---\n" + body,
        encoding="utf-8",
        newline="\n",
    )

def test_terminal_and_memory_policy_constants() -> None:
    assert TERMINAL_ITEM_RESULTS == {"complete", "accepted-no-change", "superseded"}
    for reason in ("architecture", "data-contract", "security-rule", "durable-user-decision", "persistent-risk"):
        assert memory_required({"memoryReasons": [reason]}) is True
    assert memory_required({"memoryReasons": ["implementation-detail"]}) is False

def test_consume_detects_exact_byte_missing_and_head_drift(git_repo: Path) -> None:
    changed = git_repo / "odd 눈.bin"
    changed.write_bytes(b"before" + bytes([0]))
    handoff = publish(git_repo)
    assert consume(git_repo, "work").snapshot_matches is True
    changed.write_bytes(b"after" + bytes([0]))
    assert consume(git_repo, "work").changed_paths == ("odd 눈.bin",)
    changed.unlink()
    assert consume(git_repo, "work").changed_paths == ("odd 눈.bin",)
    changed.write_bytes(b"before" + bytes([0]))
    (git_repo / "next.txt").write_text("next", encoding="utf-8")
    git(git_repo, "add", "next.txt")
    git(git_repo, "commit", "--quiet", "-m", "next")
    result = consume(git_repo, "work")
    assert result.snapshot_matches is False and result.changed_paths == ()
    assert result.metadata["handoffHead"] != git(git_repo, "rev-parse", "HEAD")
    assert handoff.exists()

def test_consume_exposes_handoff_head_metadata_drift(git_repo: Path) -> None:
    handoff = publish(git_repo)
    def mutate(metadata: dict[str, object]) -> None:
        metadata["handoffHead"] = "0" * 40
    rewrite_metadata(handoff, mutate)
    result = consume(git_repo, "work")
    assert result.snapshot_matches is False
    assert result.changed_paths == ()

def test_consume_rejects_unexpected_private_metadata(git_repo: Path) -> None:
    handoff = publish(git_repo)
    def mutate(metadata: dict[str, object]) -> None:
        metadata["ownerToken"] = "must-not-survive"
    rewrite_metadata(handoff, mutate)
    with pytest.raises(ConfigError, match="metadata fields"):
        consume(git_repo, "work")

def test_consume_rejects_unexpected_private_item_metadata(git_repo: Path) -> None:
    handoff = publish(git_repo)
    def mutate(metadata: dict[str, object]) -> None:
        metadata["items"][0]["ownerToken"] = "must-not-survive"
    rewrite_metadata(handoff, mutate)
    with pytest.raises(ConfigError, match="item fields"):
        consume(git_repo, "work")

@pytest.mark.parametrize("relative", ["../escape", "/absolute", "C:/absolute", ".agent-coordination/runtime/private"])
def test_consume_rejects_unsafe_snapshot_paths(git_repo: Path, relative: str) -> None:
    handoff = publish(git_repo)
    def mutate(metadata: dict[str, object]) -> None:
        metadata["snapshot"]["files"] = {relative: {"classification": "??", "sha256": "missing"}}
    rewrite_metadata(handoff, mutate)
    with pytest.raises(ConfigError, match="snapshot path"):
        consume(git_repo, "work")

def test_consume_rejects_malformed_or_linked_handoff(git_repo: Path, tmp_path: Path) -> None:
    handoff = publish(git_repo)
    handoff.write_text("not-frontmatter", encoding="utf-8")
    with pytest.raises(ConfigError, match="handoff"):
        consume(git_repo, "work")
    handoff.unlink()
    outside = tmp_path / "outside.md"
    outside.write_text("secret", encoding="utf-8")
    try:
        handoff.symlink_to(outside)
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises(ConfigError, match="handoff"):
        consume(git_repo, "work")

@pytest.mark.parametrize("verification", ["bad", "unverified", "archived"])
def test_finalize_rejects_invalid_verification(git_repo: Path, verification: str) -> None:
    write_config(git_repo)
    publish(git_repo)
    with pytest.raises(ConfigError, match="verification"):
        finalize(git_repo, "work", verification, "not-required", success_evidence(git_repo), None)

def test_finalize_validates_item_ids_results_profile_and_memory(git_repo: Path) -> None:
    write_config(git_repo, ("pytest",))
    publish(git_repo, memoryReasons=["architecture"])
    with pytest.raises(ConfigError, match="unknown item"):
        finalize(git_repo, "work", "complete", "updated", evidence(git_repo, {"items": {"UNKNOWN": "complete"}, "tests": []}), None)
    with pytest.raises(ConfigError, match="item result"):
        finalize(git_repo, "work", "complete", "updated", evidence(git_repo, {"items": {"ITEM-1": "partial"}, "tests": []}), None)
    with pytest.raises(ConfigError, match="verification profile"):
        finalize(git_repo, "work", "complete", "updated", success_evidence(git_repo), None)
    with pytest.raises(ConfigError, match="memory"):
        finalize(git_repo, "work", "complete", "not-required", success_evidence(git_repo, ("pytest",)), None)

def test_finalize_supports_legacy_verification_profile_name(git_repo: Path) -> None:
    write_config(git_repo)
    handoff = publish(git_repo)
    def mutate(metadata: dict[str, object]) -> None:
        metadata["verificationProfile"] = metadata.pop("profile")
    rewrite_metadata(handoff, mutate)
    finalize(git_repo, "work", "complete", "not-required", success_evidence(git_repo), None)

def test_partial_requires_lifecycle_preserves_body_and_updates_active(git_repo: Path) -> None:
    write_config(git_repo)
    handoff = publish(git_repo)
    ActiveIndexStore(git_repo).replace([active_record()])
    original_body = handoff.read_text(encoding="utf-8").split("\n---\n", 1)[1]
    with pytest.raises(ConfigError, match="next lifecycle"):
        finalize(git_repo, "work", "partial", "failed", success_evidence(git_repo), None)
    finalize(git_repo, "work", "partial", "failed", success_evidence(git_repo), "blocked")
    assert handoff.exists()
    text = handoff.read_text(encoding="utf-8")
    assert text.split("\n---\n", 1)[1] == original_body
    metadata = consume(git_repo, "work").metadata
    assert metadata["lifecycle"] == "blocked"
    assert metadata["memoryDisposition"] == "failed"
    record = ActiveIndexStore(git_repo).load()[0]
    assert record["lifecycleState"] == "blocked"
    assert record["verificationResult"] == "partial"

def test_partial_claimless_handoff_does_not_require_active_record(git_repo: Path) -> None:
    write_config(git_repo)
    handoff = publish(git_repo)
    finalize(git_repo, "work", "partial", "not-required", success_evidence(git_repo), "active")
    assert handoff.exists()
    assert consume(git_repo, "work").metadata["lifecycle"] == "active"

def test_complete_forbids_snapshot_drift(git_repo: Path) -> None:
    write_config(git_repo)
    changed = git_repo / "changed.txt"
    changed.write_text("before", encoding="utf-8")
    publish(git_repo)
    changed.write_text("after", encoding="utf-8")
    with pytest.raises(ConflictError, match="snapshot"):
        finalize(git_repo, "work", "complete", "not-required", success_evidence(git_repo), None)

def test_successful_terminal_finalize_is_idempotent_and_archives_relative_path(git_repo: Path) -> None:
    write_config(git_repo)
    handoff = publish(git_repo)
    ActiveIndexStore(git_repo).replace([active_record()])
    evidence_path = success_evidence(git_repo)
    finalize(git_repo, "work", "complete", "not-required", evidence_path, None)
    finalize(git_repo, "work", "complete", "not-required", evidence_path, None)
    ledger = (git_repo / ".agent-coordination" / "ledger.md").read_text(encoding="utf-8")
    assert ledger.count("Work-Key=work") == 1
    assert str(git_repo) not in ledger
    archives = list((git_repo / ".agent-coordination" / "archive").rglob("work.md"))
    assert len(archives) == 1
    assert not handoff.exists()
    assert ActiveIndexStore(git_repo).load() == []
    assert "ownerToken" not in archives[0].read_text(encoding="utf-8")

@pytest.mark.parametrize("stage", ["archive", "ledger", "state", "remove"])
def test_terminal_failure_is_controlled_and_retry_converges(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    write_config(git_repo)
    handoff = publish(git_repo)
    ActiveIndexStore(git_repo).replace([active_record()])
    evidence_path = success_evidence(git_repo)
    calls = 0

    if stage == "archive":
        original = finalize_module.create_text_exclusive
        def fail_once(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise OSError("injected archive failure")
            return original(*args, **kwargs)
        monkeypatch.setattr(finalize_module, "create_text_exclusive", fail_once)
    elif stage == "ledger":
        original = finalize_module.atomic_write_text
        def fail_once(path, *args, **kwargs):
            nonlocal calls
            if Path(path).name == "ledger.md":
                calls += 1
                if calls == 1:
                    raise OSError("injected ledger failure")
            return original(path, *args, **kwargs)
        monkeypatch.setattr(finalize_module, "atomic_write_text", fail_once)
    elif stage == "state":
        original = ActiveIndexStore.replace
        def fail_once(self, *args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise OSError("injected state failure")
            return original(self, *args, **kwargs)
        monkeypatch.setattr(ActiveIndexStore, "replace", fail_once)
    else:
        original = finalize_module._remove_handoff
        def fail_once(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise ConfigError("injected removal failure")
            return original(*args, **kwargs)
        monkeypatch.setattr(finalize_module, "_remove_handoff", fail_once)

    with pytest.raises(ConfigError, match="archive|ledger|active|removal"):
        finalize(git_repo, "work", "complete", "not-required", evidence_path, None)
    assert handoff.exists()
    finalize(git_repo, "work", "complete", "not-required", evidence_path, None)
    ledger = (git_repo / ".agent-coordination" / "ledger.md").read_text(encoding="utf-8")
    archives = list((git_repo / ".agent-coordination" / "archive").rglob("work.md"))
    assert ledger.count("Work-Key=work") == 1
    assert len(archives) == 1
    archive_metadata = json.loads(archives[0].read_text(encoding="utf-8")[4:].split("\n---\n", 1)[0])
    assert archive_metadata["finalizedAt"] in ledger
    assert not handoff.exists()
    assert ActiveIndexStore(git_repo).load() == []

def test_conflicting_ledger_is_controlled(git_repo: Path) -> None:
    write_config(git_repo)
    handoff = publish(git_repo)
    ledger = git_repo / ".agent-coordination" / "ledger.md"
    ledger.write_text(
        "# P2S Coordination Ledger\n\n| Timestamp | Event | Details |\n"
        "| --- | --- | --- |\n"
        "| old | finalized | Work-Key=work; result=complete; archive=x; evidence=bad |\n",
        encoding="utf-8",
        newline="\n",
    )
    with pytest.raises(ConflictError, match="ledger"):
        finalize(git_repo, "work", "complete", "not-required", success_evidence(git_repo), None)
    assert handoff.exists()
    assert not list((git_repo / ".agent-coordination" / "archive").rglob("work.md"))

def test_partial_write_uses_directory_identity_validator(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_config(git_repo)
    publish(git_repo)
    original = finalize_module.atomic_write_text
    validated = False
    def capture(path, *args, **kwargs):
        nonlocal validated
        if Path(path).name == "work.md":
            assert callable(kwargs.get("validate"))
            kwargs["validate"]()
            validated = True
        return original(path, *args, **kwargs)
    monkeypatch.setattr(finalize_module, "atomic_write_text", capture)
    finalize(git_repo, "work", "partial", "not-required", success_evidence(git_repo), "active")
    assert validated

def test_conflicting_archive_is_controlled(git_repo: Path) -> None:
    write_config(git_repo)
    publish(git_repo)
    evidence_path = success_evidence(git_repo)
    archive = git_repo / ".agent-coordination" / "archive" / "2026-09" / "work.md"
    archive.parent.mkdir(parents=True)
    archive.write_text("conflict", encoding="utf-8")
    with pytest.raises(ConflictError, match="archive"):
        finalize(git_repo, "work", "complete", "not-required", evidence_path, None)

def test_evidence_read_is_bounded_and_rejects_symlink(git_repo: Path, tmp_path: Path) -> None:
    write_config(git_repo)
    publish(git_repo)
    huge = git_repo / "huge.json"
    huge.write_bytes(b" " * (1024 * 1024 + 1))
    with pytest.raises(ConfigError, match="evidence"):
        finalize(git_repo, "work", "complete", "not-required", huge, None)
    outside = tmp_path / "outside.json"
    outside.write_text('{"items":{},"tests":[]}', encoding="utf-8")
    linked = git_repo / "linked.json"
    try:
        linked.symlink_to(outside)
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises(ConfigError, match="evidence"):
        finalize(git_repo, "work", "complete", "not-required", linked, None)
