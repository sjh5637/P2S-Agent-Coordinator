import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import git
from p2s_coord.config import load_config
from p2s_coord.context_service import build_context
from p2s_coord.handoff_service import create_handoff


ROOT = Path(__file__).parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "math_play_adopt"


def cli_ok(repo: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "p2s_coord", "--repo", str(repo), *arguments], cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8")


def cli_json(repo: Path, *arguments: str) -> dict[str, object]:
    return json.loads(cli_ok(repo, *arguments).stdout)


@pytest.fixture
def adopted_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "math_play"
    shutil.copytree(FIXTURE, repo)
    (repo / "lib").mkdir()
    (repo / "lib" / "a.py").write_text("VALUE = 1\n", encoding="utf-8")
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.email", "p2s@example.invalid")
    git(repo, "config", "user.name", "P2S Test")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "fixture")
    return repo


def configured_adopted_repo(repo: Path) -> Path:
    plan = cli_json(repo, "setup", "--mode", "adopt")
    cli_ok(repo, "setup", "--mode", "adopt", "--apply", str(plan["planId"]))
    config_path = repo / ".agent-coordination" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["documentRoutes"] = [
        {
            "changeType": "documentation",
            "pathGlobs": ["lib/**"],
            "read": [f"development_guidelines/priority-{priority}.md"],
            "verificationProfile": "repository-policy",
            "priority": priority,
            "updateWhen": f"priority {priority} guidance changes",
        }
        for priority in (10, 40, 20, 30)
    ]
    config_path.write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    now = "2026-09-01T00:00:00Z"
    head = git(repo, "rev-parse", "HEAD")
    records = [
        {
            "workKey": f"active-{number:02}",
            "lifecycleState": "active",
            "verificationResult": "unverified",
            "owner": "codex",
            "scope": [f"lib/active-{number:02}.py"],
            "baseHead": head,
            "claimedAt": now,
            "updatedAt": now,
            "expiresAt": "2026-09-01T02:00:00Z",
            "summary": f"{number:02}" + "s" * 118,
            "itemCounts": {"total": 0, "terminal": 0},
        }
        for number in range(20)
    ]
    active = repo / ".agent-coordination" / "runtime" / "active.json"
    active.parent.mkdir(parents=True, exist_ok=True)
    active.write_text(json.dumps({"records": records}), encoding="utf-8")
    return config_path


def test_adopt_claim_handoff_consume_and_archive(adopted_repo: Path) -> None:
    plan = cli_json(adopted_repo, "setup", "--mode", "adopt")
    assert plan["mode"] == "adopt" and plan["legacyState"] == "transition"
    cli_ok(adopted_repo, "setup", "--mode", "adopt", "--apply", str(plan["planId"]))
    token = cli_json(adopted_repo, "claim", "--work-key", "new-work", "--agent", "codex", "--path", "lib/a.py", "--summary", "new work")["ownerToken"]
    report = adopted_repo / "report.json"
    report.write_text(json.dumps({"lifecycleState": "handoff-pending", "summary": "new work", "items": [{"id": "implementation", "summary": "implement", "required": True, "verification": "unverified"}], "tests": [], "risks": [], "documentImpact": [], "memoryCandidate": False, "memoryReasons": [], "verificationProfile": "read-only"}), encoding="utf-8")
    cli_json(adopted_repo, "handoff", "--work-key", "new-work", "--report", str(report), "--token", str(token))
    assert cli_json(adopted_repo, "consume", "--work-key", "new-work")["snapshotMatches"] is True
    evidence = adopted_repo.parent / "evidence.json"
    evidence.write_text(json.dumps({"items": {"implementation": "complete"}, "tests": []}), encoding="utf-8")
    cli_ok(adopted_repo, "finalize", "--work-key", "new-work", "--verification", "complete", "--memory-disposition", "not-required", "--evidence-file", str(evidence))
    assert list((adopted_repo / ".agent-coordination" / "archive").rglob("new-work.md"))
    assert json.loads((adopted_repo / ".agent-coordination" / "runtime" / "active.json").read_text(encoding="utf-8"))["records"] == []
    assert "legacy-pending" in (adopted_repo / "AGENT_WORK_LOG.md").read_text(encoding="utf-8")
    assert "new-work" not in (adopted_repo / "AGENT_WORK_LOG.md").read_text(encoding="utf-8")


