from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from p2s_coord.cli import build_parser
import p2s_coord.handoff_service as handoff_module
from p2s_coord.handoff_service import create_handoff_with_lifecycle


ROOT = Path(__file__).parents[1]


@pytest.mark.parametrize(
    ("arguments", "command"),
    [
        (["setup", "--mode", "adopt"], "setup"),
        (["configure", "--selection", "selection.json"], "configure"),
        (["context", "--path", "lib/a.py"], "context"),
        (["claim", "--work-key", "a", "--agent", "codex", "--path", "lib/a.py", "--summary", "a"], "claim"),
        (["renew", "--work-key", "a", "--token", "secret"], "renew"),
        (["release", "--work-key", "a", "--token", "secret"], "release"),
        (["takeover", "--work-key", "a", "--agent", "claude", "--reason", "stale"], "takeover"),
        (["docs-route", "--change-type", "ui", "--intent", "card"], "docs-route"),
        (["handoff", "--work-key", "a", "--report", "report.json", "--token", "secret"], "handoff"),
        (["consume", "--work-key", "a"], "consume"),
        (["finalize", "--work-key", "a", "--verification", "complete", "--memory-disposition", "not-required", "--evidence-file", "evidence.json"], "finalize"),
        (["reopen", "--work-key", "a", "--reason", "follow-up"], "reopen"),
        (["doctor"], "doctor"),
        (["selftest"], "selftest"),
        (["migrate-legacy"], "migrate-legacy"),
        (["detach"], "detach"),
        (["version"], "version"),
    ],
)
def test_public_commands_parse(arguments: list[str], command: str) -> None:
    namespace = build_parser().parse_args(arguments)
    assert namespace.command == command


def test_docs_route_rejects_unknown_change_type_at_parse_time() -> None:
    with pytest.raises(SystemExit) as raised:
        build_parser().parse_args(
            ["docs-route", "--change-type", "code", "--intent", "change"]
        )
    assert raised.value.code == 2


