import json
from pathlib import Path

import pytest

from conftest import git
from p2s_coord.claims import ClaimRequest, ClaimService
import p2s_coord.finalize_service as finalize_module
from p2s_coord.config import default_config
from p2s_coord.errors import ConfigError, ConflictError, PlanChangedError
from p2s_coord.finalize_service import consume, finalize
from p2s_coord.handoff_service import create_handoff
from p2s_coord.legacy import (
    build_detach_plan,
    build_migration_plan,
    classify_legacy_entries,
    detect_duplicate_keys,
    ensure_new_key_allowed,
    legacy_keys,
    p2s_keys,
    reopen,
)
from p2s_coord.markers import END_MARKER, START_MARKER, remove_marker
from p2s_coord.planning import apply_plan
from p2s_coord.state_store import ActiveIndexStore


def _legacy(repo: Path, text: str) -> tuple[Path, bytes]:
    path = repo / "AGENT_WORK_LOG.md"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path, path.read_bytes()


def _archive(
    repo: Path,
    key: str = "work",
    month: str = "2026-09",
    head: str = "a" * 40,
) -> Path:
    metadata = {
        "schemaVersion": 1,
        "workKey": key,
        "recordedAt": "2026-09-01T00:00:00Z",
        "lifecycle": "archived",
        "verificationResult": "complete",
        "items": [
            {
                "id": "ITEM-1",
                "summary": "kept item",
                "required": True,
                "verification": "complete",
            }
        ],
        "tests": [],
        "risks": [],
        "documentImpact": [],
        "memoryCandidate": False,
        "memoryReasons": [],
        "profile": "targeted-change",
        "updates": [],
        "claimScope": [],
        "claimOwner": None,
        "baseHead": head,
        "handoffHead": head,
        "snapshot": {"head": head, "files": {}},
        "memoryDisposition": "not-required",
        "evidence": {"items": {"ITEM-1": "complete"}, "tests": []},
        "finalizedAt": "2026-09-01T00:00:00Z",
        "finalizeFingerprint": "b" * 64,
    }
    path = repo / ".agent-coordination" / "archive" / month / f"{key}.md"
    path.parent.mkdir(parents=True)
    path.write_text(
        "---\n"
        + json.dumps(metadata, ensure_ascii=False, sort_keys=True)
        + "\n---\n# Original handoff\n\nOriginal detail.\n",
        encoding="utf-8",
        newline="\n",
    )
    return path


def _frontmatter(path: Path) -> tuple[dict[str, object], str]:
    text = path.read_text(encoding="utf-8")
    front, body = text[4:].split("\n---\n", 1)
    return json.loads(front), body


def test_migration_is_read_only_and_only_terminal_entries_become_archive_candidates(
    git_repo: Path,
) -> None:
    tmp_path = git_repo
    log, log_before = _legacy(
        tmp_path,
        "- Work-Key: `done`\n- 상태: verified-complete\n"
        "- Work-Key: `pending`\n- 상태: reported\n"
        "- Work-Key: `unknown`\n- 설명만 있음\n",
    )
    ledger = tmp_path / "AGENT_WORK_LEDGER.md"
    ledger.write_text("- Work-Key: `done`\n", encoding="utf-8")
    ledger_before = ledger.read_bytes()

    plan = build_migration_plan(tmp_path)

    assert plan.plan_id
    assert [mutation.relative_path for mutation in plan.mutations] == [
        ".agent-coordination/archive/legacy/done.md"
    ]
    assert dict(plan.metadata["classifications"]) == {
        "done": "terminal",
        "pending": "active",
        "unknown": "ambiguous",
    }
    assert plan.metadata["requiresUserReview"] == ("pending", "unknown")
    assert plan.metadata["sourcePreserved"] is True
    assert log.read_bytes() == log_before
    assert ledger.read_bytes() == ledger_before

    apply_plan(plan)
    assert log.read_bytes() == log_before
    assert ledger.read_bytes() == ledger_before
    migrated = tmp_path / plan.mutations[0].relative_path
    assert "verified-complete" in migrated.read_text(encoding="utf-8")


def test_duplicate_key_in_legacy_and_p2s_is_reported_without_mutation(
    tmp_path: Path,
) -> None:
    log, before = _legacy(tmp_path, "- Work-Key: `same-key`\n")
    handoff = tmp_path / ".agent-coordination" / "handoffs" / "same-key.md"
    handoff.parent.mkdir(parents=True)
    handoff.write_text("placeholder", encoding="utf-8")

    assert detect_duplicate_keys(tmp_path) == ("same-key",)
    assert log.read_bytes() == before


def test_legacy_key_conflicts_with_canonical_p2s_archive(tmp_path: Path) -> None:
    _legacy(tmp_path, "- Work-Key: `same-key`\n")
    _archive(tmp_path, key="same-key")

    assert detect_duplicate_keys(tmp_path) == ("same-key",)


