"""Construct read-only setup plans for P2S coordination."""

import json
from pathlib import Path
from typing import Any

from .config import default_config, load_config
from .errors import ConfigError
from .markers import END_MARKER, START_MARKER, upsert_marker
from .planning import FileMutation, MutationPlan


_ROOT_BLOCK = "P2S coordination instructions are managed by .agent-coordination."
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


def build_setup_plan(repo: Path, mode: str) -> MutationPlan:
    """Build a setup plan without modifying *repo*."""
    if mode not in {"new", "adopt", "repair"}:
        raise ValueError("mode must be new, adopt, or repair")
    repo = Path(repo)
    root_paths = [name for name in ("AGENTS.md", "CLAUDE.md") if (repo / name).is_file()]
    targets = ["AGENTS.md", "CLAUDE.md"] if mode == "new" else (root_paths or ["CLAUDE.md"])
    mutations: list[FileMutation] = []
    for relative_path in targets:
        path = repo / relative_path
        original = path.read_text(encoding="utf-8") if path.exists() else ""
        mutations.append(FileMutation.capture(repo, relative_path, upsert_marker(original, _ROOT_BLOCK)))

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
    if "CLAUDE.md" in targets and not config.get("rootInstructionPaths"):
        config["rootInstructionPaths"] = ["CLAUDE.md"]
    if guideline_path.is_file():
        config["documentRoutes"] = route_preview
    mutations.append(FileMutation.capture(repo, ".agent-coordination/config.json", _config_text(config)))

    for relative_path, initial in (
        (".agent-coordination/.gitignore", _RUNTIME_GITIGNORE),
        (".agent-coordination/ledger.md", _LEDGER),
    ):
        path = repo / relative_path
        if relative_path.endswith(".gitignore"):
            existing = path.read_text(encoding="utf-8") if path.exists() else ""
            lines = existing.splitlines()
            merged = existing if "runtime/" in lines else existing + ("" if not existing or existing.endswith("\n") else "\n") + initial
            mutations.append(FileMutation.capture(repo, relative_path, merged))
        elif not path.exists():
            mutations.append(FileMutation.capture(repo, relative_path, initial))

    metadata = {
        "mode": mode,
        "legacyState": config.get("legacy", {}).get("state"),
        "rootInstructionCandidates": root_paths,
        "documentIndexCandidates": document_candidates,
        "documentRoutePreview": route_preview,
        "verificationProfileCandidates": ["targeted-change", "contract-change", "repository-policy"],
        "markerPreview": f"{START_MARKER} ... {END_MARKER}",
        "unresolved": [],
        "configReplacementReason": replacement_reason,
    }
    return MutationPlan.create(repo, tuple(mutations), metadata)
