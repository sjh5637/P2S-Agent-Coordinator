"""Construct read-only setup plans for P2S coordination."""

import json
from pathlib import Path
from typing import Any

from .config import default_config, load_config, validate_config
from .errors import ConfigError
from .markers import END_MARKER, START_MARKER, upsert_marker
from .planning import FileMutation, MutationPlan


_LEDGER = "# P2S Coordination Ledger\n\n| Timestamp | Event | Details |\n| --- | --- | --- |\n"
_RUNTIME_GITIGNORE = "runtime/\n"


def _config_text(config: dict[str, Any]) -> str:
    return json.dumps(config, ensure_ascii=False, indent=2) + "\n"


def _default_for_mode(mode: str) -> dict[str, Any]:
    config = default_config()
    config["legacy"]["state"] = {"new": "p2s-active", "adopt": "transition", "repair": "legacy-active"}[mode]
    return config


def _routes() -> list[dict[str, Any]]:
    index = ["development_guidelines/developer_guidelines_index.md"]
    profiles = {
        "ui": "targeted-change", "domain-logic": "contract-change",
        "data-contract": "contract-change", "security-rule": "contract-change",
        "documentation": "repository-policy",
    }
    return [
        {"changeType": change_type, "pathGlobs": ["**"], "read": index,
         "verificationProfile": profile, "priority": 1, "updateWhen": "declared"}
        for change_type, profile in profiles.items()
    ]


def _root_block(state: str) -> str:
    return (
        "P2S coordination instructions are managed by .agent-coordination.\n"
        f"P2S mode: {state}.\n"
        "In PowerShell, set `$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\\bin\\p2s-coord.cmd'`.\n"
        "Before work, run `& $P2S --repo . context --path .`.\n"
        "For a new project, use the guided readiness flow or run `& $P2S --repo . selftest --json` before work.\n"
        "For code changes, apply the coordination start procedure automatically; for read-only checks, do not create a claim.\n"
        "After changes, run the configured verification commands and report failures with their remediation.\n"
        "The implementer must hand off completed or paused work with `& $P2S --repo . handoff`.\n"
        "Claude must consume the handoff with `& $P2S --repo . consume` and finalize it with "
        "`& $P2S --repo . finalize`."
    )


def _read_text_exact(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def _route_identity(route: dict[str, Any]) -> tuple[Any, ...]:
    return (
        route["changeType"],
        tuple(route["pathGlobs"]),
        tuple(route["read"]),
        route["priority"],
        route["updateWhen"],
        route["verificationProfile"],
    )


def _has_ledger_schema(data: bytes) -> bool:
    text = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    return all(
        required in text
        for required in (
            "# P2S Coordination Ledger",
            "| Timestamp | Event | Details |",
            "| --- | --- | --- |",
        )
    )


def build_setup_plan(repo: Path, mode: str) -> MutationPlan:
    """Build a setup plan without modifying *repo*."""
    if mode not in {"new", "adopt", "repair"}:
        raise ValueError("mode must be new, adopt, or repair")
    repo = Path(repo)
    root_paths = [name for name in ("AGENTS.md", "CLAUDE.md") if (repo / name).is_file()]
    targets = ["AGENTS.md", "CLAUDE.md"] if mode == "new" else (root_paths or ["CLAUDE.md"])
    mutations: list[FileMutation] = []

    config_path = repo / ".agent-coordination" / "config.json"
    replacement_reason = None
    try:
        config = load_config(config_path)
    except (ConfigError, OSError) as error:
        config = _default_for_mode(mode)
        replacement_reason = "missing" if not config_path.exists() else str(error)

    guidelines = "development_guidelines/developer_guidelines_index.md"
    guideline_path = repo / guidelines
    document_candidates = [guidelines] if guideline_path.is_file() else []
    route_preview = _routes() if document_candidates else []
    if mode == "adopt":
        config["legacy"]["state"] = "transition"
    elif mode == "new":
        config["legacy"]["state"] = "p2s-active"
    config["rootInstructionPaths"] = list(
        dict.fromkeys([*config["rootInstructionPaths"], *targets])
    )
    if guideline_path.is_file():
        routes = config["documentRoutes"]
        routes.extend(route_preview)
        validate_config(config)
        unique_routes: list[dict[str, Any]] = []
        identities: set[tuple[Any, ...]] = set()
        for route in routes:
            identity = _route_identity(route)
            if identity not in identities:
                unique_routes.append(route)
                identities.add(identity)
        config["documentRoutes"] = unique_routes
    validate_config(config)
    for relative_path in targets:
        path = repo / relative_path
        original = _read_text_exact(path) if path.exists() else ""
        mutations.append(
            FileMutation.capture(
                repo,
                relative_path,
                upsert_marker(original, _root_block(config["legacy"]["state"])),
            )
        )
    mutations.append(FileMutation.capture(repo, ".agent-coordination/config.json", _config_text(config)))

    for relative_path, initial in (
        (".agent-coordination/.gitignore", _RUNTIME_GITIGNORE),
        (".agent-coordination/ledger.md", _LEDGER),
    ):
        path = repo / relative_path
        if relative_path.endswith(".gitignore"):
            existing = _read_text_exact(path) if path.exists() else ""
            lines = existing.splitlines()
            merged = existing if "runtime/" in lines else existing + ("" if not existing or existing.endswith("\n") else "\n") + initial
            mutations.append(FileMutation.capture(repo, relative_path, merged))
        elif not path.exists():
            mutations.append(FileMutation.capture(repo, relative_path, initial))

    unresolved: list[str] = []
    if not root_paths:
        unresolved.append("missing root instructions: no AGENTS.md or CLAUDE.md detected")
    ledger_path = repo / ".agent-coordination" / "ledger.md"
    if ledger_path.exists() and not _has_ledger_schema(ledger_path.read_bytes()):
        unresolved.append("invalid ledger: required P2S ledger header/table missing")

    metadata = {
        "mode": mode,
        "legacyState": config.get("legacy", {}).get("state"),
        "rootInstructionCandidates": root_paths,
        "documentIndexCandidates": document_candidates,
        "documentRoutePreview": route_preview,
        "verificationProfileCandidates": ["targeted-change", "contract-change", "repository-policy"],
        "markerPreview": f"{START_MARKER} ... {END_MARKER}",
        "unresolved": unresolved,
        "configReplacementReason": replacement_reason,
    }
    return MutationPlan.create(repo, tuple(mutations), metadata)