def test_migration_apply_rejects_changed_legacy_source_without_writing_archive(
    git_repo: Path,
) -> None:
    tmp_path = git_repo
    log, _ = _legacy(tmp_path, "- Work-Key: `done`\n- 상태: verified-complete\n")
    ledger = tmp_path / "AGENT_WORK_LEDGER.md"
    ledger.write_text("- Work-Key: `done`\n", encoding="utf-8")
    plan = build_migration_plan(tmp_path)
    log.write_text(
        "- Work-Key: `done`\n- 상태: verified-complete\n- changed after review\n",
        encoding="utf-8",
    )

    with pytest.raises(PlanChangedError, match="changed after planning"):
        apply_plan(plan)

    assert not (
        tmp_path / ".agent-coordination" / "archive" / "legacy" / "done.md"
    ).exists()


def test_migration_apply_rejects_source_created_after_empty_plan(git_repo: Path) -> None:
    tmp_path = git_repo
    plan = build_migration_plan(tmp_path)
    (tmp_path / "AGENT_WORK_LOG.md").write_text(
        "- Work-Key: `late`\n- 상태: reported\n", encoding="utf-8"
    )

    with pytest.raises(PlanChangedError, match="changed after planning"):
        apply_plan(plan)


@pytest.mark.parametrize(
    "state,key,blocked",
    [
        ("legacy-active", "new-key", True),
        ("transition", "old-key", True),
        ("transition", "new-key", False),
        ("p2s-active", "new-key", False),
    ],
)
def test_new_key_write_guard(
    tmp_path: Path, state: str, key: str, blocked: bool
) -> None:
    _legacy(tmp_path, "- Work-Key: `old-key`\n")
    if blocked:
        with pytest.raises(ConflictError):
            ensure_new_key_allowed(tmp_path, key, state)
    else:
        ensure_new_key_allowed(tmp_path, key, state)


