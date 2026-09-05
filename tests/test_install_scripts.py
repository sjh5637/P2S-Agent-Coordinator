import json
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).parents[1]
PWSH = "pwsh"


def run_ps(script: Path, *arguments: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    raw = subprocess.run(
        [PWSH, "-NoProfile", "-File", str(script), *arguments],
        check=check,
        capture_output=True,
    )
    return subprocess.CompletedProcess(
        raw.args,
        raw.returncode,
        raw.stdout.decode("utf-8", errors="replace"),
        raw.stderr.decode("utf-8", errors="replace"),
    )


def roots(tmp_path: Path) -> tuple[Path, Path, Path, tuple[str, ...]]:
    install_root = tmp_path / "p2s"
    claude_root = tmp_path / "claude-skills"
    codex_root = tmp_path / "codex-plugin"
    common = (
        "-Scope", "CurrentUser", "-InstallRoot", str(install_root),
        "-ClaudeSkillsRoot", str(claude_root), "-CodexPluginRoot", str(codex_root),
    )
    return install_root, claude_root, codex_root, common


def test_install_update_launcher_and_uninstall_are_scoped(tmp_path: Path) -> None:
    install_root, claude_root, codex_root, common = roots(tmp_path)
    run_ps(ROOT / "scripts" / "install.ps1", *common)
    current_path = install_root / "current.json"
    current = json.loads(current_path.read_text(encoding="utf-8"))
    assert current["version"] == "1.0.0"
    assert Path(current["runtime"]).is_relative_to(install_root / "versions")
    assert (claude_root / "p2s-coordination-consume" / "SKILL.md").exists()
    assert (codex_root / ".codex-plugin" / "plugin.json").exists()
    launcher = install_root / "bin" / "p2s-coord.cmd"
    version = subprocess.run([str(launcher), "version"], capture_output=True, text=True, encoding="mbcs", check=True)
    assert "1.0.0" in version.stdout
    sentinel = tmp_path / "project-records.txt"
    sentinel.write_text("preserve", encoding="utf-8")
    before = current_path.read_bytes()
    failed = run_ps(ROOT / "scripts" / "install.ps1", *common, "-Update", "-TestFailAfterStage", check=False)
    assert failed.returncode != 0
    assert current_path.read_bytes() == before
    assert "1.0.0" in subprocess.run([str(launcher), "version"], capture_output=True, text=True, encoding="mbcs", check=True).stdout
    run_ps(ROOT / "scripts" / "uninstall.ps1", *common)
    assert not install_root.exists()
    assert not codex_root.exists()
    assert sentinel.read_text(encoding="utf-8") == "preserve"


@pytest.mark.parametrize("unsafe", [Path(Path.cwd().anchor), Path.home()])
def test_installer_rejects_broad_install_roots_before_mutation(tmp_path: Path, unsafe: Path) -> None:
    _, claude_root, codex_root, _ = roots(tmp_path)
    result = run_ps(
        ROOT / "scripts" / "install.ps1", "-InstallRoot", str(unsafe),
        "-ClaudeSkillsRoot", str(claude_root), "-CodexPluginRoot", str(codex_root), check=False,
    )
    assert result.returncode != 0
    assert "too broad" in result.stderr
    assert not claude_root.exists()
    assert not codex_root.exists()
