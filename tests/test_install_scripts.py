import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
PWSH = "pwsh"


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

    def arguments(self) -> tuple[str, ...]:
        return ("-Scope", "CurrentUser", "-InstallRoot", str(self.install),
                "-ClaudeSkillsRoot", str(self.claude), "-CodexPluginRoot", str(self.codex))


def roots(tmp_path: Path) -> InstallRoots:
    return InstallRoots(tmp_path / "p2s", tmp_path / "claude-skills", tmp_path / "codex-plugin")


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


def snapshot_owned_install(locations: InstallRoots) -> dict[str, bytes]:
    return {f"{name}/{file.relative_to(path).as_posix()}": file.read_bytes()
            for name, path in (("install", locations.install), ("claude", locations.claude), ("codex", locations.codex))
            if path.exists() for file in path.rglob("*") if file.is_file()}


def launcher_version(locations: InstallRoots) -> str:
    return subprocess.run([str(locations.install / "bin" / "p2s-coord.cmd"), "version"],
                          capture_output=True, text=True, encoding="mbcs", check=True).stdout


def run_launcher(
    locations: InstallRoots,
    *arguments: str,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(locations.install / "bin" / "p2s-coord.cmd"), *arguments],
                          capture_output=True, text=True, encoding="mbcs", errors="replace", cwd=cwd)


def test_install_update_launcher_and_uninstall_are_scoped(tmp_path: Path) -> None:
    locations = roots(tmp_path)
    run_install(locations)
    current = json.loads((locations.install / "current.json").read_text(encoding="utf-8"))
    assert current["version"] == "1.0.0"
    assert Path(current["runtime"]).is_relative_to(locations.install / "versions")
    assert (locations.claude / "p2s-coordination-consume" / "SKILL.md").exists()
    assert (locations.codex / ".codex-plugin" / "plugin.json").exists()
    assert "1.0.0" in launcher_version(locations)
    sentinel = tmp_path / "project-records.txt"
    sentinel.write_text("preserve", encoding="utf-8")
    run_uninstall(locations)
    assert not locations.install.exists()
    assert not locations.codex.exists()
    assert sentinel.read_text(encoding="utf-8") == "preserve"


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


def test_install_manifest_and_launcher_use_exact_python(tmp_path: Path):
    locations = roots(tmp_path)
    run_install(locations)
    manifest = json.loads((locations.install / "install-manifest.json").read_text())
    assert manifest["schemaVersion"] == 1
    assert manifest["packageVersion"] == "1.0.0"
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
    selected_python = tmp_path / "selected-python.cmd"
    selected_python.write_text("@echo off\necho selected interpreter\n", encoding="ascii")
    current_path = locations.install / "current.json"
    current["python"] = str(selected_python)
    current_path.write_text(json.dumps(current), encoding="utf-8")
    python_path.write_text(str(selected_python) + "\n", encoding="utf-8")

    result = run_launcher(locations, "version")

    assert result.returncode == 0
    assert result.stdout == "selected interpreter\n"
    assert result.stderr == ""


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
    source = copy_source_with_version(tmp_path, "1.0.1")
    add_argv_capture_command(source)
    run_install(locations, "-Update", source=source)

    result = run_launcher(locations, "capture-argv", *arguments)

    assert result.returncode == 0
    assert json.loads(result.stdout) == list(arguments)
    assert result.stderr == ""


def test_update_rejects_invalid_staged_runtime_despite_cwd_shadow(tmp_path: Path):
    locations = roots(tmp_path)
    run_install(locations)
    before = snapshot_owned_install(locations)
    source = copy_source_with_version(tmp_path, "1.0.1")
    (source / "src" / "p2s_coord" / "__main__.py").write_text(
        "raise RuntimeError('broken staged runtime')\n",
        encoding="utf-8",
    )
    shadow_root = tmp_path / "shadow"
    shadow_package = shadow_root / "p2s_coord"
    shadow_package.mkdir(parents=True)
    (shadow_package / "__init__.py").write_text("", encoding="utf-8")
    (shadow_package / "__main__.py").write_text("print('1.0.1')\n", encoding="utf-8")

    result = run_install(locations, "-Update", source=source, check=False, cwd=shadow_root)

    assert result.returncode != 0
    assert snapshot_owned_install(locations) == before
    assert launcher_version(locations) == "1.0.0\n"


def test_launcher_update_handles_special_characters_in_install_root(tmp_path: Path):
    locations = roots(tmp_path)
    locations.install = tmp_path / "owner's 설치 & tools"
    run_install(locations)
    source = copy_source_with_version(tmp_path, "1.0.1")
    run_install(locations, "-Update", source=source)

    result = run_launcher(locations, "version")

    assert result.returncode == 0
    assert result.stdout == "1.0.1\n"
    assert result.stderr == ""


@pytest.mark.parametrize("layout", ["empty", "unrelated-src"])
def test_launcher_rejects_existing_invalid_runtime_without_global_fallback(tmp_path: Path, layout: str):
    locations = roots(tmp_path)
    run_install(locations)
    source = copy_source_with_version(tmp_path, "1.0.1")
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
    source = copy_source_with_version(tmp_path, "1.0.1")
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
    source = copy_source_with_version(tmp_path, "1.0.1")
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
    assert result.stdout == "1.0.1\n"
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
        source = copy_source_with_version(tmp_path, "1.0.1")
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
    source = copy_source_with_version(tmp_path, "1.0.1")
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
        assert "1.0.0" in launcher_version(locations)
    else:
        assert result.returncode == 0, result.stderr
        current = json.loads((locations.install / "current.json").read_text())
        manifest = json.loads((locations.install / "install-manifest.json").read_text())
        assert manifest["packageVersion"] == current["version"] == "1.0.1"
        assert manifest["installationId"] == old_manifest["installationId"]
        assert manifest["components"]["runtime"]["path"] == current["runtime"]
        assert "1.0.1" in launcher_version(locations)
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