def _cli(repo: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    source = str(ROOT / "src")
    environment["PYTHONPATH"] = source + os.pathsep + environment.get("PYTHONPATH", "")
    return subprocess.run(
        [sys.executable, "-m", "p2s_coord", "--repo", str(repo), *arguments],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
    )


def _public_snapshot(repo: Path) -> dict[str, bytes]:
    return {
        path.relative_to(repo).as_posix(): path.read_bytes()
        for path in repo.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(repo).parts
    }


def _setup(repo: Path, mode: str = "new") -> None:
    planned = _cli(repo, "setup", "--mode", mode)
    assert planned.returncode == 0, planned.stderr
    plan_id = json.loads(planned.stdout)["planId"]
    applied = _cli(repo, "setup", "--mode", mode, "--apply", plan_id)
    assert applied.returncode == 0, applied.stderr


def _report(repo: Path, lifecycle: str = "handoff-pending") -> Path:
    path = repo / "report.json"
    path.write_text(
        json.dumps(
            {
                "lifecycleState": lifecycle,
                "summary": "CLI handoff",
                "items": [
                    {
                        "id": "ITEM-1",
                        "summary": "Exercise CLI workflow",
                        "required": True,
                        "verification": "unverified",
                    }
                ],
                "tests": [],
                "risks": [],
                "documentImpact": [],
                "memoryCandidate": False,
                "memoryReasons": [],
                "verificationProfile": "read-only",
            }
        ),
        encoding="utf-8",
    )
    return path


def test_setup_plan_is_read_only_until_matching_plan_is_applied(git_repo: Path) -> None:
    before = _public_snapshot(git_repo)

    planned = _cli(git_repo, "setup", "--mode", "new")

    assert planned.returncode == 0
    assert _public_snapshot(git_repo) == before
    payload = json.loads(planned.stdout)
    assert payload["planId"]
    assert payload["mutations"]

    applied = _cli(
        git_repo,
        "setup",
        "--mode",
        "new",
        "--apply",
        payload["planId"],
    )
    assert applied.returncode == 0
    assert json.loads(applied.stdout) == {"applied": payload["planId"]}
    assert (git_repo / ".agent-coordination" / "config.json").is_file()


def test_stale_setup_plan_is_rejected_without_overwriting_new_state(git_repo: Path) -> None:
    planned = _cli(git_repo, "setup", "--mode", "new")
    plan_id = json.loads(planned.stdout)["planId"]
    instructions = git_repo / "CLAUDE.md"
    instructions.write_text("new user instructions\n", encoding="utf-8")

    completed = _cli(
        git_repo, "setup", "--mode", "new", "--apply", plan_id
    )

    assert completed.returncode == 1
    assert instructions.read_text(encoding="utf-8") == "new user instructions\n"
    assert not (git_repo / ".agent-coordination").exists()


def test_configure_plan_requires_matching_apply_and_reports_readiness(git_repo: Path) -> None:
    _setup(git_repo)
    selection = git_repo / "selection.json"
    selection.write_text(
        json.dumps(
            {
                "rootInstructionPaths": ["CLAUDE.md"],
                "documentRoutes": [],
                "verificationProfiles": {
                    "targeted-change": {"requiredCommands": ["npm run lint"]}
                },
                "documentRoutesReviewed": True,
            }
        ),
        encoding="utf-8",
    )
    config = git_repo / ".agent-coordination/config.json"
    before = config.read_bytes()

    planned = _cli(git_repo, "configure", "--selection", str(selection))

    assert planned.returncode == 0, planned.stderr
    payload = json.loads(planned.stdout)
    assert payload["readinessBefore"] == "baseline"
    assert payload["readinessAfter"] == "ready"
    assert config.read_bytes() == before
    applied = _cli(
        git_repo, "configure", "--selection", str(selection), "--apply", payload["planId"]
    )
    assert applied.returncode == 0, applied.stderr
    setup = json.loads(_cli(git_repo, "doctor", "--setup", "--json").stdout)
    assert setup["config"]["readiness"] == "ready"
    assert setup["warnings"] == []


def test_migrate_and_detach_plan_modes_are_read_only(git_repo: Path) -> None:
    _setup(git_repo)
    before = _public_snapshot(git_repo)

    migration = _cli(git_repo, "migrate-legacy")
    detach = _cli(git_repo, "detach")

    assert migration.returncode == 0, migration.stderr
    assert detach.returncode == 0, detach.stderr
    assert json.loads(migration.stdout)["planId"]
    assert json.loads(detach.stdout)["planId"]
    assert _public_snapshot(git_repo) == before


def test_detach_apply_requires_current_plan_id_and_preserves_records(
    git_repo: Path,
) -> None:
    _setup(git_repo)
    planned = _cli(git_repo, "detach")
    plan_id = json.loads(planned.stdout)["planId"]

    stale = _cli(git_repo, "detach", "--apply", "0" * 64)
    assert stale.returncode == 1
    assert "plan-id" in stale.stderr

    applied = _cli(git_repo, "detach", "--apply", plan_id)
    assert applied.returncode == 0, applied.stderr
    assert (git_repo / ".agent-coordination/ledger.md").is_file()
    assert "P2S-AGENT-COORDINATOR:START" not in (
        git_repo / "AGENTS.md"
    ).read_text(encoding="utf-8")


def test_migrate_apply_requires_the_reviewed_plan_id(git_repo: Path) -> None:
    log = git_repo / "AGENT_WORK_LOG.md"
    log.write_text(
        "- Work-Key: `done`\n- 상태: verified-complete\n",
        encoding="utf-8",
    )
    (git_repo / "AGENT_WORK_LEDGER.md").write_text(
        "- Work-Key: `done`\n", encoding="utf-8"
    )
    planned = _cli(git_repo, "migrate-legacy")
    assert planned.returncode == 0, planned.stderr
    plan_id = json.loads(planned.stdout)["planId"]

    rejected = _cli(git_repo, "migrate-legacy", "--apply", "f" * 64)
    assert rejected.returncode == 1
    assert not (
        git_repo / ".agent-coordination/archive/legacy/done.md"
    ).exists()

    applied = _cli(git_repo, "migrate-legacy", "--apply", plan_id)
    assert applied.returncode == 0, applied.stderr
    assert (
        git_repo / ".agent-coordination/archive/legacy/done.md"
    ).is_file()


def test_context_emits_the_service_bytes_without_repr_or_extra_newline(git_repo: Path) -> None:
    _setup(git_repo)
    completed = _cli(git_repo, "context", "--path", "README.md")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.startswith("READ ALWAYS\n")
    assert not completed.stdout.startswith("b''")


def test_output_contract_separates_human_and_machine_commands(git_repo: Path) -> None:
    _setup(git_repo)

    context = _cli(git_repo, "context", "--path", "README.md")
    assert context.returncode == 0, context.stderr
    assert "READ ALWAYS" in context.stdout
    with pytest.raises(json.JSONDecodeError):
        json.loads(context.stdout)

    claimed = _cli(
        git_repo,
        "claim",
        "--work-key",
        "OUTPUT-CONTRACT",
        "--agent",
        "codex",
        "--path",
        "src/output.py",
        "--summary",
        "Verify output contract",
    )
    assert claimed.returncode == 0, claimed.stderr
    assert set(json.loads(claimed.stdout)) == {"ownerToken", "workKey"}

    version = _cli(git_repo, "version")
    assert version.returncode == 0, version.stderr
    assert version.stdout == "1.0.2\n"


def test_wrong_owner_token_is_not_echoed_and_returns_conflict(git_repo: Path) -> None:
    _setup(git_repo)
    claimed = _cli(
        git_repo,
        "claim",
        "--work-key",
        "TOKEN-SAFE",
        "--agent",
        "codex",
        "--path",
        "src/safe.py",
        "--summary",
        "safe",
    )
    assert claimed.returncode == 0, claimed.stderr
    secret = "USER-SUPPLIED-TOP-SECRET"

    completed = _cli(
        git_repo, "renew", "--work-key", "TOKEN-SAFE", "--token", secret
    )

    assert completed.returncode == 1
    assert secret not in completed.stdout
    assert secret not in completed.stderr
    assert "owner token" in completed.stderr


def test_claim_overlap_reports_actionable_public_facts_without_token(
    git_repo: Path,
) -> None:
    _setup(git_repo)
    first = _cli(
        git_repo,
        "claim",
        "--work-key",
        "FIRST",
        "--agent",
        "codex",
        "--path",
        "src/common",
        "--summary",
        "first",
    )
    token = json.loads(first.stdout)["ownerToken"]

    conflict = _cli(
        git_repo,
        "claim",
        "--work-key",
        "SECOND",
        "--agent",
        "claude",
        "--path",
        "src/common/child.py",
        "--summary",
        "second",
    )

    assert conflict.returncode == 1
    for fact in (
        "FIRST",
        "codex",
        "src/common",
        "src/common/child.py",
        "expiresAt",
    ):
        assert fact in conflict.stderr
    assert token not in conflict.stdout + conflict.stderr


def test_representative_claim_handoff_consume_workflow(git_repo: Path) -> None:
    _setup(git_repo)
    claimed = _cli(
        git_repo,
        "claim",
        "--work-key",
        "CLI-WORK",
        "--agent",
        "codex",
        "--path",
        "src/feature.py",
        "--summary",
        "Implement feature",
    )
    private = json.loads(claimed.stdout)
    assert set(private) == {"ownerToken", "workKey"}
    token = private["ownerToken"]

    renewed = _cli(
        git_repo, "renew", "--work-key", "CLI-WORK", "--token", token
    )
    assert renewed.returncode == 0, renewed.stderr
    assert "ownerToken" not in renewed.stdout

    routed = _cli(
        git_repo,
        "docs-route",
        "--change-type",
        "ui",
        "--intent",
        "feature card",
        "--path",
        "src/feature.py",
    )
    assert routed.returncode == 0, routed.stderr
    assert json.loads(routed.stdout)["verificationProfile"] == "read-only"

    handed_off = _cli(
        git_repo,
        "handoff",
        "--work-key",
        "CLI-WORK",
        "--report",
        str(_report(git_repo)),
        "--token",
        token,
    )
    assert handed_off.returncode == 0, handed_off.stderr
    assert json.loads(handed_off.stdout)["claimReleased"] is True
    assert token not in handed_off.stdout + handed_off.stderr

    consumed = _cli(git_repo, "consume", "--work-key", "CLI-WORK")
    assert consumed.returncode == 0, consumed.stderr
    consumption = json.loads(consumed.stdout)
    assert consumption["metadata"]["workKey"] == "CLI-WORK"
    assert consumption["snapshotMatches"] is True
    assert consumption["headMatches"] is True


def test_takeover_rotates_token_and_release_emits_no_private_token(
    git_repo: Path,
) -> None:
    _setup(git_repo)
    claimed = _cli(
        git_repo,
        "claim",
        "--work-key",
        "TAKEOVER",
        "--agent",
        "codex",
        "--path",
        "src/takeover.py",
        "--summary",
        "Takeover flow",
    )
    old_token = json.loads(claimed.stdout)["ownerToken"]

    taken = _cli(
        git_repo,
        "takeover",
        "--work-key",
        "TAKEOVER",
        "--agent",
        "claude",
        "--reason",
        "owner unavailable",
    )
    taken_payload = json.loads(taken.stdout)
    new_token = taken_payload["ownerToken"]
    assert set(taken_payload) == {"ownerToken", "workKey"}
    assert new_token != old_token

    released = _cli(
        git_repo,
        "release",
        "--work-key",
        "TAKEOVER",
        "--token",
        new_token,
    )
    assert released.returncode == 0, released.stderr
    assert json.loads(released.stdout) == {"released": True, "workKey": "TAKEOVER"}
    assert new_token not in released.stdout + released.stderr


@pytest.mark.parametrize("lifecycle", ["blocked", "paused"])
def test_keep_claim_uses_once_validated_report_lifecycle(
    git_repo: Path, lifecycle: str
) -> None:
    _setup(git_repo)
    claimed = _cli(
        git_repo,
        "claim",
        "--work-key",
        "RETAINED",
        "--agent",
        "codex",
        "--path",
        "src/retained.py",
        "--summary",
        "Retained work",
    )
    token = json.loads(claimed.stdout)["ownerToken"]

    completed = _cli(
        git_repo,
        "handoff",
        "--work-key",
        "RETAINED",
        "--report",
        str(_report(git_repo, lifecycle)),
        "--token",
        token,
        "--keep-claim",
    )

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["claimReleased"] is False
    active = json.loads(
        (git_repo / ".agent-coordination/runtime/active.json").read_text(
            encoding="utf-8"
        )
    )
    assert active["records"][0]["lifecycleState"] == lifecycle
    consumed = _cli(git_repo, "consume", "--work-key", "RETAINED")
    assert consumed.returncode == 0, consumed.stderr
    assert json.loads(consumed.stdout)["metadata"]["lifecycle"] == lifecycle


def test_keep_claim_requires_a_claim_and_token(git_repo: Path) -> None:
    _setup(git_repo)
    completed = _cli(
        git_repo,
        "handoff",
        "--work-key",
        "NO-CLAIM",
        "--report",
        str(_report(git_repo, "blocked")),
        "--keep-claim",
    )
    assert completed.returncode == 1
    assert "keep-claim" in completed.stderr


def test_keep_claim_report_is_bounded_and_parsed_once(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = _report(git_repo, "blocked")
    calls = 0
    original = handoff_module._read_report

    def counting_read(path: Path) -> dict[str, object]:
        nonlocal calls
        calls += 1
        return original(path)

    monkeypatch.setattr(handoff_module, "_read_report", counting_read)
    target, lifecycle = create_handoff_with_lifecycle(
        git_repo, "ONCE", report, keep_claim=True
    )

    assert calls == 1
    assert target.is_file()
    assert lifecycle == "blocked"


def test_finalize_then_reopen_commands_complete_a_generation(git_repo: Path) -> None:
    _setup(git_repo)
    report = _report(git_repo)
    handed_off = _cli(
        git_repo,
        "handoff",
        "--work-key",
        "FINAL",
        "--report",
        str(report),
    )
    assert handed_off.returncode == 0, handed_off.stderr
    evidence = git_repo / ".agent-coordination/runtime/evidence.json"
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text(
        json.dumps(
            {
                "items": {"ITEM-1": "complete"},
                "tests": [],
            }
        ),
        encoding="utf-8",
    )

    finalized = _cli(
        git_repo,
        "finalize",
        "--work-key",
        "FINAL",
        "--verification",
        "complete",
        "--memory-disposition",
        "not-required",
        "--evidence-file",
        str(evidence),
    )
    assert finalized.returncode == 0, finalized.stderr
    assert json.loads(finalized.stdout) == {
        "verification": "complete",
        "workKey": "FINAL",
    }

    reopened = _cli(
        git_repo,
        "reopen",
        "--work-key",
        "FINAL",
        "--reason",
        "follow-up required",
    )
    assert reopened.returncode == 0, reopened.stderr
    reopened_path = Path(json.loads(reopened.stdout)["path"])
    assert reopened_path.is_file()


def test_doctor_json_and_version_have_stable_machine_output(git_repo: Path) -> None:
    version = _cli(git_repo, "version")
    assert version.returncode == 0
    assert version.stdout == "1.0.2\n"

    doctor = _cli(git_repo, "doctor", "--json")
    assert doctor.returncode == 2
    assert isinstance(json.loads(doctor.stdout)["issues"], list)
    assert doctor.stderr == ""


def test_selftest_reports_read_only_project_and_install_checks(git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(git_repo)
    config_path = git_repo / ".agent-coordination/config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["readiness"] = {
        "documentRoutesReviewed": True,
        "verificationProfilesReviewed": ["read-only"],
    }
    config_path.write_text(json.dumps(config), encoding="utf-8")
    install = tmp_path / "install"
    runtime = install / "versions/1.0.2"
    runtime.mkdir(parents=True)
    (install / "current.json").write_text(json.dumps({"version": "1.0.2", "runtime": str(runtime)}), encoding="utf-8")
    plugin = tmp_path / "plugin/.codex-plugin"
    plugin.mkdir(parents=True)
    (plugin / "plugin.json").write_text(json.dumps({"name": "p2s-agent-coordination", "version": "1.0.2"}), encoding="utf-8")
    claude = tmp_path / "claude"
    codex = tmp_path / "codex"
    for root, names in ((claude, ("p2s-coordination-setup", "p2s-coordination-start", "p2s-coordination-docs-route", "p2s-coordination-handoff", "p2s-coordination-consume", "p2s-coordination-doctor")), (codex, ("p2s-coordination-setup", "p2s-coordination-start", "p2s-coordination-docs-route", "p2s-coordination-handoff", "p2s-coordination-doctor"))):
        for name in names:
            path = root / name / "SKILL.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("---\nname: test\n---\n", encoding="utf-8")
    monkeypatch.setenv("P2S_INSTALL_ROOT", str(install))
    monkeypatch.setenv("P2S_CODEX_PLUGIN_ROOT", str(tmp_path / "plugin"))
    monkeypatch.setenv("P2S_CLAUDE_SKILLS_ROOT", str(claude))
    monkeypatch.setenv("P2S_CODEX_SKILLS_ROOT", str(codex))

    completed = _cli(git_repo, "selftest", "--json")

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["ready"] is True
    assert all(check["status"] == "PASS" for check in payload["checks"])
    assert payload["mutated"] is False


def test_doctor_setup_reports_installed_component_compatibility(
    git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(git_repo)
    install = tmp_path / "install"
    runtime = install / "versions/1.0.2"
    runtime.mkdir(parents=True)
    (install / "current.json").write_text(
        json.dumps({"version": "1.0.2", "runtime": str(runtime)}),
        encoding="utf-8",
    )
    plugin = tmp_path / "codex-plugin"
    (plugin / ".codex-plugin").mkdir(parents=True)
    (plugin / ".codex-plugin/plugin.json").write_text(
        json.dumps({"name": "p2s-agent-coordination", "version": "1.0.2"}),
        encoding="utf-8",
    )
    claude = tmp_path / "claude-skills"
    skill_names = (
        "p2s-coordination-setup",
        "p2s-coordination-start",
        "p2s-coordination-docs-route",
        "p2s-coordination-handoff",
        "p2s-coordination-consume",
        "p2s-coordination-doctor",
    )
    for name in skill_names:
        path = claude / name / "SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text("---\nname: test\n---\n", encoding="utf-8")
    codex_skills = tmp_path / "codex-standalone-skills"
    codex_skill_names = (
        "p2s-coordination-setup",
        "p2s-coordination-start",
        "p2s-coordination-docs-route",
        "p2s-coordination-handoff",
        "p2s-coordination-doctor",
    )
    for name in codex_skill_names:
        path = codex_skills / name / "SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text("---\nname: test\n---\n", encoding="utf-8")
    monkeypatch.setenv("P2S_INSTALL_ROOT", str(install))
    monkeypatch.setenv("P2S_CODEX_PLUGIN_ROOT", str(plugin))
    monkeypatch.setenv("P2S_CLAUDE_SKILLS_ROOT", str(claude))
    monkeypatch.setenv("P2S_CODEX_SKILLS_ROOT", str(codex_skills))

    normal = json.loads(_cli(git_repo, "doctor", "--json").stdout)
    setup = _cli(git_repo, "doctor", "--setup", "--json")
    payload = json.loads(setup.stdout)

    assert setup.returncode == 0, setup.stderr
    assert set(normal) == {"issues"}
    assert payload["mode"] == "setup"
    assert payload["runtime"]["packageVersion"] == "1.0.2"
    assert payload["runtime"]["installedVersion"] == "1.0.2"
    assert payload["config"] == {
        "compatible": True,
        "coordinationVersion": "1.0.0",
        "readiness": "baseline",
        "schemaVersion": 1,
    }
    assert payload["codexPlugin"] == {
        "compatible": True,
        "present": True,
        "version": "1.0.2",
    }
    assert payload["claudeSkills"]["compatible"] is True
    assert payload["claudeSkills"]["missing"] == []
    assert payload["codexSkills"] == {"compatible": True, "missing": []}
    assert payload["issues"] == []
    assert payload["warnings"] == [{
        "code": "CONFIG_BASELINE",
        "message": "Project coordination is installed but document routes or verification profiles still need review.",
    }]

    (plugin / ".codex-plugin/plugin.json").unlink()
    incompatible = _cli(git_repo, "doctor", "--setup", "--json")
    assert incompatible.returncode == 2
    assert json.loads(incompatible.stdout)["codexPlugin"]["present"] is False

    (codex_skills / codex_skill_names[0] / "SKILL.md").unlink()
    missing_codex_skills = _cli(git_repo, "doctor", "--setup", "--json")
    missing_payload = json.loads(missing_codex_skills.stdout)
    assert missing_codex_skills.returncode == 2
    assert missing_payload["codexSkills"] == {
        "compatible": False,
        "missing": [codex_skill_names[0]],
    }
    assert any(issue["code"] == "CODEX_SKILLS_MISSING" for issue in missing_payload["issues"])

    (plugin / ".codex-plugin/plugin.json").write_text(
        json.dumps({"name": "p2s-agent-coordination", "version": "1.0.2"}),
        encoding="utf-8",
    )
    (install / "current.json").write_text(
        json.dumps({"version": "1.0.2", "runtime": str(tmp_path)}),
        encoding="utf-8",
    )
    invalid_runtime = _cli(git_repo, "doctor", "--setup", "--json")
    assert invalid_runtime.returncode == 2
    assert json.loads(invalid_runtime.stdout)["runtime"]["compatible"] is False
