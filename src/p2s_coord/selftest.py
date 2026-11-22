"""Read-only checks for the installed P2S workflow and project readiness."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .config import load_config
from .configuration_service import readiness
from .doctor import setup_diagnostics, run_doctor
from .markers import START_MARKER, END_MARKER


_REMEDIATIONS = {
    "INVALID_CONFIG": "Run setup --mode adopt to create a reviewed project plan; do not hand-edit managed state.",
    "CONFIG_BASELINE": "Review document and verification candidates, then apply a configure plan.",
    "CODEX_PLUGIN_MISSING": "Reinstall or update the P2S Codex plugin, then restart the IDE.",
    "CODEX_SKILLS_MISSING": "Reinstall the P2S standalone Codex skills and restart the IDE.",
    "CLAUDE_SKILLS_MISSING": "Reinstall the P2S Claude skills and restart Claude Code.",
    "INSTALL_RUNTIME_MISSING": "Repair the current P2S installation using the reviewed installer recovery flow.",
    "INSTALL_RUNTIME_MISMATCH": "Install the package version matching the coordinator runtime.",
}


def _check(name: str, ok: bool, message: str, remediation: str | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"name": name, "status": "PASS" if ok else "FAIL", "message": message}
    if not ok and remediation:
        result["remediation"] = remediation
    return result


def run_selftest(repo: Path) -> dict[str, Any]:
    """Inspect installation and project state without writing or claiming work."""
    root = Path(repo).absolute()
    setup = setup_diagnostics(root)
    doctor = run_doctor(root)
    checks: list[dict[str, Any]] = []

    checks.append(_check(
        "installation",
        bool(setup["runtime"]["compatible"]),
        "coordinator runtime is compatible",
        _REMEDIATIONS["INSTALL_RUNTIME_MISMATCH"],
    ))
    checks.append(_check(
        "codex-plugin",
        bool(setup["codexPlugin"]["compatible"]),
        "Codex plugin is compatible",
        _REMEDIATIONS["CODEX_PLUGIN_MISSING"],
    ))
    checks.append(_check(
        "codex-skills",
        bool(setup["codexSkills"]["compatible"]),
        "Codex standalone skills are available",
        _REMEDIATIONS["CODEX_SKILLS_MISSING"],
    ))
    checks.append(_check(
        "claude-skills",
        bool(setup["claudeSkills"]["compatible"]),
        "Claude skills are available",
        _REMEDIATIONS["CLAUDE_SKILLS_MISSING"],
    ))
    checks.append(_check(
        "project-doctor",
        not doctor.issues,
        "project coordination state is clean" if not doctor.issues else "project doctor reported issues",
        "; ".join(_REMEDIATIONS.get(issue.code, issue.message) for issue in doctor.issues) or None,
    ))

    config = None
    try:
        config = load_config(root / ".agent-coordination/config.json")
        state = readiness(config)
        checks.append(_check(
            "readiness",
            state == "ready",
            f"project readiness is {state}",
            _REMEDIATIONS["CONFIG_BASELINE"],
        ))
        instruction_paths = config["rootInstructionPaths"]
        instruction_ok = bool(instruction_paths) and all(
            (root / path).is_file()
            and START_MARKER in (root / path).read_text(encoding="utf-8")
            and END_MARKER in (root / path).read_text(encoding="utf-8")
            for path in instruction_paths
        )
        checks.append(_check(
            "managed-instructions",
            instruction_ok,
            "managed P2S instruction markers are present",
            "Apply a reviewed setup plan to add or repair the managed instruction block.",
        ))
    except Exception as error:
        checks.append(_check("project-config", False, str(error), _REMEDIATIONS["INVALID_CONFIG"]))

    return {
        "ready": all(check["status"] == "PASS" for check in checks),
        "checks": checks,
        "issues": setup["issues"],
        "mutated": False,
        "claimCreated": False,
    }
