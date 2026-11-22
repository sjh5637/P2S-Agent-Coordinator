import json
from pathlib import Path

import pytest

from conftest import git
from p2s_coord.config import default_config
from p2s_coord.context_service import build_context
from p2s_coord.errors import ConfigError, GitError


NOW = "2026-09-01T00:00:00Z"


def active_record(number: int, *, work_key: str | None = None, scope: list[str] | None = None, summary: str | None = None) -> dict[str, object]:
    return {
        "workKey": work_key or f"WK-{number}", "lifecycleState": "active",
        "verificationResult": "unverified", "owner": f"agent-{number}",
        "scope": scope or [f"src/{number}.py"], "baseHead": "abc123",
        "claimedAt": NOW, "updatedAt": NOW,
        "expiresAt": "2026-09-01T01:00:00Z",
        "summary": summary or f"work {number}",
        "itemCounts": {"total": number, "terminal": 0},
    }


def write_active(repo: Path, records: list[dict[str, object]]) -> Path:
    path = repo / ".agent-coordination" / "runtime" / "active.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"records": records}), encoding="utf-8")
    return path


def decoded_context(repo: Path, config: dict[str, object], **kwargs: object) -> str:
    payload = build_context(repo, config, **kwargs)
    assert isinstance(payload, bytes)
    return payload.decode("utf-8")


def test_context_lists_root_instructions_without_reading_their_bodies(git_repo: Path) -> None:
    config = default_config()
    config["rootInstructionPaths"] = ["AGENTS.md", "docs/팀.md"]
    (git_repo / "AGENTS.md").write_text("ROOT-BODY-SECRET", encoding="utf-8")
    (git_repo / "docs").mkdir()
    (git_repo / "docs" / "팀.md").write_text("OTHER-SECRET", encoding="utf-8")

    text = decoded_context(git_repo, config)
    assert "READ ALWAYS\n- AGENTS.md\n- docs/팀.md" in text
    assert "ROOT-BODY-SECRET" not in text
    assert "OTHER-SECRET" not in text
    assert "\nHEAD\n" in text
    assert "\nGIT STATUS\n" in text
    assert "\nACTIVE WORK\n" in text


def test_context_is_utf8_bounded_deterministic_and_marks_multibyte_truncation(git_repo: Path) -> None:
    config = default_config()
    config["rootInstructionPaths"] = [f"docs/{'가' * 5000}.md"]
    (git_repo / "README.md").write_text("dirty\n", encoding="utf-8")
    write_active(
        git_repo,
        [active_record(7, work_key="WK-required", scope=["src/required.py"])],
    )
    head = git(git_repo, "rev-parse", "HEAD")

    first = build_context(git_repo, config)
    second = build_context(git_repo, config)
    assert first == second
    assert len(first) <= 8192
    text = first.decode("utf-8")
    assert "...[TRUNCATED]" in text
    assert "READ ALWAYS\n" in text
    assert f"HEAD\n{head}" in text
    assert "GIT STATUS\n-  M README.md" in text
    assert "ACTIVE WORK\n- WK-required | active | owner: agent-7" in text


def test_context_reports_dirty_status_and_caps_it_at_forty(git_repo: Path) -> None:
    for number in range(45):
        (git_repo / f"dirty-{number:02}.txt").write_text("x", encoding="utf-8")

    text = decoded_context(git_repo, default_config())
    status = text.split("GIT STATUS\n", 1)[1].split("\nACTIVE WORK", 1)[0]
    assert len([line for line in status.splitlines() if line.startswith("- ")]) == 40
    assert "dirty-00.txt" in status


def test_context_caps_active_work_and_summary_and_never_shows_owner_tokens(git_repo: Path) -> None:
    summary = "가" * 120
    write_active(git_repo, [active_record(number, summary=summary) for number in range(20)])
    private = git_repo / ".agent-coordination" / "runtime" / "claims" / "private.json"
    private.parent.mkdir(parents=True)
    private.write_text('{"ownerToken":"NEVER-LEAK"}', encoding="utf-8")

    text = decoded_context(git_repo, default_config())
    active = text.split("ACTIVE WORK\n", 1)[1]
    assert len([line for line in active.splitlines() if line.startswith("- WK-")]) == 20
    assert "...[TRUNCATED]" in active
    assert "NEVER-LEAK" not in text


