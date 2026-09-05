import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import git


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