def test_new_key_write_guard_rejects_invalid_state_and_work_key(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        ensure_new_key_allowed(tmp_path, "../escape", "transition")
    with pytest.raises(ConfigError):
        ensure_new_key_allowed(tmp_path, "safe-key", "invented")


def test_legacy_parser_rejects_unsafe_key_and_bounded_input(tmp_path: Path) -> None:
    _legacy(tmp_path, "- Work-Key: `../escape`\n")
    with pytest.raises(ConfigError, match="Work-Key"):
        legacy_keys(tmp_path)

    (tmp_path / "AGENT_WORK_LOG.md").write_bytes(b"x" * (1024 * 1024 + 1))
    with pytest.raises(ConfigError, match="large|bounded"):
        classify_legacy_entries(tmp_path)


def test_legacy_parser_groups_repeated_key_blocks_without_regex_backtracking(
    tmp_path: Path,
) -> None:
    _legacy(
        tmp_path,
        "- Work-Key: `repeat`\n- 상태: reported\n"
        + ("- note: " + "x" * 1000 + "\n") * 200
        + "- Work-Key: `repeat`\n- 상태: verified-complete\n",
    )
    assert classify_legacy_entries(tmp_path) == {"repeat": "terminal"}


def test_latest_active_legacy_entry_is_not_overridden_by_older_completion(
    tmp_path: Path,
) -> None:
    _legacy(
        tmp_path,
        "- Work-Key: `repeat`\n- 상태: verified-complete\n"
        "- Work-Key: `repeat`\n- 상태: reported\n",
    )
    assert classify_legacy_entries(tmp_path) == {"repeat": "active"}


def test_top_level_partial_status_wins_over_complete_subitems(tmp_path: Path) -> None:
    _legacy(
        tmp_path,
        "- Work-Key: `math-play-shape`\n"
        "- Entry-ID: `entry-3`\n"
        "- 상태: `verified-partial`\n"
        "- 완료 항목:\n"
        "  1. [verified-complete] 구현과 단위 테스트 완료\n"
        "  2. [verified-complete] 문서 검증 완료\n",
    )
    assert classify_legacy_entries(tmp_path) == {"math-play-shape": "active"}


def test_migration_requires_git_and_guards_current_git_facts(tmp_path: Path, git_repo: Path) -> None:
    non_git = tmp_path / "plain"
    non_git.mkdir()
    _legacy(non_git, "- Work-Key: `work`\n- 상태: `verified-complete`\n")
    with pytest.raises(ConfigError, match="Git"):
        build_migration_plan(non_git)

    head = git(git_repo, "rev-parse", "HEAD")
    _legacy(
        git_repo,
        f"- Work-Key: `work`\n- 상태: `verified-complete`\n- 현재 HEAD: `{head}`\n",
    )
    plan = build_migration_plan(git_repo)
    assert plan.metadata["gitFacts"]["head"] == head
    assert plan.metadata["recordedCommits"]["work"][0]["reachable"] is True
    (git_repo / "after-plan.txt").write_text("change", encoding="utf-8")
    git(git_repo, "add", "after-plan.txt")
    git(git_repo, "commit", "--quiet", "-m", "after plan")
    with pytest.raises(PlanChangedError, match="Git|changed after planning"):
        apply_plan(plan)


def test_migration_downgrades_terminal_entry_with_unreachable_recorded_commit(
    git_repo: Path,
) -> None:
    _legacy(
        git_repo,
        "- Work-Key: `work`\n"
        "- 상태: `verified-complete`\n"
        + "- 현재 HEAD: `" + "b" * 40 + "`\n",
    )

    plan = build_migration_plan(git_repo)

    assert plan.metadata["recordedCommits"]["work"][0]["reachable"] is False
    assert plan.metadata["classifications"]["work"] == "ambiguous"
    assert plan.metadata["requiresUserReview"] == ("work",)
    assert plan.mutations == ()


def test_recorded_commit_extraction_requires_explicit_context_and_hash_shape(
    git_repo: Path,
) -> None:
    head = git(git_repo, "rev-parse", "HEAD")
    _legacy(
        git_repo,
        "- Work-Key: `work`\n"
        "- 상태: `verified-complete`\n"
        f"- Git 상태: 20260831 / feedback / HEAD `{head}`\n"
        "- 메모리 정본: `feedback_idea_mcp_keep.md` (`6a83541e14b5`)\n",
    )

    plan = build_migration_plan(git_repo)

    assert plan.metadata["recordedCommits"]["work"] == (
        {"commit": head, "reachable": True},
    )


def test_recorded_commit_extraction_supports_multiple_hashes_on_labeled_line(
    git_repo: Path,
) -> None:
    first = git(git_repo, "rev-parse", "HEAD")
    (git_repo / "README.md").write_text("next\n", encoding="utf-8")
    git(git_repo, "add", "README.md")
    git(git_repo, "commit", "--quiet", "-m", "next")
    second = git(git_repo, "rev-parse", "HEAD")
    _legacy(
        git_repo,
        "- Work-Key: `work`\n"
        "- 상태: `verified-complete`\n"
        f"- commits: {first} {second}\n",
    )

    plan = build_migration_plan(git_repo)

    assert plan.metadata["recordedCommits"]["work"] == (
        {"commit": first, "reachable": True},
        {"commit": second, "reachable": True},
    )


def test_recorded_commit_extraction_supports_korean_commit_list_label(
    git_repo: Path,
) -> None:
    first = git(git_repo, "rev-parse", "HEAD")
    (git_repo / "README.md").write_text("next\n", encoding="utf-8")
    git(git_repo, "add", "README.md")
    git(git_repo, "commit", "--quiet", "-m", "next")
    second = git(git_repo, "rev-parse", "HEAD")
    _legacy(
        git_repo,
        "- Work-Key: `work`\n"
        "- 상태: `verified-complete`\n"
        f"- 커밋 {first}, {second}\n",
    )

    plan = build_migration_plan(git_repo)

    assert plan.metadata["recordedCommits"]["work"] == (
        {"commit": first, "reachable": True},
        {"commit": second, "reachable": True},
    )


def test_recorded_commit_extraction_ignores_checksum_on_git_status_line(
    git_repo: Path,
) -> None:
    _legacy(
        git_repo,
        "- Work-Key: `work`\n"
        "- 상태: `verified-complete`\n"
        "- Git 상태: clean; file sha deadbeef1\n",
    )

    plan = build_migration_plan(git_repo)

    assert plan.metadata["recordedCommits"]["work"] == ()


def test_recorded_commit_extraction_only_takes_hashes_bound_to_commit_labels(
    git_repo: Path,
) -> None:
    first = git(git_repo, "rev-parse", "HEAD")
    (git_repo / "README.md").write_text("next\n", encoding="utf-8")
    git(git_repo, "add", "README.md")
    git(git_repo, "commit", "--quiet", "-m", "next")
    second = git(git_repo, "rev-parse", "HEAD")
    _legacy(
        git_repo,
        "- Work-Key: `work`\n"
        "- 상태: `verified-complete`\n"
        f"- Git 상태: clean; file sha deadbeef1; HEAD `{first}` cafe1234\n"
        f"- 커밋: `{second}`; artifact sha cafe1234\n",
    )

    plan = build_migration_plan(git_repo)

    assert plan.metadata["recordedCommits"]["work"] == (
        {"commit": first, "reachable": True},
        {"commit": second, "reachable": True},
    )


def test_legacy_ledger_only_key_participates_in_duplicate_and_transition_guards(
    git_repo: Path,
) -> None:
    (git_repo / "AGENT_WORK_LEDGER.md").write_text(
        "- Work-Key: `ledger-only`\n", encoding="utf-8", newline="\n"
    )
    handoff = git_repo / ".agent-coordination" / "handoffs" / "ledger-only.md"
    handoff.parent.mkdir(parents=True)
    handoff.write_text("reserved", encoding="utf-8")

    assert detect_duplicate_keys(git_repo) == ("ledger-only",)
    with pytest.raises(ConflictError, match="legacy and P2S"):
        build_migration_plan(git_repo)
    handoff.unlink()
    with pytest.raises(ConflictError, match="legacy Work-Key"):
        ensure_new_key_allowed(git_repo, "ledger-only", "transition")


def test_real_legacy_ledger_table_rows_participate_in_all_key_guards(
    git_repo: Path,
) -> None:
    (git_repo / "AGENT_WORK_LEDGER.md").write_text(
        "# Agent Work Ledger\n\n"
        "| Work-Key | 상태 | 마지막 확인 | 근거 | 메모리 정본 | 비고 |\n"
        "|---|---|---|---|---|---|\n"
        "| `table-only` | `verified-partial` | 2026-09-01 | evidence | none | pending |\n",
        encoding="utf-8",
        newline="\n",
    )
    handoff = git_repo / ".agent-coordination" / "handoffs" / "table-only.md"
    handoff.parent.mkdir(parents=True)
    handoff.write_text("reserved", encoding="utf-8")

    assert detect_duplicate_keys(git_repo) == ("table-only",)
    handoff.unlink()
    with pytest.raises(ConflictError, match="legacy Work-Key"):
        ensure_new_key_allowed(git_repo, "table-only", "transition")


def test_legacy_ledger_table_rejects_malformed_key_and_oversized_row(
    tmp_path: Path,
) -> None:
    ledger = tmp_path / "AGENT_WORK_LEDGER.md"
    ledger.write_text(
        "| Work-Key | 상태 | 근거 |\n"
        "|---|---|---|\n"
        "| `../escape` | `verified-complete` | evidence |\n",
        encoding="utf-8",
        newline="\n",
    )
    with pytest.raises(ConfigError, match="Work-Key"):
        detect_duplicate_keys(tmp_path)

    ledger.write_text(
        "| `safe-key` | `verified-complete` | " + "x" * (16 * 1024) + " |\n",
        encoding="utf-8",
        newline="\n",
    )
    with pytest.raises(ConfigError, match="line|large|bounded"):
        detect_duplicate_keys(tmp_path)


def test_legacy_ledger_table_unknown_state_cannot_bypass_duplicate_guard(
    tmp_path: Path,
) -> None:
    (tmp_path / "AGENT_WORK_LEDGER.md").write_text(
        "| Work-Key | 상태 | 근거 |\n"
        "|---|---|---|\n"
        "| `future-state-key` | `verified-review` | evidence |\n",
        encoding="utf-8",
        newline="\n",
    )
    handoff = tmp_path / ".agent-coordination" / "handoffs" / "future-state-key.md"
    handoff.parent.mkdir(parents=True)
    handoff.write_text("reserved", encoding="utf-8")

    assert detect_duplicate_keys(tmp_path) == ("future-state-key",)


def test_math_play_style_ledger_only_rows_are_classified_and_migrated(
    git_repo: Path,
) -> None:
    terminal_row = (
        "| `ledger-done` | `accepted-no-change` | 2026-08-31 | no change | memory | kept |"
    )
    partial_row = (
        "| `ledger-pending` | `verified-partial` | 2026-08-31 | device E2E | none | pending |"
    )
    (git_repo / "AGENT_WORK_LEDGER.md").write_text(
        "| Work-Key | 상태 | 마지막 확인 | 근거 | 메모리 정본 | 비고 |\n"
        "|---|---|---|---|---|---|\n"
        + terminal_row
        + "\n"
        + partial_row
        + "\n",
        encoding="utf-8",
        newline="\n",
    )

    assert classify_legacy_entries(git_repo) == {
        "ledger-done": "terminal",
        "ledger-pending": "active",
    }
    plan = build_migration_plan(git_repo)
    assert plan.metadata["classifications"] == {
        "ledger-done": "terminal",
        "ledger-pending": "active",
    }
    assert plan.metadata["requiresUserReview"] == ("ledger-pending",)
    assert [item.relative_path for item in plan.mutations] == [
        ".agent-coordination/archive/legacy/ledger-done.md"
    ]
    assert terminal_row in plan.mutations[0].after_text
    assert "AGENT_WORK_LEDGER.md" in plan.mutations[0].after_text


def test_log_explicit_latest_state_wins_and_missing_state_falls_back_to_ledger(
    tmp_path: Path,
) -> None:
    _legacy(
        tmp_path,
        "- Work-Key: `explicit`\n- 상태: `verified-partial`\n"
        "- Work-Key: `fallback`\n- 설명만 있음\n",
    )
    (tmp_path / "AGENT_WORK_LEDGER.md").write_text(
        "| Work-Key | 상태 | 근거 |\n"
        "|---|---|---|\n"
        "| `explicit` | `verified-complete` | stale |\n"
        "| `fallback` | `reported` | pending |\n",
        encoding="utf-8",
        newline="\n",
    )

    assert classify_legacy_entries(tmp_path) == {
        "explicit": "active",
        "fallback": "active",
    }


def test_conflicting_or_unknown_ledger_states_are_ambiguous(tmp_path: Path) -> None:
    (tmp_path / "AGENT_WORK_LEDGER.md").write_text(
        "| Work-Key | 상태 | 근거 |\n"
        "|---|---|---|\n"
        "| `conflict` | `verified-complete` | first |\n"
        "| `conflict` | `superseded` | second |\n"
        "| `unknown` | `verified-review` | future |\n",
        encoding="utf-8",
        newline="\n",
    )

    assert classify_legacy_entries(tmp_path) == {
        "conflict": "ambiguous",
        "unknown": "ambiguous",
    }


@pytest.mark.parametrize("source", ["log", "ledger"])
def test_p2s_active_still_rejects_reusing_any_legacy_key(
    tmp_path: Path, source: str
) -> None:
    if source == "log":
        _legacy(tmp_path, "- Work-Key: `old-key`\n- 상태: `verified-complete`\n")
    else:
        (tmp_path / "AGENT_WORK_LEDGER.md").write_text(
            "| Work-Key | 상태 | 근거 |\n"
            "|---|---|---|\n"
            "| `old-key` | `verified-complete` | done |\n",
            encoding="utf-8",
            newline="\n",
        )

    with pytest.raises(ConflictError, match="legacy Work-Key"):
        ensure_new_key_allowed(tmp_path, "old-key", "p2s-active")


def test_duplicate_sets_include_every_legacy_and_p2s_store(tmp_path: Path) -> None:
    keys = ("handoff", "archive", "p2s-ledger", "active", "claim", "legacy-ledger")
    _legacy(
        tmp_path,
        "".join(f"- Work-Key: `{key}`\n" for key in keys[:-1]),
    )
    (tmp_path / "AGENT_WORK_LEDGER.md").write_text(
        "- Work-Key: `legacy-ledger`\n", encoding="utf-8"
    )
    handoffs = tmp_path / ".agent-coordination" / "handoffs"
    handoffs.mkdir(parents=True)
    for key in ("handoff", "legacy-ledger"):
        (handoffs / f"{key}.md").write_text("placeholder", encoding="utf-8")
    _archive(tmp_path, key="archive")
    coordination = tmp_path / ".agent-coordination"
    (coordination / "ledger.md").write_text(
        "# P2S Coordination Ledger\n\n| Timestamp | Event | Details |\n"
        "| --- | --- | --- |\n"
        "| t | finalized | Work-Key=p2s-ledger; generation=0; result=complete; "
        "archive=.agent-coordination/archive/2026-09/p2s-ledger.md; evidence="
        + "a" * 64
        + " |\n",
        encoding="utf-8",
        newline="\n",
    )
    service = ClaimService(tmp_path, case_insensitive=False)
    service.claim(
        ClaimRequest(
            "claim",
            "codex",
            ("src/claim",),
            "claim fixture",
            "a" * 40,
            "2026-09-01T00:00:00Z",
            "2026-09-01T02:00:00Z",
        )
    )
    ActiveIndexStore(tmp_path, case_insensitive=False).append(
        {
            "workKey": "active",
            "lifecycleState": "active",
            "verificationResult": "unverified",
            "owner": "codex",
            "scope": ["src/active"],
            "baseHead": "a" * 40,
            "claimedAt": "2026-09-01T00:00:00Z",
            "expiresAt": "2026-09-01T02:00:00Z",
            "updatedAt": "2026-09-01T00:00:00Z",
            "summary": "active fixture",
            "itemCounts": {"total": 0, "terminal": 0},
        }
    )

    assert detect_duplicate_keys(tmp_path) == tuple(sorted(keys))
    assert p2s_keys(tmp_path) >= set(keys)


def test_reopen_without_ledger_selects_only_a_provable_latest_generation(
    tmp_path: Path,
) -> None:
    original = _archive(tmp_path, month="2026-08")
    newer = _archive(tmp_path, month="2026-09")
    metadata, body = _frontmatter(newer)
    metadata["reopenHistory"] = [
        {
            "reason": "first regression",
            "reopenedAt": "2026-09-01T01:00:00Z",
            "archive": original.relative_to(tmp_path).as_posix(),
        }
    ]
    newer = newer.rename(newer.with_name("work.r1.md"))
    newer.write_text(
        "---\n" + json.dumps(metadata, sort_keys=True) + "\n---\n" + body,
        encoding="utf-8",
        newline="\n",
    )

    handoff = reopen(tmp_path, "work", "second regression")

    reopened, _ = _frontmatter(handoff)
    assert [event["reason"] for event in reopened["reopenHistory"]] == [
        "first regression",
        "second regression",
    ]
    assert reopened["reopenHistory"][-1]["archive"] == newer.relative_to(
        tmp_path
    ).as_posix()


def test_detach_plan_removes_only_managed_markers_and_preserves_records(
    tmp_path: Path,
) -> None:
    agents = tmp_path / "AGENTS.md"
    agents.write_text(
        "before\n\n"
        f"{START_MARKER}\nmanaged\n{END_MARKER}\n\n"
        "after\n",
        encoding="utf-8",
        newline="\n",
    )
    claude = tmp_path / "CLAUDE.md"
    claude.write_text("untouched\n", encoding="utf-8")
    log, log_before = _legacy(tmp_path, "- Work-Key: `history`\n")
    records = tmp_path / ".agent-coordination" / "handoffs" / "kept.md"
    records.parent.mkdir(parents=True)
    records.write_text("kept", encoding="utf-8")

    plan = build_detach_plan(tmp_path)
    assert [item.relative_path for item in plan.mutations] == ["AGENTS.md"]
    assert agents.read_text(encoding="utf-8") == (
        "before\n\n" f"{START_MARKER}\nmanaged\n{END_MARKER}\n\n" "after\n"
    )

    apply_plan(plan)
    assert agents.read_text(encoding="utf-8") == "before\n\n\nafter\n"
    assert claude.read_text(encoding="utf-8") == "untouched\n"
    assert records.read_text(encoding="utf-8") == "kept"
    assert log.read_bytes() == log_before


def test_remove_marker_rejects_malformed_or_inline_markers() -> None:
    with pytest.raises(ValueError, match="malformed|duplicate"):
        remove_marker(f"prefix {START_MARKER}\nbody\n{END_MARKER}\n")
    with pytest.raises(ValueError, match="malformed|duplicate"):
        remove_marker(f"{START_MARKER}\none\n{END_MARKER}\n{START_MARKER}\ntwo\n{END_MARKER}\n")


@pytest.mark.parametrize(
    ("document", "expected"),
    [
        (
            f"before\n\n{START_MARKER}\nmanaged\n{END_MARKER}\n\n\nafter\n",
            "before\n\n\n\nafter\n",
        ),
        (
            f"before\r\n\r\n{START_MARKER}\r\nmanaged\r\n{END_MARKER}\r\n\r\nafter\r\n",
            "before\r\n\r\n\r\nafter\r\n",
        ),
        (f"before\n{START_MARKER}\nmanaged\n{END_MARKER}", "before\n"),
        (f"{START_MARKER}\nmanaged\n{END_MARKER}\nafter", "after"),
    ],
)
def test_remove_marker_preserves_every_character_outside_marker_block(
    document: str, expected: str
) -> None:
    assert remove_marker(document) == expected


def test_reopen_preserves_archive_and_history_and_is_idempotent(
    git_repo: Path,
) -> None:
    head = git(git_repo, "rev-parse", "HEAD")
    archive = _archive(git_repo, head=head)
    archive_before = archive.read_bytes()

    handoff = reopen(git_repo, "work", "regression observed")
    again = reopen(git_repo, "work", "regression observed")

    assert again == handoff
    assert archive.read_bytes() == archive_before
    metadata, body = _frontmatter(handoff)
    assert metadata["lifecycle"] == "active"
    assert metadata["verificationResult"] == "partial"
    assert metadata["reopenHistory"][-1]["reason"] == "regression observed"
    assert body == "# Original handoff\n\nOriginal detail.\n"
    assert consume(git_repo, "work").metadata["reopenHistory"] == metadata["reopenHistory"]
    active = ActiveIndexStore(git_repo, case_insensitive=False).load()
    assert [(item["workKey"], item["lifecycleState"]) for item in active] == [
        ("work", "active")
    ]


def test_reopened_work_can_finalize_again_without_mutating_old_archive(
    git_repo: Path,
) -> None:
    coordination = git_repo / ".agent-coordination"
    coordination.mkdir()
    (coordination / "config.json").write_text(
        json.dumps(default_config()), encoding="utf-8"
    )
    report = git_repo / "report.json"
    report.write_text(
        json.dumps(
            {
                "lifecycleState": "handoff-pending",
                "summary": "finish twice",
                "items": [
                    {
                        "id": "ITEM-1",
                        "summary": "verify",
                        "required": True,
                        "verification": "unverified",
                    }
                ],
                "tests": [],
                "risks": [],
                "documentImpact": [],
                "memoryCandidate": False,
                "memoryReasons": [],
                "verificationProfile": "targeted-change",
            }
        ),
        encoding="utf-8",
    )
    create_handoff(git_repo, "work", report)
    evidence = coordination / "runtime" / "evidence.json"
    evidence.parent.mkdir(exist_ok=True)
    evidence.write_text(
        json.dumps({"items": {"ITEM-1": "complete"}, "tests": []}),
        encoding="utf-8",
    )
    finalize(git_repo, "work", "complete", "not-required", evidence, None)
    old_archive = next((coordination / "archive").rglob("work.md"))
    old_bytes = old_archive.read_bytes()

    reopen(git_repo, "work", "regression observed")
    assert consume(git_repo, "work").snapshot_matches is True
    finalize(git_repo, "work", "complete", "not-required", evidence, None)
    finalize(git_repo, "work", "complete", "not-required", evidence, None)

    assert old_archive.read_bytes() == old_bytes
    newer = list((coordination / "archive").rglob("work.r1.md"))
    assert len(newer) == 1
    metadata, _ = _frontmatter(newer[0])
    assert metadata["reopenHistory"][-1]["reason"] == "regression observed"
    ledger = (coordination / "ledger.md").read_text(encoding="utf-8")
    assert ledger.count("Work-Key=work;") == 1
    assert "archive=" + newer[0].relative_to(git_repo).as_posix() in ledger

    first_reopen_bytes = newer[0].read_bytes()
    reopen(git_repo, "work", "second regression")
    finalize(git_repo, "work", "complete", "not-required", evidence, None)
    second = list((coordination / "archive").rglob("work.r2.md"))
    assert len(second) == 1
    assert newer[0].read_bytes() == first_reopen_bytes
    second_metadata, _ = _frontmatter(second[0])
    assert [event["reason"] for event in second_metadata["reopenHistory"]] == [
        "regression observed",
        "second regression",
    ]
    assert (coordination / "ledger.md").read_text(encoding="utf-8").count(
        "Work-Key=work;"
    ) == 1


def test_reopen_can_be_refreshed_with_fresh_report_snapshot_then_refinalized(
    git_repo: Path,
) -> None:
    coordination = git_repo / ".agent-coordination"
    coordination.mkdir()
    (coordination / "config.json").write_text(
        json.dumps(default_config()), encoding="utf-8"
    )
    report = git_repo / "report.json"
    payload = {
        "lifecycleState": "handoff-pending",
        "summary": "first cycle",
        "items": [
            {
                "id": "ITEM-1",
                "summary": "verify",
                "required": True,
                "verification": "unverified",
            }
        ],
        "tests": [],
        "risks": [],
        "documentImpact": [],
        "memoryCandidate": False,
        "memoryReasons": [],
        "verificationProfile": "targeted-change",
    }
    report.write_text(json.dumps(payload), encoding="utf-8")
    create_handoff(git_repo, "work", report)
    evidence = coordination / "runtime" / "evidence.json"
    evidence.parent.mkdir(exist_ok=True)
    evidence.write_text(
        json.dumps({"items": {"ITEM-1": "complete"}, "tests": []}),
        encoding="utf-8",
    )
    finalize(git_repo, "work", "complete", "not-required", evidence, None)
    old_archive = next((coordination / "archive").rglob("work.md"))
    old_bytes = old_archive.read_bytes()
    reopen(git_repo, "work", "regression")
    reopened, _ = _frontmatter(coordination / "handoffs" / "work.md")

    (git_repo / "README.md").write_text("changed after reopen\n", encoding="utf-8")
    payload["summary"] = "fresh verification"
    report.write_text(json.dumps(payload), encoding="utf-8")
    refreshed = create_handoff(git_repo, "work", report)

    metadata, _ = _frontmatter(refreshed)
    assert metadata["lifecycle"] == "handoff-pending"
    assert metadata["verificationResult"] == "unverified"
    assert metadata["snapshot"] != reopened["snapshot"]
    assert metadata["reopenHistory"] == reopened["reopenHistory"]
    active = ActiveIndexStore(git_repo, case_insensitive=False).load()
    assert active[0]["lifecycleState"] == "handoff-pending"

    prior_refresh = refreshed.read_bytes()
    retried = create_handoff(git_repo, "work", report)
    assert retried == refreshed
    assert retried.read_bytes() == prior_refresh

    assert consume(git_repo, "work").snapshot_matches is True
    finalize(git_repo, "work", "complete", "not-required", evidence, None)
    assert old_archive.read_bytes() == old_bytes
    assert len(list((coordination / "archive").rglob("work.r1.md"))) == 1


def test_create_handoff_still_rejects_active_record_without_valid_reopen_history(
    git_repo: Path,
) -> None:
    head = git(git_repo, "rev-parse", "HEAD")
    archive = _archive(git_repo, head=head)
    reopen(git_repo, "work", "regression")
    handoff = git_repo / ".agent-coordination" / "handoffs" / "work.md"
    metadata, body = _frontmatter(handoff)
    metadata.pop("reopenHistory")
    handoff.write_text(
        "---\n" + json.dumps(metadata) + "\n---\n" + body,
        encoding="utf-8",
        newline="\n",
    )
    report = git_repo / "report.json"
    report.write_text(
        json.dumps(
            {
                "lifecycleState": "handoff-pending",
                "summary": "must reject",
                "items": [{"id": "I", "summary": "i", "required": True, "verification": "unverified"}],
                "tests": [], "risks": [], "documentImpact": [],
                "memoryCandidate": False, "memoryReasons": [],
                "verificationProfile": "targeted-change",
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ConflictError, match="replaceable|reopen"):
        create_handoff(git_repo, "work", report)
    assert archive.exists()


def test_reopen_refresh_failure_restores_exact_prior_handoff_bytes(
    git_repo: Path,
) -> None:
    head = git(git_repo, "rev-parse", "HEAD")
    _archive(git_repo, head=head)
    handoff = reopen(git_repo, "work", "regression")
    metadata, body = _frontmatter(handoff)
    handoff.write_text(
        "---\n" + json.dumps(metadata, separators=(",", ":")) + "\n---\n" + body,
        encoding="utf-8",
        newline="\n",
    )
    prior = handoff.read_bytes()
    ActiveIndexStore(git_repo, case_insensitive=False).replace([])
    report = git_repo / "report.json"
    report.write_text(
        json.dumps(
            {
                "lifecycleState": "handoff-pending",
                "summary": "fresh report",
                "items": [
                    {
                        "id": "I",
                        "summary": "i",
                        "required": True,
                        "verification": "unverified",
                    }
                ],
                "tests": [],
                "risks": [],
                "documentImpact": [],
                "memoryCandidate": False,
                "memoryReasons": [],
                "verificationProfile": "targeted-change",
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ConflictError, match="active index"):
        create_handoff(git_repo, "work", report)

    assert handoff.read_bytes() == prior


def test_reopen_refinalize_recovers_archive_before_ledger_window(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    coordination = git_repo / ".agent-coordination"
    coordination.mkdir()
    (coordination / "config.json").write_text(
        json.dumps(default_config()), encoding="utf-8"
    )
    report = git_repo / "report.json"
    report.write_text(
        json.dumps(
            {
                "lifecycleState": "handoff-pending",
                "summary": "recover generation",
                "items": [{"id": "I", "summary": "i", "required": True, "verification": "unverified"}],
                "tests": [], "risks": [], "documentImpact": [],
                "memoryCandidate": False, "memoryReasons": [],
                "verificationProfile": "targeted-change",
            }
        ), encoding="utf-8"
    )
    create_handoff(git_repo, "work", report)
    evidence = coordination / "runtime" / "evidence.json"
    evidence.parent.mkdir(exist_ok=True)
    evidence.write_text(json.dumps({"items": {"I": "complete"}, "tests": []}), encoding="utf-8")
    finalize(git_repo, "work", "complete", "not-required", evidence, None)
    reopen(git_repo, "work", "regression")
    original_write = finalize_module.atomic_write_text
    failed = False

    def fail_ledger_once(path: Path, *args: object, **kwargs: object) -> None:
        nonlocal failed
        if Path(path).name == "ledger.md" and not failed:
            failed = True
            raise OSError("injected ledger failure")
        original_write(path, *args, **kwargs)

    monkeypatch.setattr(finalize_module, "atomic_write_text", fail_ledger_once)
    with pytest.raises(ConfigError, match="ledger"):
        finalize(git_repo, "work", "complete", "not-required", evidence, None)
    assert list((coordination / "archive").rglob("work.r1.md"))

    finalize(git_repo, "work", "complete", "not-required", evidence, None)
    ledger = (coordination / "ledger.md").read_text(encoding="utf-8")
    assert ledger.count("Work-Key=work;") == 1
    assert "work.r1.md" in ledger


def test_reopen_rejects_ambiguous_archive_and_existing_unrelated_handoff(
    tmp_path: Path,
) -> None:
    _archive(tmp_path, month="2026-08")
    _archive(tmp_path, month="2026-09")
    with pytest.raises(ConflictError, match="one|multiple|ambiguous"):
        reopen(tmp_path, "work", "reason")

    other = tmp_path / "other"
    _archive(other)
    target = other / ".agent-coordination" / "handoffs" / "work.md"
    target.parent.mkdir(parents=True)
    target.write_text("unrelated", encoding="utf-8")
    with pytest.raises(ConflictError, match="handoff|concurrent"):
        reopen(other, "work", "reason")


def test_reopen_rejects_malformed_archive_and_unsafe_work_key(tmp_path: Path) -> None:
    archive = _archive(tmp_path)
    archive.write_text("---\n{not-json}\n---\nbody", encoding="utf-8")
    with pytest.raises((ConfigError, ConflictError), match="archive|JSON|frontmatter"):
        reopen(tmp_path, "work", "reason")
    with pytest.raises(ConfigError, match="Work-Key"):
        reopen(tmp_path, "../escape", "reason")


def test_reopen_rejects_invalid_or_excessive_history(tmp_path: Path) -> None:
    archive = _archive(tmp_path)
    metadata, body = _frontmatter(archive)
    metadata["reopenHistory"] = [
        {"reason": "old", "reopenedAt": "not-a-time", "archive": "../escape.md"}
    ]
    archive.write_text(
        "---\n" + json.dumps(metadata) + "\n---\n" + body,
        encoding="utf-8",
    )
    with pytest.raises((ConfigError, ConflictError), match="history|archive"):
        reopen(tmp_path, "work", "reason")


def test_reopen_rejects_duplicate_json_keys_in_existing_handoff(tmp_path: Path) -> None:
    _archive(tmp_path)
    handoff = reopen(tmp_path, "work", "reason")
    text = handoff.read_text(encoding="utf-8")
    handoff.write_text(
        text.replace('"workKey": "work",', '"workKey": "work",\n  "workKey": "work",', 1),
        encoding="utf-8",
    )
    with pytest.raises((ConfigError, ConflictError), match="handoff|JSON|metadata"):
        reopen(tmp_path, "work", "reason")


def test_linked_legacy_source_and_detach_document_are_rejected(tmp_path: Path) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("- Work-Key: `outside`\n", encoding="utf-8")
    linked = tmp_path / "AGENT_WORK_LOG.md"
    try:
        linked.symlink_to(outside)
    except OSError:
        pytest.skip("symlink creation is unavailable")
    with pytest.raises(ConfigError, match="linked|safe"):
        legacy_keys(tmp_path)

    linked.unlink()
    linked.symlink_to(outside)
    linked.rename(tmp_path / "AGENTS.md")
    with pytest.raises(ConfigError, match="linked|safe"):
        build_detach_plan(tmp_path)


def test_broken_legacy_symlink_is_not_treated_as_missing(tmp_path: Path) -> None:
    linked = tmp_path / "AGENT_WORK_LOG.md"
    try:
        linked.symlink_to(tmp_path / "missing-target.md")
    except OSError:
        pytest.skip("symlink creation is unavailable")
    with pytest.raises(ConfigError, match="linked|safe"):
        legacy_keys(tmp_path)


def test_broken_p2s_ledger_symlink_is_not_treated_as_missing_on_reopen(
    tmp_path: Path,
) -> None:
    _archive(tmp_path)
    ledger = tmp_path / ".agent-coordination" / "ledger.md"
    try:
        ledger.symlink_to(tmp_path / "missing-ledger.md")
    except OSError:
        pytest.skip("symlink creation is unavailable")

    with pytest.raises(ConfigError, match="linked|ledger"):
        reopen(tmp_path, "work", "reason")
