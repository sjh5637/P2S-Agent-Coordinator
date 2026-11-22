import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from p2s_coord import __version__

ROOT = Path(__file__).parents[1]
E2E_FIXTURE = ROOT / "tests" / "fixtures" / "math_play_adopt"
PWSH = "pwsh"
WINDOWS_POWERSHELL = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
DELAYED_EXPANSION_ARGUMENTS = [
    ("hello!world",),
    ("left!right", "two ! marks ! stay", 'say "wow!" now'),
]


def run_ps(
    script: Path,
    *arguments: str,
    check: bool = True,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    raw = subprocess.run(
        [PWSH, "-NoProfile", "-File", str(script), *arguments],
        capture_output=True,
        cwd=cwd,
    )
    result = subprocess.CompletedProcess(raw.args, raw.returncode,
                                         raw.stdout.decode("utf-8", errors="replace"),
                                         raw.stderr.decode("utf-8", errors="replace"))
    if check:
        assert result.returncode == 0, result.stdout + result.stderr
    return result


@dataclass
class InstallRoots:
    install: Path
    claude: Path
    codex: Path
    codex_skills: Path

    def arguments(self) -> tuple[str, ...]:
        return ("-Scope", "CurrentUser", "-InstallRoot", str(self.install),
                "-ClaudeSkillsRoot", str(self.claude), "-CodexPluginRoot", str(self.codex),
                "-CodexSkillsRoot", str(self.codex_skills))


def roots(tmp_path: Path) -> InstallRoots:
    return InstallRoots(
        tmp_path / "p2s", tmp_path / "claude-skills", tmp_path / "codex-plugin",
        tmp_path / "codex-standalone-skills",
    )


def run_install(
    locations: InstallRoots,
    *arguments: str,
    source: Path = ROOT,
    check: bool = True,
    cwd: Path | None = None,
):
    return run_ps(
        source / "scripts" / "install.ps1",
        *locations.arguments(),
        *arguments,
        check=check,
        cwd=cwd,
    )


def run_uninstall(locations: InstallRoots, *arguments: str, check: bool = True):
    return run_ps(ROOT / "scripts" / "uninstall.ps1", *locations.arguments(), *arguments, check=check)


def make_directory_junction(link: Path, target: Path) -> None:
    result = subprocess.run(
        ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(target)],
        capture_output=True,
        text=True,
        encoding="mbcs",
        errors="replace",
    )
    if result.returncode != 0:
        pytest.skip(f"host cannot create a directory junction: {result.stderr}")


def copy_source_with_version(tmp_path: Path, version: str) -> Path:
    source = tmp_path / ("source-" + version)
    shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns(".git", ".worktrees", "__pycache__", ".pytest_cache"))
    project = source / "pyproject.toml"
    project.write_text(re.sub(r'(?m)^version = "[^"]+"', f'version = "{version}"', project.read_text()), encoding="utf-8")
    return source


def add_argv_capture_command(source: Path) -> None:
    cli = source / "src" / "p2s_coord" / "cli.py"
    text = cli.read_text(encoding="utf-8")
    signature = "def main(argv: list[str] | None = None) -> int:\n"
    capture = (
        signature
        + "    if argv and argv[0] == 'capture-argv':\n"
        + "        print(json.dumps(argv[1:]))\n"
        + "        return 0\n"
    )
    assert signature in text
    cli.write_text(text.replace(signature, capture, 1), encoding="utf-8")
    entry = source / "src" / "p2s_coord" / "__main__.py"
    text = entry.read_text(encoding="utf-8")
    text = text.replace("from p2s_coord.cli import main\n", "import sys\n\nfrom p2s_coord.cli import main\n")
    assert "main()" in text
    entry.write_text(text.replace("main()", "main(sys.argv[1:])"), encoding="utf-8")


def add_launcher_test_commands(source: Path) -> None:
    cli = source / "src" / "p2s_coord" / "cli.py"
    text = cli.read_text(encoding="utf-8")
    assert "import json\n" in text
    text = text.replace("import json\n", "import json\nimport os\n", 1)
    signature = "def main(argv: list[str] | None = None) -> int:\n"
    commands = (
        signature
        + "    if argv == ['exit-23']:\n"
        + "        return 23\n"
        + "    if argv == ['break-cleanup']:\n"
        + "        alias = Path(os.environ['TEMP']) / os.environ['P2S_PYTHON_ALIAS']\n"
        + "        alias.rmdir()\n"
        + "        alias.mkdir()\n"
        + "        (alias / 'sentinel').write_text('preserve', encoding='ascii')\n"
        + "        return 0\n"
    )
    assert signature in text
    cli.write_text(text.replace(signature, commands, 1), encoding="utf-8")


def snapshot_owned_install(locations: InstallRoots) -> dict[str, bytes]:
    return {f"{name}/{file.relative_to(path).as_posix()}": file.read_bytes()
            for name, path in (("install", locations.install), ("claude", locations.claude),
                               ("codex", locations.codex), ("codex-skills", locations.codex_skills))
            if path.exists() for file in path.rglob("*") if file.is_file()}


def leave_owned_plugin_orphan(locations: InstallRoots) -> None:
    shutil.rmtree(locations.install)
    shutil.rmtree(locations.claude)
    shutil.rmtree(locations.codex_skills)
    assert (locations.codex / ".p2s-owner.json").is_file()
    assert not locations.install.exists()
    assert not locations.claude.exists()
    assert not locations.codex_skills.exists()


def launcher_version(locations: InstallRoots) -> str:
    return subprocess.run([str(locations.install / "bin" / "p2s-coord.cmd"), "version"],
                          capture_output=True, text=True, encoding="mbcs", check=True).stdout


def run_launcher(
    locations: InstallRoots,
    *arguments: str,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(locations.install / "bin" / "p2s-coord.cmd"), *arguments],
                          capture_output=True, text=True, encoding="mbcs", errors="replace", cwd=cwd, env=env)


def initialized_adopt_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "adopt-project"
    shutil.copytree(E2E_FIXTURE, repo)
    (repo / "lib").mkdir()
    (repo / "lib" / "a.py").write_text("VALUE = 1\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", str(repo), "init", "-b", "main"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(repo), "config", "user.email", "p2s@example.invalid"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(repo), "config", "user.name", "P2S Test"],
        check=True,
    )
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-m", "fixture"],
        check=True,
        capture_output=True,
    )
    return repo