def test_context_is_bounded_and_runtime_is_ignored(adopted_repo: Path) -> None:
    plan = cli_json(adopted_repo, "setup", "--mode", "adopt")
    cli_ok(adopted_repo, "setup", "--mode", "adopt", "--apply", str(plan["planId"]))
    context = cli_ok(adopted_repo, "context", "--path", "lib/a.py").stdout
    assert len(context.encode("utf-8")) <= 8192
    assert "AGENT_WORK_LOG.md" not in context
    assert subprocess.run(["git", "-C", str(adopted_repo), "check-ignore", ".agent-coordination/runtime/active.json"]).returncode == 0


def test_context_and_docs_route_enforce_e2e_read_and_output_budgets(
    adopted_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_path = configured_adopted_repo(adopted_repo)
    coordination = adopted_repo / ".agent-coordination"
    archive = coordination / "archive" / "2026-08" / "old.md"
    unrelated = coordination / "handoffs" / "UNRELATED.md"
    for path, content in (
        (archive, "ARCHIVE-SECRET"),
        (unrelated, "UNRELATED-HANDOFF-SECRET"),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    dirty = adopted_repo / "dirty"
    dirty.mkdir()
    for number in range(40):
        (dirty / (f"{number:02}-" + "x" * 180 + ".txt")).write_text(
            "dirty", encoding="utf-8"
        )
    selected_report = adopted_repo / "selected-report.json"
    selected_report.write_text(
        json.dumps(
            {
                "lifecycleState": "handoff-pending",
                "summary": "SELECTED-HANDOFF-EVIDENCE\n" + "detail " * 1500,
                "items": [
                    {
                        "id": "selected-context",
                        "summary": "retain selected handoff evidence",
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
    selected = create_handoff(adopted_repo, "SELECTED", selected_report)
    assert selected == coordination / "handoffs" / "SELECTED.md"
    assert selected.stat().st_size > 8192

    opened: list[str] = []
    original_open = Path.open
    repository_root = adopted_repo.resolve()

    def tracking_open(path: Path, *args: object, **kwargs: object):
        mode = str(args[0] if args else kwargs.get("mode", "r"))
        if "r" in mode:
            try:
                opened.append(path.resolve().relative_to(repository_root).as_posix())
            except ValueError:
                pass
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", tracking_open)
    unfiltered_payload = build_context(adopted_repo, load_config(config_path))
    unfiltered_text = unfiltered_payload.decode("utf-8")
    opened.clear()
    payload = build_context(adopted_repo, load_config(config_path), [], "SELECTED")
    text = payload.decode("utf-8")

    assert len(unfiltered_payload) <= 8192
    assert len(payload) <= 8192
    assert "HANDOFF SELECTED\n...[TRUNCATED]" in text
    active_section = unfiltered_text.split("ACTIVE WORK\n", 1)[1]
    active_lines = [
        line for line in active_section.splitlines() if line.startswith("- active-")
    ]
    assert len(active_lines) == 20
    assert all(len(line.rsplit(" | ", 1)[-1]) <= 120 for line in active_lines)
    assert all(not path.startswith(".agent-coordination/archive/") for path in opened)
    assert "AGENT_WORK_LOG.md" not in opened
    assert all("UNRELATED" not in path for path in opened)
    assert opened.count(".agent-coordination/handoffs/SELECTED.md") == 1

    routed = cli_json(
        adopted_repo,
        "docs-route",
        "--change-type",
        "documentation",
        "--intent",
        "update library guidance",
        "--path",
        "lib/a.py",
    )
    assert routed["readAlways"] == ["AGENTS.md", "CLAUDE.md"]
    assert routed["readNow"] == [
        "development_guidelines/priority-40.md",
        "development_guidelines/priority-30.md",
        "development_guidelines/priority-20.md",
    ]
    assert len(routed["readNow"]) <= 3