def test_context_filters_active_records_by_normalized_case_aware_scope(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_active(git_repo, [
        active_record(1, scope=["src/feature"]),
        active_record(2, scope=["docs/guide.md"]),
    ])
    monkeypatch.setattr("p2s_coord.context_service._default_case_insensitive", lambda: True)

    text = decoded_context(git_repo, default_config(), paths=[r"SRC\FEATURE\file.py"])
    assert "WK-1" in text
    assert "WK-2" not in text


@pytest.mark.parametrize("work_key", ["../escape", "a/b", r"a\\b", ".", "..", "", "key with space"])
def test_context_rejects_unsafe_work_keys(git_repo: Path, work_key: str) -> None:
    with pytest.raises(ConfigError, match="Work-Key"):
        build_context(git_repo, default_config(), work_key=work_key)


def test_context_filters_exact_work_key_and_reads_only_its_handoff(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_active(git_repo, [active_record(1, work_key="WK-1"), active_record(2, work_key="WK-10")])
    handoffs = git_repo / ".agent-coordination" / "handoffs"
    handoffs.mkdir(parents=True)
    selected = handoffs / "WK-1.md"
    selected.write_text("selected " + "눈" * 3000, encoding="utf-8")
    unrelated = handoffs / "WK-10.md"
    unrelated.write_text("UNRELATED-HANDOFF-SECRET", encoding="utf-8")
    original = Path.open
    reads: list[Path] = []

    def monitored(path: Path, *args: object, **kwargs: object):
        reads.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", monitored)
    text = decoded_context(git_repo, default_config(), work_key="WK-1")
    active = text.split("ACTIVE WORK\n", 1)[1].split("\n\nHANDOFF", 1)[0]
    assert "WK-1" in active
    assert "WK-10" not in active
    assert "selected" in text
    assert "UNRELATED-HANDOFF-SECRET" not in text
    assert ".agent-coordination/handoffs/WK-10.md" not in text
    assert selected in reads
    assert unrelated not in reads
    handoff_text = text.split("HANDOFF WK-1\n", 1)[1]
    assert len(handoff_text.encode("utf-8")) <= 2048


def test_plain_context_does_not_read_forbidden_coordination_or_instruction_files(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = default_config()
    config["rootInstructionPaths"] = ["AGENTS.md"]
    active_path = write_active(git_repo, [active_record(1)])
    forbidden = [
        git_repo / "AGENTS.md",
        git_repo / "AGENT_WORK_LOG.md",
        git_repo / ".agent-coordination" / "handoffs" / "other.md",
        git_repo / ".agent-coordination" / "archive" / "old.md",
        git_repo / ".agent-coordination" / "runtime" / "claims" / "private.json",
    ]
    for path in forbidden:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("FORBIDDEN-SECRET", encoding="utf-8")
    original = Path.open

    def guarded(path: Path, *args: object, **kwargs: object):
        if path in forbidden:
            raise AssertionError(f"forbidden read: {path}")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded)
    text = decoded_context(git_repo, config)
    assert "FORBIDDEN-SECRET" not in text
    assert "AGENT_WORK_LOG.md" not in text
    assert ".agent-coordination/handoffs/other.md" not in text
    assert ".agent-coordination/archive/old.md" not in text
    assert ".agent-coordination/runtime/claims/private.json" not in text
    assert active_path.exists()


def test_context_missing_handoff_is_okay_and_git_failure_is_controlled(git_repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    assert "HANDOFF WK-missing" not in decoded_context(
        git_repo, default_config(), work_key="WK-missing"
    )
    non_repo = tmp_path_factory.mktemp("not-a-repository")
    with pytest.raises(GitError, match="Unable to read Git facts"):
        build_context(non_repo, default_config())


def test_context_keeps_public_status_after_more_than_forty_private_files(
    git_repo: Path,
) -> None:
    claims = git_repo / ".agent-coordination" / "runtime" / "claims"
    claims.mkdir(parents=True)
    for number in range(45):
        (claims / f"private-{number:02}.json").write_text("secret", encoding="utf-8")
    (git_repo / "public-visible.txt").write_text("public", encoding="utf-8")

    text = decoded_context(git_repo, default_config())
    status = text.split("GIT STATUS\n", 1)[1].split("\n\nACTIVE WORK", 1)[0]
    assert status != "- clean"
    assert "public-visible.txt" in status
    assert ".agent-coordination/runtime/" not in status


def test_context_case_insensitive_private_status_does_not_consume_public_cap(
    git_repo: Path,
) -> None:
    claims = git_repo / ".Agent-Coordination" / "Runtime" / "Claims"
    claims.mkdir(parents=True)
    for number in range(45):
        (claims / f"private-{number:02}.json").write_text("secret", encoding="utf-8")
    for relative in (
        ".Agent-Coordination/Handoffs/WK-private.md",
        ".Agent-Coordination/Archive/WK-old.md",
        "agent_work_log.md",
    ):
        path = git_repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("secret", encoding="utf-8")
    public_name = "public odd 눈 file.txt"
    (git_repo / public_name).write_text("public", encoding="utf-8")

    text = decoded_context(git_repo, default_config())
    status = text.split("GIT STATUS\n", 1)[1].split("\n\nACTIVE WORK", 1)[0]

    assert status != "- clean"
    assert public_name in status
    assert "Agent-Coordination" not in status
    assert "agent_work_log.md" not in status


@pytest.mark.parametrize("linked_parent", [False, True])
def test_context_rejects_handoff_symlink_or_linked_parent_escape(
    git_repo: Path,
    tmp_path_factory: pytest.TempPathFactory,
    linked_parent: bool,
) -> None:
    external = tmp_path_factory.mktemp("external-handoff")
    secret = external / "WK-link.md"
    secret.write_text("EXTERNAL-HANDOFF-SECRET", encoding="utf-8")
    coordination = git_repo / ".agent-coordination"
    coordination.mkdir()
    if linked_parent:
        link = coordination / "handoffs"
        target = external
    else:
        handoffs = coordination / "handoffs"
        handoffs.mkdir()
        link = handoffs / "WK-link.md"
        target = secret
    try:
        link.symlink_to(target, target_is_directory=linked_parent)
    except (NotImplementedError, OSError) as error:
        pytest.skip(f"symlinks unavailable on this host: {error}")

    with pytest.raises(ConfigError, match="unsafe handoff"):
        build_context(git_repo, default_config(), work_key="WK-link")


def test_context_budgets_large_public_status_and_active_items_without_error(
    git_repo: Path,
) -> None:
    long_names: list[str] = []
    for number in range(40):
        name = f"{number:02}-" + "p" * 227 + ".txt"
        (git_repo / name).write_text("public", encoding="utf-8")
        long_names.append(name)
    records = []
    for number in range(20):
        record = active_record(
            number,
            scope=[f"src/{number}.py"],
            summary="요약" * 60,
        )
        record["owner"] = "소" * 300
        records.append(record)
    write_active(git_repo, records)
    head = git(git_repo, "rev-parse", "HEAD")

    first = build_context(git_repo, default_config())
    second = build_context(git_repo, default_config())

    assert first == second
    assert len(first) <= 8192
    text = first.decode("utf-8")
    assert "READ ALWAYS\n" in text
    assert f"HEAD\n{head}" in text
    assert "GIT STATUS\n" in text
    assert "ACTIVE WORK\n" in text
    status = text.split("GIT STATUS\n", 1)[1].split("\n\nACTIVE WORK", 1)[0]
    shown = [line for line in status.splitlines() if line.startswith("- ?? ")]
    assert 0 < len(shown) < 40
    assert f"...[{40 - len(shown)} GIT STATUS ITEMS OMITTED]" in status
    active = text.split("ACTIVE WORK\n", 1)[1]
    for number in range(20):
        assert f"WK-{number}" in active
    assert active.count("|active|") == 20
    assert "...[TRUNCATED]" in active


def test_context_truncates_multibyte_status_item_without_breaking_utf8(
    git_repo: Path,
) -> None:
    long_name = "눈" * 200 + ".txt"
    (git_repo / long_name).write_text("public", encoding="utf-8")

    payload = build_context(git_repo, default_config())
    text = payload.decode("utf-8")
    status = text.split("GIT STATUS\n", 1)[1].split("\n\nACTIVE WORK", 1)[0]

    assert len(payload) <= 8192
    assert long_name not in status
    assert "...[TRUNCATED]" in status


def test_active_field_byte_cap_keeps_exact_boundary_and_marks_overflow(
    git_repo: Path,
) -> None:
    exact_owner = "가" * 10 + "ab"
    over_owner = "가" * 11
    records = [active_record(0), active_record(1)]
    records[0]["owner"] = exact_owner
    records[1]["owner"] = over_owner
    for number in range(2, 20):
        records.append(active_record(number))
        records[-1]["owner"] = "소" * 300
    write_active(git_repo, records)

    active = decoded_context(git_repo, default_config()).split("ACTIVE WORK\n", 1)[1]
    exact_line = next(line for line in active.splitlines() if line.startswith("- WK-0|"))
    over_line = next(line for line in active.splitlines() if line.startswith("- WK-1|"))

    assert exact_owner in exact_line
    assert "...[TRUNCATED]" not in exact_line
    assert over_owner not in over_line
    assert "...[TRUNCATED]" in over_line


def test_context_caps_large_display_keys_with_distinguishable_fingerprints(
    git_repo: Path,
) -> None:
    records = []
    for number in range(20):
        record = active_record(
            number,
            work_key=f"WK-{number}-" + "키" * 300,
        )
        record["owner"] = "소" * 300
        records.append(record)
    write_active(git_repo, records)

    active = decoded_context(git_repo, default_config()).split("ACTIVE WORK\n", 1)[1]
    lines = [line for line in active.splitlines() if line.startswith("- WK-")]

    assert len(lines) == 20
    assert len(set(lines)) == 20
    for number in range(20):
        line = next(line for line in lines if line.startswith(f"- WK-{number}-"))
        assert "...[TRUNCATED:" in line
        assert "|active|" in line


def test_selected_maximum_safe_work_key_is_rendered_exactly(git_repo: Path) -> None:
    work_key = "K" * 128
    write_active(git_repo, [active_record(1, work_key=work_key)])

    active = decoded_context(
        git_repo, default_config(), work_key=work_key
    ).split("ACTIVE WORK\n", 1)[1]

    assert f"- {work_key} | active |" in active
    assert "TRUNCATED:" not in active