def run_cmd_script(
    script: Path,
    *arguments: str,
    code_page: int | None = None,
    delayed_expansion: bool = False,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    command = subprocess.list2cmdline([
        str(script),
        *arguments,
    ])
    if code_page is not None:
        command = f"chcp {code_page}>nul & {command}"
    cmd_arguments = ["cmd.exe", "/d"]
    if delayed_expansion:
        cmd_arguments.append("/v:on")
    cmd_arguments.extend(["/s", "/c"])
    cmd_prefix = subprocess.list2cmdline(cmd_arguments)
    return subprocess.run(
        f"{cmd_prefix} {command}",
        capture_output=True,
        text=True,
        encoding="mbcs",
        errors="replace",
        env=env,
    )


def run_launcher_cmd(
    locations: InstallRoots,
    *arguments: str,
    code_page: int | None = None,
    delayed_expansion: bool = False,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return run_cmd_script(
        locations.install / "bin" / "p2s-coord.cmd",
        *arguments,
        code_page=code_page,
        delayed_expansion=delayed_expansion,
        env=env,
    )


def run_launcher_helper(
    locations: InstallRoots,
    action: str,
    *,
    alias_name: str,
    temp: Path,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update(P2S_PYTHON_ALIAS=alias_name, TEMP=str(temp), TMP=str(temp))
    return subprocess.run(
        [
            str(WINDOWS_POWERSHELL),
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(locations.install / "bin" / "p2s-coord.ps1"),
            action,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )


@pytest.mark.parametrize("arguments", [
    ("one", "", "three"),
    ('say "hello"',),
    ("C:\\Program Files\\P2S Folder\\",),
    ("owner's \uC124\uCE58 & tools",),
])
def test_normal_cmd_harness_preserves_exact_argv(tmp_path: Path, arguments: tuple[str, ...]):
    capture = tmp_path / "capture.py"
    capture.write_text(
        "import json, sys\nprint(json.dumps(sys.argv[1:]))\n",
        encoding="ascii",
    )
    control = tmp_path / "control.cmd"
    control.write_text(
        f'@"{sys.executable}" "{capture}" %*\n',
        encoding="ascii",
    )

    result = run_cmd_script(control, *arguments, code_page=949)

    assert result.returncode == 0
    assert json.loads(result.stdout) == list(arguments)
    assert result.stderr == ""


@pytest.mark.parametrize("arguments", DELAYED_EXPANSION_ARGUMENTS)
def test_normal_cmd_control_preserves_bangs_with_delayed_expansion(
    tmp_path: Path,
    arguments: tuple[str, ...],
):
    capture = tmp_path / "capture.py"
    capture.write_text(
        "import json, sys\nprint(json.dumps(sys.argv[1:]))\n",
        encoding="ascii",
    )
    control = tmp_path / "control-delayed-expansion.cmd"
    control.write_text(
        "@setlocal DisableDelayedExpansion\n"
        f'@"{sys.executable}" "{capture}" %*\n',
        encoding="ascii",
    )

    result = run_cmd_script(
        control,
        *arguments,
        code_page=949,
        delayed_expansion=True,
    )

    assert result.returncode == 0
    assert json.loads(result.stdout) == list(arguments)
    assert result.stderr == ""


def test_install_update_launcher_and_uninstall_are_scoped(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    current = json.loads((locations.install / "current.json").read_text(encoding="utf-8"))
    assert current["version"] == "1.0.2"
    assert Path(current["runtime"]).is_relative_to(locations.install / "versions")
    assert (locations.claude / "p2s-coordination-consume" / "SKILL.md").exists()
    assert (locations.codex / ".codex-plugin" / "plugin.json").exists()
    assert "1.0.2" in launcher_version(locations)
    sentinel = tmp_path / "project-records.txt"
    sentinel.write_text("preserve", encoding="utf-8")
    run_uninstall(locations)
    assert not locations.install.exists()
    assert not locations.codex.exists()
    assert sentinel.read_text(encoding="utf-8") == "preserve"


def test_real_installed_launcher_runs_full_adopt_lifecycle_and_preserves_user_state(
    tmp_path: Path,
) -> None:
    locations = roots(tmp_path)
    repo = initialized_adopt_repo(tmp_path)
    launcher_temp = tmp_path / "launcher-temp"
    launcher_temp.mkdir()
    launcher_env = os.environ.copy()
    launcher_env.update(TEMP=str(launcher_temp), TMP=str(launcher_temp))
    legacy_log = (repo / "AGENT_WORK_LOG.md").read_bytes()
    legacy_ledger = (repo / "AGENT_WORK_LEDGER.md").read_bytes()
    user_project_file = repo / "user-notes.txt"
    user_project_file.write_text("preserve project content", encoding="utf-8")

    installed = run_install(locations, check=False)
    assert installed.returncode == 0, installed.stdout + installed.stderr
    version = run_launcher(locations, "version", cwd=repo, env=launcher_env)
    assert version.returncode == 0
    assert version.stdout == "1.0.2\n"
    assert version.stderr == ""

    planned = run_launcher(
        locations,
        "--repo",
        str(repo),
        "setup",
        "--mode",
        "adopt",
        cwd=repo,
        env=launcher_env,
    )
    assert planned.returncode == 0, planned.stderr
    plan = json.loads(planned.stdout)
    assert plan["mode"] == "adopt"
    assert plan["legacyState"] == "transition"
    applied = run_launcher(
        locations,
        "--repo",
        str(repo),
        "setup",
        "--mode",
        "adopt",
        "--apply",
        str(plan["planId"]),
        cwd=repo,
        env=launcher_env,
    )
    assert applied.returncode == 0, applied.stderr
    assert json.loads(applied.stdout) == {"applied": plan["planId"]}
    assert (repo / ".agent-coordination" / "config.json").is_file()

    claimed = run_launcher(
        locations,
        "--repo",
        str(repo),
        "claim",
        "--work-key",
        "installed-work",
        "--agent",
        "codex",
        "--path",
        "lib/a.py",
        "--summary",
        "installed lifecycle",
        cwd=repo,
        env=launcher_env,
    )
    assert claimed.returncode == 0, claimed.stderr
    assert claimed.stderr == ""
    claim = json.loads(claimed.stdout)
    token = claim["ownerToken"]
    assert isinstance(token, str)
    assert re.fullmatch(r"[0-9a-f]{48}", token)

    report = tmp_path / "handoff-report.json"
    report.write_text(
        json.dumps(
            {
                "lifecycleState": "handoff-pending",
                "summary": "installed lifecycle",
                "items": [
                    {
                        "id": "implementation",
                        "summary": "exercise installed launcher",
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
    handed_off = run_launcher(
        locations,
        "--repo",
        str(repo),
        "handoff",
        "--work-key",
        "installed-work",
        "--report",
        str(report),
        "--token",
        token,
        cwd=repo,
        env=launcher_env,
    )
    assert handed_off.returncode == 0, handed_off.stderr
    assert token not in handed_off.stdout + handed_off.stderr
    handoff_result = json.loads(handed_off.stdout)
    assert handoff_result["claimReleased"] is True
    handoff_path = Path(handoff_result["path"])
    assert handoff_path.is_file()
    assert list(launcher_temp.iterdir()) == []
    assert token not in handoff_path.read_text(encoding="utf-8", errors="replace")
    assert all(
        token not in path.read_text(encoding="utf-8", errors="replace")
        for root in (locations.install, repo)
        for path in root.rglob("*")
        if path.is_file()
    )

    consumed = run_launcher(
        locations,
        "--repo",
        str(repo),
        "consume",
        "--work-key",
        "installed-work",
        cwd=repo,
        env=launcher_env,
    )
    assert consumed.returncode == 0, consumed.stderr
    assert token not in consumed.stdout + consumed.stderr
    assert json.loads(consumed.stdout)["snapshotMatches"] is True

    evidence = tmp_path / "evidence.json"
    evidence.write_text(
        json.dumps({"items": {"implementation": "complete"}, "tests": []}),
        encoding="utf-8",
    )
    finalized = run_launcher(
        locations,
        "--repo",
        str(repo),
        "finalize",
        "--work-key",
        "installed-work",
        "--verification",
        "complete",
        "--memory-disposition",
        "not-required",
        "--evidence-file",
        str(evidence),
        cwd=repo,
        env=launcher_env,
    )
    assert finalized.returncode == 0, finalized.stderr
    assert token not in finalized.stdout + finalized.stderr
    assert not handoff_path.exists()
    archives = list(
        (repo / ".agent-coordination" / "archive").rglob("installed-work.md")
    )
    assert len(archives) == 1
    assert "installed-work" in archives[0].read_text(encoding="utf-8")
    ledger = (repo / ".agent-coordination" / "ledger.md").read_text(encoding="utf-8")
    assert "Work-Key=installed-work;" in ledger
    assert "result=complete;" in ledger
    active = json.loads(
        (repo / ".agent-coordination" / "runtime" / "active.json").read_text(
            encoding="utf-8"
        )
    )
    assert active["records"] == []
    assert (repo / "AGENT_WORK_LOG.md").read_bytes() == legacy_log
    assert (repo / "AGENT_WORK_LEDGER.md").read_bytes() == legacy_ledger
    assert all(
        token not in path.read_text(encoding="utf-8", errors="replace")
        for path in repo.rglob("*")
        if path.is_file()
    )

    diagnostic_env = launcher_env.copy()
    diagnostic_env.update(
        P2S_INSTALL_ROOT=str(locations.install),
        P2S_CODEX_PLUGIN_ROOT=str(locations.codex),
        P2S_CLAUDE_SKILLS_ROOT=str(locations.claude),
        P2S_CODEX_SKILLS_ROOT=str(locations.codex_skills),
    )
    diagnosed = run_launcher(
        locations,
        "--repo",
        str(repo),
        "doctor",
        "--setup",
        "--json",
        cwd=repo,
        env=diagnostic_env,
    )
    assert diagnosed.returncode == 0, diagnosed.stdout + diagnosed.stderr
    diagnosis = json.loads(diagnosed.stdout)
    assert diagnosis["exitCode"] == 0
    assert diagnosis["runtime"]["compatible"] is True
    assert diagnosis["config"]["compatible"] is True
    assert diagnosis["codexPlugin"]["compatible"] is True
    assert diagnosis["claudeSkills"]["compatible"] is True
    assert token not in diagnosed.stdout + diagnosed.stderr

    install_note = locations.install / "user-notes.txt"
    install_note.write_text("preserve install content", encoding="utf-8")
    unrelated_skill = locations.claude / "user-skill" / "SKILL.md"
    unrelated_skill.parent.mkdir()
    unrelated_skill.write_text("preserve skill", encoding="utf-8")
    unrelated_plugin = locations.codex.parent / "user-plugin" / "plugin.json"
    unrelated_plugin.parent.mkdir()
    unrelated_plugin.write_text("preserve plugin", encoding="utf-8")

    update_source = copy_source_with_version(tmp_path, "1.0.3")
    updated = run_install(locations, "-Update", source=update_source, check=False)
    assert updated.returncode == 0, updated.stdout + updated.stderr
    updated_version = run_launcher(
        locations, "version", cwd=repo, env=launcher_env
    )
    assert updated_version.returncode == 0
    assert updated_version.stdout == "1.0.3\n"
    assert updated_version.stdout != version.stdout

    updated_manifest_path = locations.install / "install-manifest.json"
    updated_current_path = locations.install / "current.json"
    updated_manifest = json.loads(updated_manifest_path.read_text(encoding="utf-8"))
    owned_claude_skills = [
        Path(entry["path"])
        for entry in updated_manifest["components"]["claudeSkills"]
    ]

    uninstalled = run_uninstall(locations, check=False)
    assert uninstalled.returncode == 0, uninstalled.stdout + uninstalled.stderr
    assert not (locations.install / "bin").exists()
    assert not (locations.install / "versions").exists()
    assert not locations.codex.exists()
    assert all(not path.exists() for path in owned_claude_skills)
    assert not updated_current_path.exists()
    assert not updated_manifest_path.exists()
    assert install_note.read_text(encoding="utf-8") == "preserve install content"
    assert unrelated_skill.read_text(encoding="utf-8") == "preserve skill"
    assert unrelated_plugin.read_text(encoding="utf-8") == "preserve plugin"
    assert user_project_file.read_text(encoding="utf-8") == "preserve project content"
    assert archives[0].is_file()
    assert "Work-Key=installed-work;" in (
        repo / ".agent-coordination" / "ledger.md"
    ).read_text(encoding="utf-8")
    assert (repo / "AGENT_WORK_LOG.md").read_bytes() == legacy_log
    assert (repo / "AGENT_WORK_LEDGER.md").read_bytes() == legacy_ledger


def test_uninstall_refuses_modified_skill_before_deleting_anything(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    skill = locations.claude / "p2s-coordination-consume" / "SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "\nuser edit\n", encoding="utf-8")
    before = snapshot_owned_install(locations)

    result = run_uninstall(locations, check=False)

    assert result.returncode != 0
    assert "modified" in result.stderr.lower()
    assert snapshot_owned_install(locations) == before
    assert skill.exists()
    assert locations.codex.exists()
    assert (locations.install / "versions" / "1.0.2").exists()
    assert (locations.install / "bin").exists()
    assert (locations.install / "current.json").exists()
    assert (locations.install / "install-manifest.json").exists()


@pytest.mark.parametrize(
    "component",
    ["launcher", "runtime", "codexPlugin", "claudeSkill"],
)
def test_uninstall_refuses_unexpected_empty_component_directory_before_deleting_anything(
    tmp_path: Path, component: str
) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    manifest_path = locations.install / "install-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    components = manifest["components"]
    component_path = Path(
        components["claudeSkills"][0]["path"]
        if component == "claudeSkill"
        else components[component]["path"]
    )
    unexpected = component_path / "unexpected-empty-directory"
    unexpected.mkdir()
    before = snapshot_owned_install(locations)
    owned_paths = [
        Path(components["launcher"]["path"]),
        Path(components["runtime"]["path"]),
        Path(components["codexPlugin"]["path"]),
        *(Path(entry["path"]) for entry in components["claudeSkills"]),
    ]

    result = run_uninstall(locations, check=False)

    assert result.returncode != 0
    assert "modified" in result.stderr.lower()
    assert snapshot_owned_install(locations) == before
    assert unexpected.is_dir()
    assert all(path.is_dir() for path in owned_paths)
    assert (locations.install / "current.json").exists()
    assert manifest_path.exists()


@pytest.mark.parametrize(
    "malformation",
    [
        "array-wrapped",
        "null",
        "scalar",
        "schema-string",
        "schema-bool",
        "schema-float",
        "unknown-key",
        "missing-key",
        "installation-id-type",
        "payload-hash-type",
    ],
)
def test_uninstall_rejects_malformed_owner_marker_before_mutation(
    tmp_path: Path, malformation: str
) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    marker_path = locations.codex / ".p2s-owner.json"
    marker: object = json.loads(marker_path.read_text(encoding="utf-8"))
    if malformation == "array-wrapped":
        marker = [marker]
    elif malformation == "null":
        marker = None
    elif malformation == "scalar":
        marker = "invalid"
    elif malformation == "schema-string":
        marker["schemaVersion"] = "1"
    elif malformation == "schema-bool":
        marker["schemaVersion"] = True
    elif malformation == "schema-float":
        marker["schemaVersion"] = 1.0
    elif malformation == "unknown-key":
        marker["unexpected"] = True
    elif malformation == "missing-key":
        marker.pop("payloadHash")
    elif malformation == "installation-id-type":
        marker["installationId"] = [marker["installationId"]]
    else:
        marker["payloadHash"] = [marker["payloadHash"]]
    marker_path.write_text(json.dumps(marker), encoding="utf-8")
    before = snapshot_owned_install(locations)

    result = run_uninstall(locations, check=False)

    assert result.returncode != 0
    assert "owner marker" in result.stderr.lower()
    assert snapshot_owned_install(locations) == before
    assert (locations.install / "current.json").exists()
    assert (locations.install / "install-manifest.json").exists()


@pytest.mark.parametrize(
    ("tamper", "message"),
    [
        ("missing-owner", "owner marker"),
        ("wrong-owner", "owner marker"),
        ("escaped-component", "escapes its owned root"),
        ("wrong-launcher-path", "installation roots"),
        ("wrong-runtime-path", "installation roots"),
        ("wrong-plugin-path", "installation roots"),
        ("wrong-payload-hash", "owner marker"),
        ("malformed-manifest", "install manifest"),
    ],
)
def test_uninstall_rejects_tampering_before_mutation(
    tmp_path: Path, tamper: str, message: str
) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    manifest_path = locations.install / "install-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    foreign = tmp_path / "foreign-component"
    if tamper == "missing-owner":
        (locations.codex / ".p2s-owner.json").unlink()
    elif tamper == "wrong-owner":
        marker_path = locations.codex / ".p2s-owner.json"
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
        marker["installationId"] = "b9cafc10-25f8-4b9b-9b48-18692971403b"
        marker_path.write_text(json.dumps(marker), encoding="utf-8")
    elif tamper == "escaped-component":
        foreign.mkdir()
        (foreign / "sentinel.txt").write_text("preserve", encoding="utf-8")
        manifest["components"]["claudeSkills"][0]["path"] = str(foreign)
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    elif tamper == "wrong-launcher-path":
        manifest["components"]["launcher"]["path"] = str(locations.install / "other-bin")
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    elif tamper == "wrong-runtime-path":
        manifest["components"]["runtime"]["path"] = str(locations.install / "versions" / "9.9.9")
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    elif tamper == "wrong-plugin-path":
        manifest["components"]["codexPlugin"]["path"] = str(locations.codex.parent / "other-plugin")
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    elif tamper == "wrong-payload-hash":
        manifest["components"]["claudeSkills"][-1]["payloadHash"] = "0" * 64
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    else:
        manifest_path.write_text("{ malformed", encoding="utf-8")
    before = snapshot_owned_install(locations)

    result = run_uninstall(locations, check=False)

    assert result.returncode != 0
    assert message in result.stderr.lower()
    assert snapshot_owned_install(locations) == before
    if foreign.exists():
        assert (foreign / "sentinel.txt").read_text(encoding="utf-8") == "preserve"


def test_uninstall_rejects_single_object_claude_skills_before_mutation(
    tmp_path: Path,
) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    manifest_path = locations.install / "install-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["components"]["claudeSkills"] = manifest["components"]["claudeSkills"][0]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    before = snapshot_owned_install(locations)

    result = run_uninstall(locations, check=False)

    assert result.returncode != 0
    assert "manifest" in result.stderr.lower()
    assert snapshot_owned_install(locations) == before


def test_uninstall_rejects_unknown_top_level_manifest_field_before_mutation(
    tmp_path: Path,
) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    manifest_path = locations.install / "install-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["unexpected"] = True
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    before = snapshot_owned_install(locations)

    result = run_uninstall(locations, check=False)

    assert result.returncode != 0
    assert "manifest" in result.stderr.lower()
    assert snapshot_owned_install(locations) == before


@pytest.mark.parametrize("array_depth", [1, 2])
def test_uninstall_rejects_array_wrapped_manifest_before_mutation(
    tmp_path: Path, array_depth: int
) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    manifest_path = locations.install / "install-manifest.json"
    manifest: object = json.loads(manifest_path.read_text(encoding="utf-8"))
    for _ in range(array_depth):
        manifest = [manifest]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    before = snapshot_owned_install(locations)

    result = run_uninstall(locations, check=False)

    assert result.returncode != 0
    assert "manifest" in result.stderr.lower()
    assert snapshot_owned_install(locations) == before


@pytest.mark.parametrize("junction_parent", ["versions", "codex-parent"])
def test_uninstall_rejects_component_parent_junction_before_mutation(
    tmp_path: Path, junction_parent: str
) -> None:
    locations = InstallRoots(
        tmp_path / "p2s",
        tmp_path / "claude-skills",
        tmp_path / "codex-plugins" / "p2s-agent-coordination",
    )
    run_install(locations)
    link = locations.install / "versions" if junction_parent == "versions" else locations.codex.parent
    external = tmp_path / f"external-{junction_parent}"
    link.replace(external)
    make_directory_junction(link, external)
    before = snapshot_owned_install(locations)
    external_before = {
        file.relative_to(external).as_posix(): file.read_bytes()
        for file in external.rglob("*")
        if file.is_file()
    }

    try:
        result = run_uninstall(locations, check=False)

        assert result.returncode != 0
        assert "link" in result.stderr.lower()
        assert snapshot_owned_install(locations) == before
        assert {
            file.relative_to(external).as_posix(): file.read_bytes()
            for file in external.rglob("*")
            if file.is_file()
        } == external_before
        assert (locations.install / "current.json").exists()
        assert (locations.install / "install-manifest.json").exists()
    finally:
        if link.is_junction():
            link.rmdir()
        if external.exists() and not link.exists():
            link.parent.mkdir(parents=True, exist_ok=True)
            external.replace(link)


def test_uninstall_preserves_unrelated_files_and_parent_siblings(tmp_path: Path) -> None:
    locations = InstallRoots(
        tmp_path / "p2s",
        tmp_path / "claude-skills",
        tmp_path / "codex-plugins" / "p2s-agent-coordination",
    )
    run_install(locations)
    install_note = locations.install / "user-notes.txt"
    install_note.write_text("preserve", encoding="utf-8")
    unrelated_skill = locations.claude / "my-own-skill" / "SKILL.md"
    unrelated_skill.parent.mkdir()
    unrelated_skill.write_text("preserve", encoding="utf-8")
    unrelated_plugin = locations.codex.parent / "my-own-plugin" / "plugin.json"
    unrelated_plugin.parent.mkdir()
    unrelated_plugin.write_text("preserve", encoding="utf-8")

    run_uninstall(locations)

    assert install_note.read_text(encoding="utf-8") == "preserve"
    assert locations.install.exists()
    assert not (locations.install / "bin").exists()
    assert not (locations.install / "versions").exists()
    assert not (locations.install / "current.json").exists()
    assert not (locations.install / "install-manifest.json").exists()
    assert unrelated_skill.read_text(encoding="utf-8") == "preserve"
    assert not (locations.claude / "p2s-coordination-consume").exists()
    assert unrelated_plugin.read_text(encoding="utf-8") == "preserve"
    assert not locations.codex.exists()


def test_uninstall_refuses_missing_manifest_and_repeated_uninstall(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    manifest_path = locations.install / "install-manifest.json"
    manifest_path.unlink()
    before = snapshot_owned_install(locations)

    missing = run_uninstall(locations, check=False)

    assert missing.returncode != 0
    assert "manifest" in missing.stderr.lower()
    assert snapshot_owned_install(locations) == before

    # Restore a valid installation in fresh roots so the second invocation exercises
    # the already-absent case after a successful manifest-driven uninstall.
    repeated_locations = InstallRoots(
        tmp_path / "repeated-p2s",
        tmp_path / "repeated-claude",
        tmp_path / "repeated-codex",
    )
    run_install(repeated_locations)
    run_uninstall(repeated_locations)
    sentinel = tmp_path / "unrelated.txt"
    sentinel.write_text("preserve", encoding="utf-8")

    repeated = run_uninstall(repeated_locations, check=False)

    assert repeated.returncode != 0
    assert "manifest" in repeated.stderr.lower() or "already absent" in repeated.stderr.lower()
    assert sentinel.read_text(encoding="utf-8") == "preserve"


@pytest.mark.parametrize("metadata_name", ["install-manifest.json", "current.json"])
def test_uninstall_rejects_reparse_metadata_before_mutation(
    tmp_path: Path, metadata_name: str
) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    metadata_path = locations.install / metadata_name
    external_path = tmp_path / f"external-{metadata_name}"
    metadata_path.replace(external_path)
    try:
        metadata_path.symlink_to(external_path)
    except OSError as error:
        external_path.replace(metadata_path)
        pytest.skip(f"host cannot create a file symlink: {error}")
    before = snapshot_owned_install(locations)

    result = run_uninstall(locations, check=False)

    assert result.returncode != 0
    assert "link" in result.stderr.lower() or "reparse" in result.stderr.lower()
    assert snapshot_owned_install(locations) == before
    assert metadata_path.is_symlink()
    assert external_path.is_file()


def test_uninstall_preserves_both_metadata_files_when_manifest_is_locked(
    tmp_path: Path,
) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    current_path = locations.install / "current.json"
    manifest_path = locations.install / "install-manifest.json"
    current_before = current_path.read_bytes()
    manifest_before = manifest_path.read_bytes()

    with manifest_path.open("rb"):
        result = run_uninstall(locations, check=False)

    assert result.returncode != 0
    assert "Uninstalled P2S Agent Coordinator" not in result.stdout
    assert current_path.read_bytes() == current_before
    assert manifest_path.read_bytes() == manifest_before


def test_uninstall_restores_both_metadata_files_when_staged_delete_fails(
    tmp_path: Path,
) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    current_path = locations.install / "current.json"
    manifest_path = locations.install / "install-manifest.json"
    current_before = current_path.read_bytes()
    manifest_before = manifest_path.read_bytes()

    result = run_uninstall(
        locations, "-TestFailurePoint", "InstallManifest", check=False
    )

    assert result.returncode != 0
    assert "injected filesystem failure" in result.stderr
    assert "Uninstalled P2S Agent Coordinator" not in result.stdout
    assert current_path.read_bytes() == current_before
    assert manifest_path.read_bytes() == manifest_before
    assert list(locations.install.glob(".p2s-uninstall-*.json")) == []


def test_uninstall_restoration_never_overwrites_recreated_metadata_path(
    tmp_path: Path,
) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    current_path = locations.install / "current.json"
    manifest_path = locations.install / "install-manifest.json"
    manifest_before = manifest_path.read_bytes()

    result = run_uninstall(
        locations, "-TestFailurePoint", "InstallManifestRestoreCollision", check=False
    )

    assert result.returncode != 0
    assert "metadata restoration failed" in result.stderr
    assert current_path.read_text(encoding="utf-8") == "foreign concurrent metadata"
    assert manifest_path.read_bytes() == manifest_before
    assert "Uninstalled P2S Agent Coordinator" not in result.stdout


@pytest.mark.parametrize("collision_kind", ["directory", "junction"])
def test_uninstall_restoration_rejects_metadata_directory_collisions(
    tmp_path: Path, collision_kind: str
) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    current_path = locations.install / "current.json"
    manifest_path = locations.install / "install-manifest.json"
    current_before = current_path.read_bytes()
    manifest_before = manifest_path.read_bytes()
    junction_target = tmp_path / "foreign-junction-target"
    junction_target.mkdir()
    (junction_target / "foreign.txt").write_text("preserve", encoding="utf-8")
    failure_point = (
        "InstallManifestRestoreDirectoryCollision"
        if collision_kind == "directory"
        else "InstallManifestRestoreJunctionCollision"
    )

    result = run_uninstall(
        locations,
        "-TestFailurePoint",
        failure_point,
        "-TestCollisionTarget",
        str(junction_target),
        check=False,
    )

    assert result.returncode != 0
    assert "metadata restoration failed" in result.stderr
    assert "Uninstalled P2S Agent Coordinator" not in result.stdout
    assert current_path.read_bytes() == current_before
    assert manifest_path.is_dir()
    if collision_kind == "junction":
        assert manifest_path.is_junction()
    assert (manifest_path / "foreign.txt").read_text(encoding="utf-8") == "preserve"
    assert {path.name for path in manifest_path.iterdir()} == {"foreign.txt"}
    staged = list(locations.install.glob(".p2s-uninstall-*-install-manifest.json"))
    assert len(staged) == 1
    assert staged[0].read_bytes() == manifest_before


def test_uninstall_restores_metadata_when_install_root_prune_is_blocked(
    tmp_path: Path,
) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    current_path = locations.install / "current.json"
    manifest_path = locations.install / "install-manifest.json"
    current_before = current_path.read_bytes()
    manifest_before = manifest_path.read_bytes()
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    ]
    kernel32.CreateFileW.restype = ctypes.c_void_p
    handle = kernel32.CreateFileW(
        str(locations.install),
        0x80000000,
        0x00000001 | 0x00000002,
        None,
        3,
        0x02000000,
        None,
    )
    assert handle not in (None, ctypes.c_void_p(-1).value), ctypes.get_last_error()

    try:
        result = run_uninstall(locations, check=False)
    finally:
        assert kernel32.CloseHandle(handle)

    assert result.returncode != 0
    assert "InstallRoot" in result.stderr
    assert "Uninstalled P2S Agent Coordinator" not in result.stdout
    assert current_path.read_bytes() == current_before
    assert manifest_path.read_bytes() == manifest_before


def test_uninstall_deletes_only_manifest_listed_skills(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    manifest_path = locations.install / "install-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    omitted = Path(manifest["components"]["claudeSkills"].pop()["path"])
    listed = [Path(entry["path"]) for entry in manifest["components"]["claudeSkills"]]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    run_uninstall(locations)

    assert omitted.exists()
    assert all(not path.exists() for path in listed)


@pytest.mark.parametrize("unsafe_root", ["install", "claude", "codex"])
def test_uninstaller_rejects_broad_roots_before_mutation(
    tmp_path: Path, unsafe_root: str
) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    before = snapshot_owned_install(locations)
    unsafe_locations = InstallRoots(locations.install, locations.claude, locations.codex)
    setattr(unsafe_locations, unsafe_root, Path.home())

    result = run_uninstall(unsafe_locations, check=False)

    assert result.returncode != 0
    assert "too broad" in result.stderr.lower()
    assert snapshot_owned_install(locations) == before


def test_uninstall_reports_mid_delete_failure_without_claiming_success(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    manifest_path = locations.install / "install-manifest.json"

    result = run_uninstall(
        locations, "-TestFailurePoint", "CodexPlugin", check=False
    )

    assert result.returncode != 0
    assert "Failed to remove Codex plugin at" in result.stderr
    assert str(locations.codex) in result.stderr
    assert "injected filesystem failure" in result.stderr
    assert "Uninstalled P2S Agent Coordinator" not in result.stdout
    assert not (locations.install / "bin").exists()
    assert not (locations.install / "versions" / "1.0.2").exists()
    assert locations.codex.exists()
    assert (locations.claude / "p2s-coordination-consume").exists()
    assert (locations.install / "current.json").exists()
    assert manifest_path.exists()


@pytest.mark.parametrize("unsafe", [Path(Path.cwd().anchor), Path.home()])
def test_installer_rejects_broad_install_roots_before_mutation(tmp_path: Path, unsafe: Path) -> None:
    locations = roots(tmp_path)
    locations.install = unsafe
    result = run_install(locations, check=False)
    assert result.returncode != 0
    assert "too broad" in result.stderr
    assert not locations.claude.exists()
    assert not locations.codex.exists()


@pytest.mark.parametrize("foreign", ["skill", "plugin", "both"])
def test_foreign_components_are_preserved(tmp_path: Path, foreign: str):
    locations = roots(tmp_path)
    paths = []
    if foreign in ("skill", "both"):
        paths.append(locations.claude / "p2s-coordination-consume")
    if foreign in ("plugin", "both"):
        paths.append(locations.codex)
    for path in paths:
        path.mkdir(parents=True)
        (path / "sentinel").write_bytes(b"foreign content\x00")
    before = snapshot_owned_install(locations)
    result = run_install(locations, check=False)
    assert result.returncode != 0
    assert snapshot_owned_install(locations) == before
    assert not (locations.install / "install-manifest.json").exists()


def test_recover_rebuilds_marker_proven_partial_install(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    leave_owned_plugin_orphan(locations)

    result = run_install(locations, "-Recover", check=False)

    assert result.returncode == 0, result.stdout + result.stderr
    assert launcher_version(locations).strip() == __version__
    assert (locations.codex / ".p2s-owner.json").is_file()
    assert (locations.claude / "p2s-coordination-consume" / "SKILL.md").is_file()
    assert (locations.install / "install-manifest.json").is_file()


def test_recover_refuses_foreign_plugin_without_mutation(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    locations.codex.mkdir(parents=True)
    (locations.codex / "foreign.txt").write_bytes(b"foreign plugin\x00")
    before = snapshot_owned_install(locations)

    result = run_install(locations, "-Recover", check=False)

    assert result.returncode != 0
    assert snapshot_owned_install(locations) == before
    assert not locations.install.exists()
    assert not locations.claude.exists()


def test_recover_refuses_mismatched_owned_markers_without_mutation(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    shutil.rmtree(locations.install)
    marker = locations.codex / ".p2s-owner.json"
    payload = json.loads(marker.read_text(encoding="utf-8"))
    payload["installationId"] = "different-installation-id"
    marker.write_text(json.dumps(payload), encoding="utf-8")
    before = snapshot_owned_install(locations)

    result = run_install(locations, "-Recover", check=False)

    assert result.returncode != 0
    assert snapshot_owned_install(locations) == before
    assert not locations.install.exists()


def test_recover_requires_explicit_flag_and_rejects_update(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    leave_owned_plugin_orphan(locations)
    before = snapshot_owned_install(locations)

    default_result = run_install(locations, check=False)
    update_result = run_install(locations, "-Update", check=False)

    assert default_result.returncode != 0
    assert "-Recover" in default_result.stderr
    assert update_result.returncode != 0
    assert "complete installation manifest" in update_result.stderr
    assert snapshot_owned_install(locations) == before


def test_recover_rolls_back_after_plugin_swap_failure(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    leave_owned_plugin_orphan(locations)
    before = snapshot_owned_install(locations)

    result = run_install(
        locations, "-Recover", "-TestFailurePoint", "AfterPluginSwap", check=False
    )

    assert result.returncode != 0
    assert "injected failure AfterPluginSwap" in result.stderr
    assert snapshot_owned_install(locations) == before
    assert not locations.install.exists()
    assert not locations.claude.exists()


def test_install_manifest_and_launcher_use_exact_python(tmp_path: Path):
    locations = roots(tmp_path)
    run_install(locations)
    manifest = json.loads((locations.install / "install-manifest.json").read_text())
    assert manifest["schemaVersion"] == 1
    assert manifest["packageVersion"] == "1.0.2"
    assert manifest["installationId"]
    assert set(manifest["components"]) == {"launcher", "runtime", "codexPlugin", "claudeSkills"}
    assert len(manifest["components"]["claudeSkills"]) == 6
    current = json.loads((locations.install / "current.json").read_text())
    expected = subprocess.run(["py", "-3", "-c", "import sys;print(sys.executable)"], capture_output=True, text=True, check=True).stdout.strip()
    assert current["python"] == expected
    launcher = (locations.install / "bin" / "p2s-coord.cmd").read_text()
    assert "py -3" not in launcher
    python_path = locations.install / "bin" / "python-path.txt"
    assert python_path.read_text(encoding="utf-8").strip() == expected

    result = run_launcher(locations, "version")

    assert result.returncode == 0
    assert result.stdout == "1.0.2\n"
    assert result.stderr == ""


def test_fresh_install_writes_codex_standalone_skill_inventory(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    run_install(locations)

    manifest = json.loads((locations.install / "install-manifest.json").read_text())
    expected_names = sorted(path.name for path in (ROOT / "skills").iterdir() if path.is_dir())

    assert len(manifest["components"]["claudeSkills"]) == 6
    assert sorted(Path(entry["path"]).name for entry in manifest["components"]["codexSkills"]) == expected_names
    for entry in manifest["components"]["codexSkills"]:
        target = Path(entry["path"])
        assert target.parent == locations.codex_skills
        assert (target / "SKILL.md").is_file()
        assert (target / ".p2s-owner.json").is_file()


def test_install_and_recover_preserve_unrelated_codex_standalone_skill(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    user_skill = locations.codex_skills / "my-personal-skill" / "SKILL.md"
    user_skill.parent.mkdir(parents=True)
    user_skill.write_text("private skill", encoding="utf-8")

    run_install(locations)
    shutil.rmtree(locations.install)
    blocked = run_install(locations, check=False)
    assert blocked.returncode != 0
    assert "use -Recover" in blocked.stderr
    run_install(locations, "-Recover")

    assert user_skill.read_text(encoding="utf-8") == "private skill"


def test_fresh_install_refuses_foreign_codex_standalone_skill(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    foreign = locations.codex_skills / "p2s-coordination-start" / "SKILL.md"
    foreign.parent.mkdir(parents=True)
    foreign.write_text("foreign skill", encoding="utf-8")

    result = run_install(locations, check=False)

    assert result.returncode != 0
    assert foreign.read_text(encoding="utf-8") == "foreign skill"


def test_uninstall_removes_only_owned_codex_standalone_skills(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    user_skill = locations.codex_skills / "my-personal-skill" / "SKILL.md"
    user_skill.parent.mkdir(parents=True)
    user_skill.write_text("preserve", encoding="utf-8")
    run_install(locations)
    manifest = json.loads((locations.install / "install-manifest.json").read_text())

    run_uninstall(locations)

    assert user_skill.read_text(encoding="utf-8") == "preserve"
    assert all(not Path(entry["path"]).exists() for entry in manifest["components"]["codexSkills"])


def test_uninstall_refuses_modified_owned_codex_standalone_skill_before_mutation(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    manifest = json.loads((locations.install / "install-manifest.json").read_text())
    target = Path(manifest["components"]["codexSkills"][0]["path"])
    (target / "SKILL.md").write_text("modified", encoding="utf-8")
    before = snapshot_owned_install(locations)

    result = run_uninstall(locations, check=False)

    assert result.returncode != 0
    assert snapshot_owned_install(locations) == before


def test_launcher_rejects_python_path_that_disagrees_with_current_json(tmp_path: Path):
    locations = roots(tmp_path)
    run_install(locations)
    selected_python = tmp_path / "selected python.cmd"
    selected_python.write_text("@echo off\necho wrong interpreter\n", encoding="ascii")
    current_path = locations.install / "current.json"
    current = json.loads(current_path.read_text(encoding="utf-8"))
    current["python"] = str(selected_python)
    current_path.write_text(json.dumps(current), encoding="utf-8")

    result = run_launcher(locations, "version")

    assert result.returncode != 0
    assert result.stdout == ""
    assert "exact interpreter" in result.stderr


@pytest.mark.parametrize("arguments", [
    ("one", "", "three"),
    ('say "hello"',),
    ("C:\\Program Files\\P2S Folder\\",),
    ("owner's 설치 & tools",),
])
def test_installed_launcher_preserves_exact_argv(tmp_path: Path, arguments: tuple[str, ...]):
    locations = roots(tmp_path)
    run_install(locations)
    source = copy_source_with_version(tmp_path, "1.0.3")
    add_argv_capture_command(source)
    run_install(locations, "-Update", source=source)

    result = run_launcher_cmd(locations, "capture-argv", *arguments, code_page=949)

    assert result.returncode == 0
    assert json.loads(result.stdout) == list(arguments)
    assert result.stderr == ""


@pytest.mark.parametrize("arguments", DELAYED_EXPANSION_ARGUMENTS)
def test_installed_launcher_preserves_bangs_with_delayed_expansion(
    tmp_path: Path,
    arguments: tuple[str, ...],
):
    locations = roots(tmp_path)
    run_install(locations)
    source = copy_source_with_version(tmp_path, "1.0.3")
    add_argv_capture_command(source)
    run_install(locations, "-Update", source=source)

    result = run_launcher_cmd(
        locations,
        "capture-argv",
        *arguments,
        code_page=949,
        delayed_expansion=True,
    )

    assert result.returncode == 0
    assert json.loads(result.stdout) == list(arguments)
    assert result.stderr == ""


def test_launcher_supports_unicode_python_path_under_cp949(tmp_path: Path):
    unicode_venv = tmp_path / "설치 python"
    subprocess.run(
        [sys.executable, "-m", "venv", "--without-pip", str(unicode_venv)],
        capture_output=True,
        text=True,
        check=True,
    )
    exact_python = unicode_venv / "Scripts" / "python.exe"
    python_launcher = tmp_path / "unicode-python-launcher.ps1"
    escaped_python = str(exact_python).replace("'", "''")
    python_launcher.write_text(
        f"$Python = '{escaped_python}'\n"
        "$PythonArguments = @($args | Select-Object -Skip 1)\n"
        "& $Python @PythonArguments\n"
        "exit $LASTEXITCODE\n",
        encoding="utf-8",
    )
    locations = roots(tmp_path)
    run_install(locations, "-PythonLauncher", str(python_launcher))
    current = json.loads((locations.install / "current.json").read_text(encoding="utf-8"))
    assert Path(current["python"]).resolve() == exact_python.resolve()

    result = run_launcher_cmd(locations, "version", code_page=949)

    assert result.returncode == 0
    assert result.stdout == "1.0.2\n"
    assert result.stderr == ""


def test_launcher_helper_creates_verified_alias_and_cleanup_removes_only_alias(tmp_path: Path):
    locations = roots(tmp_path)
    run_install(locations)
    current = json.loads((locations.install / "current.json").read_text(encoding="utf-8"))
    target = Path((locations.install / "bin" / "python-target.txt").read_text(encoding="utf-8").strip())
    relative_text = (locations.install / "bin" / "python-relative.txt").read_text(encoding="ascii").strip()
    relative = Path(relative_text)
    assert relative_text
    assert all(part not in (".", "..") and part.isascii() for part in relative.parts)
    assert (target / relative).resolve() == Path(current["python"]).resolve()
    temp = tmp_path / "helper-temp"
    temp.mkdir()
    alias_name = "p2s-python-101-202-303"
    alias = temp / alias_name

    prepare = run_launcher_helper(locations, "Prepare", alias_name=alias_name, temp=temp)

    assert prepare.returncode == 0, prepare.stderr
    assert alias.is_dir()
    assert (alias / relative).resolve() == Path(current["python"]).resolve()
    cleanup = run_launcher_helper(locations, "Cleanup", alias_name=alias_name, temp=temp)
    assert cleanup.returncode == 0, cleanup.stderr
    assert not alias.exists()
    assert target.is_dir()
    assert Path(current["python"]).is_file()


def test_launcher_helper_retries_collision_without_deleting_existing_path(tmp_path: Path):
    locations = roots(tmp_path)
    run_install(locations)
    temp = tmp_path / "collision-temp"
    alias = temp / "p2s-python-11-22-33"
    alias.mkdir(parents=True)
    sentinel = alias / "sentinel"
    sentinel.write_text("preserve", encoding="ascii")

    result = run_launcher_helper(locations, "Prepare", alias_name=alias.name, temp=temp)

    assert result.returncode == 75
    assert sentinel.read_text(encoding="ascii") == "preserve"


@pytest.mark.parametrize("alias_name", [
    "p2s-python-1-2",
    "p2s-python-1-2-3\\..\\outside",
    "P2S-PYTHON-1-2-3",
    "p2s-python-1-2-3.txt",
])
def test_launcher_helper_rejects_non_strict_alias_names(tmp_path: Path, alias_name: str):
    locations = roots(tmp_path)
    run_install(locations)
    temp = tmp_path / "strict-temp"
    temp.mkdir()

    result = run_launcher_helper(locations, "Prepare", alias_name=alias_name, temp=temp)

    assert result.returncode != 0
    assert list(temp.iterdir()) == []


def test_launcher_helper_rejects_relative_path_escape(tmp_path: Path):
    locations = roots(tmp_path)
    run_install(locations)
    fake_root = tmp_path / "fake-python"
    nested_target = fake_root / "nested"
    nested_target.mkdir(parents=True)
    fake_python = fake_root / "python.exe"
    fake_python.write_bytes(b"not executable")
    launcher_bin = locations.install / "bin"
    (launcher_bin / "python-target.txt").write_text(str(nested_target) + "\n", encoding="utf-8")
    (launcher_bin / "python-path.txt").write_text(str(fake_python) + "\n", encoding="utf-8")
    (launcher_bin / "python-relative.txt").write_text("..\\python.exe\n", encoding="ascii")
    temp = tmp_path / "escape-temp"
    temp.mkdir()
    alias_name = "p2s-python-44-55-66"

    result = run_launcher_helper(locations, "Prepare", alias_name=alias_name, temp=temp)

    assert result.returncode != 0
    assert not (temp / alias_name).exists()
    assert "relative path" in result.stderr


def test_launcher_rejects_python_metadata_that_disagrees_with_current_json(tmp_path: Path):
    locations = roots(tmp_path)
    run_install(locations)
    fake_target = tmp_path / "fake-target"
    fake_target.mkdir()
    fake_python = fake_target / "python.cmd"
    fake_python.write_text("@echo compromised\n", encoding="ascii")
    launcher_bin = locations.install / "bin"
    (launcher_bin / "python-target.txt").write_text(str(fake_target) + "\n", encoding="utf-8")
    (launcher_bin / "python-path.txt").write_text(str(fake_python) + "\n", encoding="utf-8")
    (launcher_bin / "python-relative.txt").write_text("python.cmd\n", encoding="ascii")

    result = run_launcher_cmd(locations, "version", code_page=949)

    assert result.returncode != 0
    assert result.stdout == ""
    assert "current.json" in result.stderr


def test_launcher_cleanup_refuses_junction_to_foreign_target(tmp_path: Path):
    locations = roots(tmp_path)
    run_install(locations)
    temp = tmp_path / "foreign-temp"
    temp.mkdir()
    foreign = tmp_path / "foreign-target"
    foreign.mkdir()
    sentinel = foreign / "sentinel"
    sentinel.write_text("preserve", encoding="ascii")
    alias_name = "p2s-python-77-88-99"
    alias = temp / alias_name
    make_junction = tmp_path / "make-junction.ps1"
    make_junction.write_text(
        "param([string]$AliasPath, [string]$TargetPath)\n"
        "New-Item -ItemType Junction -Path $AliasPath -Target $TargetPath | Out-Null\n",
        encoding="ascii",
    )
    created = subprocess.run(
        [
            str(WINDOWS_POWERSHELL),
            "-NoProfile",
            "-File",
            str(make_junction),
            str(alias),
            str(foreign),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert created.returncode == 0, created.stderr
    assert alias.is_junction()

    result = run_launcher_helper(locations, "Cleanup", alias_name=alias_name, temp=temp)

    assert result.returncode != 0
    assert alias.exists()
    assert sentinel.read_text(encoding="ascii") == "preserve"
    delete_junction = tmp_path / "delete-junction.ps1"
    delete_junction.write_text(
        "param([string]$AliasPath)\n[IO.Directory]::Delete($AliasPath)\n",
        encoding="ascii",
    )
    subprocess.run(
        [
            str(WINDOWS_POWERSHELL),
            "-NoProfile",
            "-File",
            str(delete_junction),
            str(alias),
        ],
        check=True,
    )
    assert sentinel.read_text(encoding="ascii") == "preserve"


@pytest.mark.parametrize(("command", "expected_code"), [
    ("version", 0),
    ("not-a-command", 2),
])
def test_launcher_cleans_alias_after_child_exit_with_unicode_temp(
    tmp_path: Path,
    command: str,
    expected_code: int,
):
    locations = roots(tmp_path)
    run_install(locations)
    temp = tmp_path / "임시 & temp"
    temp.mkdir()
    env = os.environ.copy()
    env.update(TEMP=str(temp), TMP=str(temp))

    result = run_launcher_cmd(locations, command, code_page=949, env=env)

    assert result.returncode == expected_code
    assert list(temp.glob("p2s-python-*")) == []
    if expected_code == 0:
        assert result.stdout == "1.0.2\n"
        assert result.stderr == ""
    else:
        assert result.stdout == ""
        assert "invalid choice" in result.stderr


def test_launcher_propagates_child_error_after_successful_cleanup(tmp_path: Path):
    locations = roots(tmp_path)
    run_install(locations)
    source = copy_source_with_version(tmp_path, "1.0.3")
    add_launcher_test_commands(source)
    run_install(locations, "-Update", source=source)
    temp = tmp_path / "child-error-temp"
    temp.mkdir()
    env = os.environ.copy()
    env.update(TEMP=str(temp), TMP=str(temp))

    result = run_launcher_cmd(locations, "exit-23", code_page=949, env=env)

    assert result.returncode == 23
    assert result.stdout == ""
    assert result.stderr == ""
    assert list(temp.glob("p2s-python-*")) == []


def test_launcher_cleanup_failure_cannot_report_child_success(tmp_path: Path):
    locations = roots(tmp_path)
    run_install(locations)
    source = copy_source_with_version(tmp_path, "1.0.3")
    add_launcher_test_commands(source)
    run_install(locations, "-Update", source=source)
    temp = tmp_path / "cleanup-failure-temp"
    temp.mkdir()
    env = os.environ.copy()
    env.update(TEMP=str(temp), TMP=str(temp))

    result = run_launcher_cmd(locations, "break-cleanup", code_page=949, env=env)

    assert result.returncode != 0
    assert result.stdout == ""
    assert "not a junction" in result.stderr
    leftovers = list(temp.glob("p2s-python-*"))
    assert len(leftovers) == 1
    assert (leftovers[0] / "sentinel").is_file()
    shutil.rmtree(leftovers[0])


def test_update_rejects_invalid_staged_runtime_despite_cwd_shadow(tmp_path: Path):
    locations = roots(tmp_path)
    run_install(locations)
    before = snapshot_owned_install(locations)
    source = copy_source_with_version(tmp_path, "1.0.3")
    (source / "src" / "p2s_coord" / "__main__.py").write_text(
        "raise RuntimeError('broken staged runtime')\n",
        encoding="utf-8",
    )
    shadow_root = tmp_path / "shadow"
    shadow_package = shadow_root / "p2s_coord"
    shadow_package.mkdir(parents=True)
    (shadow_package / "__init__.py").write_text("", encoding="utf-8")
    (shadow_package / "__main__.py").write_text("print('1.0.2')\n", encoding="utf-8")

    result = run_install(locations, "-Update", source=source, check=False, cwd=shadow_root)

    assert result.returncode != 0
    assert snapshot_owned_install(locations) == before
    assert launcher_version(locations) == "1.0.2\n"


def test_launcher_update_handles_special_characters_in_install_root(tmp_path: Path):
    locations = roots(tmp_path)
    locations.install = tmp_path / "owner's 설치 & tools"
    run_install(locations)
    source = copy_source_with_version(tmp_path, "1.0.3")
    run_install(locations, "-Update", source=source)

    result = run_launcher(locations, "version")

    assert result.returncode == 0
    assert result.stdout == "1.0.2\n"
    assert result.stderr == ""


@pytest.mark.parametrize("layout", ["empty", "unrelated-src"])
def test_launcher_rejects_existing_invalid_runtime_without_global_fallback(tmp_path: Path, layout: str):
    locations = roots(tmp_path)
    run_install(locations)
    source = copy_source_with_version(tmp_path, "1.0.3")
    run_install(locations, "-Update", source=source)
    invalid_runtime = tmp_path / f"existing-{layout}-runtime"
    invalid_runtime.mkdir()
    if layout == "unrelated-src":
        (invalid_runtime / "src" / "unrelated").mkdir(parents=True)
    current_path = locations.install / "current.json"
    current = json.loads(current_path.read_text(encoding="utf-8"))
    current["runtime"] = str(invalid_runtime)
    current_path.write_text(json.dumps(current), encoding="utf-8")

    result = run_launcher(locations, "version")

    assert result.returncode != 0
    assert result.stdout == ""


def test_launcher_rejects_current_version_that_disagrees_with_runtime(tmp_path: Path):
    locations = roots(tmp_path)
    run_install(locations)
    source = copy_source_with_version(tmp_path, "1.0.3")
    run_install(locations, "-Update", source=source)
    current_path = locations.install / "current.json"
    current = json.loads(current_path.read_text(encoding="utf-8"))
    current["version"] = "9.9.9"
    current_path.write_text(json.dumps(current), encoding="utf-8")

    result = run_launcher(locations, "version")

    assert result.returncode != 0
    assert result.stdout == ""
    assert "version does not match" in result.stderr


def test_launcher_runtime_precedes_a_cwd_p2s_coord_package(tmp_path: Path):
    locations = roots(tmp_path)
    run_install(locations)
    source = copy_source_with_version(tmp_path, "1.0.3")
    run_install(locations, "-Update", source=source)
    shadow_package = tmp_path / "p2s_coord"
    shadow_package.mkdir()
    (shadow_package / "__init__.py").write_text("", encoding="utf-8")
    (shadow_package / "__main__.py").write_text(
        "print('cwd fallback')\n",
        encoding="utf-8",
    )

    result = run_launcher(locations, "version", cwd=tmp_path)

    assert result.returncode == 0
    assert result.stdout == "1.0.2\n"
    assert result.stderr == ""


@pytest.mark.parametrize("corruption", [
    "invalid-json", "missing-runtime", "missing-python",
    "nonexistent-runtime", "nonexistent-python",
])
def test_launcher_rejects_corrupt_current_json_without_global_fallback(tmp_path: Path, corruption: str):
    locations = roots(tmp_path)
    run_install(locations)
    current_path = locations.install / "current.json"
    if corruption == "invalid-json":
        current_path.write_text("not json", encoding="utf-8")
    else:
        current = json.loads(current_path.read_text(encoding="utf-8"))
        field = corruption.split("-", 1)[1]
        if corruption.startswith("missing-"):
            current.pop(field)
        else:
            current[field] = str(tmp_path / f"does-not-exist-{field}")
        current_path.write_text(json.dumps(current), encoding="utf-8")

    result = run_launcher(locations, "version")

    assert result.returncode != 0
    assert result.stdout == ""
    if corruption.startswith("nonexistent-"):
        assert f"current.json {field}" in result.stderr
        assert "does not exist" in result.stderr


def test_update_requires_existing_install(tmp_path: Path):
    locations = roots(tmp_path)
    result = run_install(locations, "-Update", check=False)
    assert result.returncode != 0
    assert not locations.install.exists()
    assert not locations.claude.exists()
    assert not locations.codex.exists()


@pytest.mark.parametrize("mode", ["reinstall", "same", "lower", "modified"])
def test_invalid_updates_leave_install_unchanged(tmp_path: Path, mode: str):
    locations = roots(tmp_path)
    run_install(locations)
    source = ROOT
    args = ["-Update"]
    if mode == "reinstall":
        args = []
    elif mode == "lower":
        source = copy_source_with_version(tmp_path, "0.9.0")
    elif mode == "modified":
        source = copy_source_with_version(tmp_path, "1.0.3")
        (locations.codex / "skills" / "p2s-coordination-start" / "SKILL.md").write_text("modified")
    before = snapshot_owned_install(locations)
    result = run_install(locations, *args, source=source, check=False)
    assert result.returncode != 0
    assert snapshot_owned_install(locations) == before


@pytest.mark.parametrize("failure", [None, "AfterStage", "AfterPluginSwap"])
def test_real_version_update_is_transactional(tmp_path: Path, failure: str | None):
    locations = roots(tmp_path)
    run_install(locations)
    old_manifest = json.loads((locations.install / "install-manifest.json").read_text())
    before = snapshot_owned_install(locations)
    source = copy_source_with_version(tmp_path, "1.0.3")
    # Content changes in both external component types make partial updates observable.
    for path in (source / "skills").glob("*/SKILL.md"):
        path.write_text(path.read_text(encoding="utf-8") + "\nNew version plugin\n", encoding="utf-8")
    for path in (source / "templates" / "claude" / "skills").glob("*/SKILL.md"):
        path.write_text(path.read_text(encoding="utf-8") + "\nNew version skill\n", encoding="utf-8")
    args = ["-Update"] + (["-TestFailurePoint", failure] if failure else [])
    result = run_install(locations, *args, source=source, check=False)
    if failure:
        assert result.returncode != 0
        assert "injected" in result.stderr.lower()
        assert snapshot_owned_install(locations) == before
        assert "1.0.2" in launcher_version(locations)
    else:
        assert result.returncode == 0, result.stderr
        current = json.loads((locations.install / "current.json").read_text())
        manifest = json.loads((locations.install / "install-manifest.json").read_text())
        assert manifest["packageVersion"] == current["version"] == "1.0.2"
        assert manifest["installationId"] == old_manifest["installationId"]
        assert manifest["components"]["runtime"]["path"] == current["runtime"]
        assert "1.0.2" in launcher_version(locations)
        for entry in [manifest["components"]["codexPlugin"], *manifest["components"]["claudeSkills"]]:
            marker = json.loads((Path(entry["path"]) / ".p2s-owner.json").read_text())
            assert marker["payloadHash"] == entry["payloadHash"]
        assert "New version plugin" in (locations.codex / "skills" / "p2s-coordination-start" / "SKILL.md").read_text(encoding="utf-8")
        assert "New version skill" in (locations.claude / "p2s-coordination-consume" / "SKILL.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("python_kind", ["missing", "old"])
def test_python_preflight_precedes_directory_creation(tmp_path: Path, python_kind: str):
    locations = roots(tmp_path)
    launcher = tmp_path / "test-python-launcher.ps1"
    if python_kind == "old":
        launcher.write_text("'{\"executable\":\"C:\\\\old-python.exe\",\"version\":[3,10,9]}'", encoding="utf-8")
    result = run_install(locations, "-PythonLauncher", str(launcher), check=False)
    assert result.returncode != 0
    assert "Python 3.11 or newer is required" in result.stderr
    assert not locations.install.exists()
    assert not locations.claude.exists()
    assert not locations.codex.exists()
