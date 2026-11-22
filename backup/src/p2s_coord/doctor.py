"""Bounded, read-only diagnostics for repository coordination state."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import subprocess

from .bounded_subprocess import OutputTooLarge, run_bounded
from . import __version__
from .claims import ClaimService
from .config import COORDINATION_VERSION, validate_config
from .configuration_service import readiness
from .errors import ConfigError, ConflictError, GitError
from .finalize_service import (_json, _read_handoff, _consume_metadata, _read_archive,
    _artifact_fingerprint, _ledger_text, _ledger_generation, _safe_ledger_archive,
    _reopen_generation, _ARCHIVE_MONTH, _LEDGER_HEADER)
from .handoff_service import _read_regular_bounded, _reject_linked_components
from .legacy import _children, _ledger_keys, detect_duplicate_keys, legacy_keys, _file_key
from .markers import remove_marker
from .paths import normalize_repo_path
from .state_store import ActiveIndexStore


_LIMIT = 1024 * 1024
_MAX_ARCHIVE_FILES = 4096
_MAX_CLAIMS = 20
_MAX_CLAIM_SCOPES = 4096
_MAX_DOCUMENTS = 256
_MAX_DOCUMENT_BYTES = 8 * _LIMIT
_MAX_HANDOFFS = 20
_ACTIVE_INDEX_TEMP = re.compile(r"\.active\.json\.[0-9a-f]{16}\.tmp")
_SETUP_CODES = {"INVALID_CONFIG", "VERSION_MISMATCH", "CONTEXT_BUDGET"}
_SETUP_CODES.update({
    "INSTALL_RUNTIME_MISSING",
    "INSTALL_RUNTIME_MISMATCH",
    "CODEX_PLUGIN_MISSING",
    "CODEX_PLUGIN_MISMATCH",
    "CODEX_SKILLS_MISSING",
    "CLAUDE_SKILLS_MISSING",
})
_READ_ERRORS = (ConfigError, ConflictError, GitError, OSError, ValueError,
                TypeError, OverflowError, RecursionError, OutputTooLarge)
_CLAIM_FIELDS = {"workKey", "owner", "ownerToken", "paths", "summary",
                 "baseHead", "claimedAt", "updatedAt", "expiresAt"}
_CLAUDE_SKILLS = (
    "p2s-coordination-setup",
    "p2s-coordination-start",
    "p2s-coordination-docs-route",
    "p2s-coordination-handoff",
    "p2s-coordination-consume",
    "p2s-coordination-doctor",
)
_CODEX_SKILLS = (
    "p2s-coordination-setup",
    "p2s-coordination-start",
    "p2s-coordination-docs-route",
    "p2s-coordination-handoff",
    "p2s-coordination-doctor",
)


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    path: str | None = None


@dataclass(frozen=True)
class DoctorResult:
    issues: tuple[Issue, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "issues", tuple(sorted(set(self.issues),
            key=lambda issue: (issue.code, issue.path or "", issue.message))))

    @property
    def exit_code(self) -> int:
        if any(issue.code in _SETUP_CODES for issue in self.issues):
            return 2
        return 1 if self.issues else 0

    def to_json(self) -> str:
        return json.dumps({"issues": [asdict(issue) for issue in self.issues]},
                          ensure_ascii=True, sort_keys=True)


def _read(path: Path) -> bytes:
    _reject_linked_components(path, "diagnostic input")
    return _read_regular_bounded(path, _LIMIT, "diagnostic input")


def _git(root: Path, *args: str) -> bytes:
    return run_bounded(["git", "--no-optional-locks", "-C", str(root),
                        "-c", "core.fsmonitor=false", *args],
                       stdout_limit=8 * _LIMIT).stdout


def _relative(root: Path, value: str) -> Path:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ConfigError("invalid relative path")
    windows = PureWindowsPath(value)
    portable = PurePosixPath(value.replace("\\", "/"))
    if windows.drive or windows.root or portable.is_absolute() or ".." in portable.parts:
        raise ConfigError("unsafe relative path")
    path = root.joinpath(*portable.parts)
    _reject_linked_components(path, "diagnostic input")
    return path


def _claim(root: Path, path: Path) -> dict:
    data = _json(_read(path), "claim", reject_duplicates=True)
    if not isinstance(data, dict) or set(data) not in (
        _CLAIM_FIELDS, _CLAIM_FIELDS | {"previousOwner", "reason"},
    ):
        raise ConfigError("invalid claim fields")
    service = ClaimService(root)
    for field in ("workKey", "owner", "ownerToken", "baseHead"):
        service._required(data.get(field), field)
    for field in ("summary", "previousOwner", "reason"):
        if field in data and not isinstance(data[field], str):
            raise ConfigError("invalid claim string")
    if path != service._claim_path(data["workKey"]):
        raise ConfigError("invalid claim filename")
    paths = data["paths"]
    if not isinstance(paths, list) or not paths:
        raise ConfigError("invalid claim paths")
    normalized = []
    for value in paths:
        _relative(root, value)
        normalized.append(normalize_repo_path(root, value, os.name == "nt"))
    if len(set(normalized)) != len(normalized):
        raise ConfigError("duplicate claim paths")
    for field in ("claimedAt", "updatedAt", "expiresAt"):
        service._validate_iso_timestamp(data[field], field)
    return dict(data, paths=normalized)


def _setup_root(environment_name: str, *default_parts: str) -> Path:
    configured = os.environ.get(environment_name)
    if configured:
        return Path(configured)
    return Path.home().joinpath(*default_parts)


def _setup_json(path: Path, field: str) -> dict | None:
    try:
        value = _json(_read(path), field, reject_duplicates=True)
        return value if isinstance(value, dict) else None
    except _READ_ERRORS:
        return None


def setup_diagnostics(repo: Path) -> dict[str, object]:
    """Report installation compatibility without modifying project or user state."""
    root = Path(repo).absolute()
    issues = list(run_doctor(root).issues)

    install_root = _setup_root("P2S_INSTALL_ROOT", ".p2s-agent-coordinator")
    current = _setup_json(install_root / "current.json", "installation pointer")
    installed_version = current.get("version") if current else None
    runtime_value = current.get("runtime") if current else None
    runtime_present = False
    if isinstance(installed_version, str) and isinstance(runtime_value, str):
        expected_runtime = install_root / "versions" / installed_version
        try:
            runtime_path = Path(runtime_value)
            _reject_linked_components(expected_runtime, "installed runtime")
            _reject_linked_components(runtime_path, "installed runtime")
            runtime_present = (
                expected_runtime.is_dir()
                and runtime_path.resolve(strict=True) == expected_runtime.resolve(strict=True)
            )
        except _READ_ERRORS:
            runtime_present = False
    runtime_compatible = runtime_present and installed_version == __version__
    if not runtime_present:
        issues.append(Issue("INSTALL_RUNTIME_MISSING", "Installed runtime pointer is missing or invalid."))
    elif not runtime_compatible:
        issues.append(Issue("INSTALL_RUNTIME_MISMATCH", "Installed runtime version does not match this package."))

    config_path = root / ".agent-coordination/config.json"
    config = _setup_json(config_path, "configuration")
    coordination_version = config.get("coordinationVersion") if config else None
    schema_version = config.get("schemaVersion") if config else None
    config_compatible = coordination_version == COORDINATION_VERSION and schema_version == 1
    readiness_state = None
    warnings: list[dict[str, str]] = []
    if config is not None:
        try:
            readiness_state = readiness(validate_config(config))
        except ConfigError:
            readiness_state = None
    if readiness_state == "baseline":
        warnings.append({
            "code": "CONFIG_BASELINE",
            "message": "Project coordination is installed but document routes or verification profiles still need review.",
        })

    plugin_root = _setup_root(
        "P2S_CODEX_PLUGIN_ROOT", ".codex", "plugins", "p2s-agent-coordination"
    )
    plugin = _setup_json(plugin_root / ".codex-plugin" / "plugin.json", "Codex plugin")
    plugin_present = plugin is not None
    plugin_version = plugin.get("version") if plugin else None
    plugin_compatible = (
        plugin_present
        and plugin.get("name") == "p2s-agent-coordination"
        and plugin_version == __version__
    )
    if not plugin_present:
        issues.append(Issue("CODEX_PLUGIN_MISSING", "Codex plugin manifest is missing or invalid."))
    elif not plugin_compatible:
        issues.append(Issue("CODEX_PLUGIN_MISMATCH", "Codex plugin version does not match this package."))

    skills_root = _setup_root("P2S_CLAUDE_SKILLS_ROOT", ".claude", "skills")
    missing_skills = []
    for skill in _CLAUDE_SKILLS:
        path = skills_root / skill / "SKILL.md"
        try:
            _read(path)
        except _READ_ERRORS:
            missing_skills.append(skill)
    skills_compatible = not missing_skills
    if missing_skills:
        issues.append(Issue("CLAUDE_SKILLS_MISSING", "One or more Claude role skills are missing."))

    codex_skills_root = _setup_root("P2S_CODEX_SKILLS_ROOT", ".agents", "skills")
    missing_codex_skills = []
    for skill in _CODEX_SKILLS:
        path = codex_skills_root / skill / "SKILL.md"
        try:
            _read(path)
        except _READ_ERRORS:
            missing_codex_skills.append(skill)
    codex_skills_compatible = not missing_codex_skills
    if missing_codex_skills:
        issues.append(Issue("CODEX_SKILLS_MISSING", "One or more Codex standalone skills are missing."))

    result = DoctorResult(tuple(issues))
    return {
        "mode": "setup",
        "runtime": {
            "packageVersion": __version__,
            "installedVersion": installed_version,
            "compatible": runtime_compatible,
        },
        "config": {
            "schemaVersion": schema_version,
            "coordinationVersion": coordination_version,
            "compatible": config_compatible,
            "readiness": readiness_state,
        },
        "codexPlugin": {
            "present": plugin_present,
            "version": plugin_version,
            "compatible": plugin_compatible,
        },
        "claudeSkills": {
            "missing": missing_skills,
            "compatible": skills_compatible,
        },
        "codexSkills": {
            "missing": missing_codex_skills,
            "compatible": codex_skills_compatible,
        },
        "issues": [asdict(issue) for issue in result.issues],
        "warnings": warnings,
        "exitCode": result.exit_code,
    }


def run_doctor(repo: Path) -> DoctorResult:
    """Inspect without repairing, publishing state, or acquiring any lock."""
    issues: list[Issue] = []
    root = Path(repo).absolute()

    def add(code: str, message: str, path: Path | None = None) -> None:
        relative = path.relative_to(root).as_posix() if path is not None else None
        issues.append(Issue(code, message, relative))

    try:
        _reject_linked_components(root, "repository")
        if not root.is_dir():
            raise ConfigError("repository missing")
    except _READ_ERRORS:
        return DoctorResult((Issue("INVALID_CONFIG", "Repository path is unavailable or unsafe."),))

    git_ok = True
    try:
        top = _git(root, "rev-parse", "--show-toplevel").decode("utf-8").strip()
        if Path(top).resolve() != root.resolve():
            raise ConfigError("not worktree root")
        _git(root, "rev-parse", "--verify", "HEAD")
    except (*_READ_ERRORS, subprocess.CalledProcessError):
        git_ok = False
        add("INVALID_CONFIG", "A Git worktree root with a valid HEAD is required.")

    config_path = root / ".agent-coordination/config.json"
    config = None
    try:
        config = _json(_read(config_path), "configuration", reject_duplicates=True)
        if not isinstance(config, dict):
            raise ConfigError("not config object")
        if config.get("coordinationVersion") != COORDINATION_VERSION:
            add(
                "VERSION_MISMATCH",
                f"Configuration coordinationVersion must be {COORDINATION_VERSION}.",
                config_path,
            )
        budget = config.get("outputBudget")
        if not isinstance(budget, dict) or type(budget.get("contextBytes")) is not int or budget["contextBytes"] != 8192:
            add("CONTEXT_BUDGET", "Configured contextBytes must be 8192.", config_path)
        validate_config(config)
    except _READ_ERRORS:
        add("INVALID_CONFIG", "Configuration is missing, unsafe, or invalid.", config_path)

    if isinstance(config, dict):
        roots = config.get("rootInstructionPaths", [])
        roots = roots if isinstance(roots, list) else []
        documents = list(roots)
        routes = config.get("documentRoutes", [])
        for route in routes if isinstance(routes, list) else []:
            if isinstance(route, dict) and isinstance(route.get("read"), list):
                documents.extend(route["read"])
        root_names = {name for name in roots if isinstance(name, str)}
        documents = list(dict.fromkeys(
            name for name in documents if isinstance(name, str)
        ))
        if len(documents) > _MAX_DOCUMENTS:
            add(
                "DIAGNOSTIC_LIMIT",
                "Configured document paths exceed the diagnostic limit.",
                config_path,
            )
            documents = documents[:_MAX_DOCUMENTS]
        document_bytes = 0
        for name in documents:
            path = config_path
            try:
                path = _relative(root, name)
                raw = _read(path)
                document_bytes += len(raw)
                if document_bytes > _MAX_DOCUMENT_BYTES:
                    add(
                        "DIAGNOSTIC_LIMIT",
                        "Configured documents exceed the total diagnostic byte limit.",
                        config_path,
                    )
                    break
                content = raw.decode("utf-8")
                if name in root_names and len(content.splitlines()) > 480:
                    add("ROOT_INSTRUCTION_BUDGET", "Root instructions exceed 480 lines.", path)
            except _READ_ERRORS:
                add("MISSING_DOCUMENT_ROUTE", "A configured document is missing or unsafe.", path)

    for name in ("AGENTS.md", "CLAUDE.md"):
        path = root / name
        try:
            _reject_linked_components(path, "root instructions")
            if path.exists():
                remove_marker(_read(path).decode("utf-8"))
        except _READ_ERRORS:
            add("MALFORMED_MARKER", "Root instructions contain invalid managed markers or cannot be read safely.", path)

    if git_ok:
        try:
            if _git(root, "ls-files", "-z", "--", ".agent-coordination/runtime"):
                add("TRACKED_RUNTIME", "Private runtime files are tracked by Git.", root / ".agent-coordination/runtime")
        except (*_READ_ERRORS, subprocess.CalledProcessError):
            add("INVALID_CONFIG", "Unable to inspect Git tracked runtime files.")

    def children(path: Path, code: str) -> list[Path]:
        try:
            return sorted(_children(path, "diagnostic collection"))
        except _READ_ERRORS:
            add(code, "Collection is unsafe, unreadable, or exceeds its limit.", path)
            return []

    runtime = root / ".agent-coordination/runtime"
    for path in children(runtime, "INTERRUPTED_WRITE"):
        if _ACTIVE_INDEX_TEMP.fullmatch(path.name):
            add(
                "INTERRUPTED_WRITE",
                "An interrupted Active Index write left a temporary file.",
                path,
            )

    claims: list[tuple[Path, dict]] = []
    work_keys: set[str] = set()
    scope_count = 0
    scope_limit_reported = False
    claim_directory = root / ".agent-coordination/runtime/claims"
    claim_paths = children(claim_directory, "INVALID_JSON")
    if len(claim_paths) > _MAX_CLAIMS:
        add(
            "DIAGNOSTIC_LIMIT",
            "Claim files exceed the Active Index diagnostic limit.",
            claim_directory,
        )
        claim_paths = claim_paths[:_MAX_CLAIMS]
    for path in claim_paths:
        try:
            if path.suffix != ".json":
                raise ConfigError("unexpected claim file")
            data = _claim(root, path)
            available_scopes = max(0, _MAX_CLAIM_SCOPES - scope_count)
            if len(data["paths"]) > available_scopes:
                if not scope_limit_reported:
                    add(
                        "DIAGNOSTIC_LIMIT",
                        "Claim scopes exceed the global diagnostic limit.",
                        claim_directory,
                    )
                    scope_limit_reported = True
                data = dict(data, paths=data["paths"][:available_scopes])
            scope_count += len(data["paths"])
            claims.append((path, data))
            work_keys.add(data["workKey"])
            if datetime.fromisoformat(data["expiresAt"].replace("Z", "+00:00")) <= datetime.now(UTC):
                add("STALE_CLAIM", "Claim has expired.", path)
            if git_ok:
                try:
                    base = data["baseHead"]
                    if re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", base) is None:
                        raise ConfigError("invalid base")
                    _git(root, "merge-base", "--is-ancestor", base, "HEAD")
                except (*_READ_ERRORS, subprocess.CalledProcessError):
                    add("BASE_HEAD_DIVERGED", "Claim base is not an ancestor of current HEAD.", path)
        except _READ_ERRORS:
            add("INVALID_JSON", "Claim JSON or persisted schema is invalid.", path)
    scopes = sorted(
        (PurePosixPath(scope).parts, claim["workKey"], path)
        for path, claim in claims
        for scope in claim["paths"]
    )
    prior_scopes: dict[tuple[str, ...], list[tuple[str, Path]]] = {}
    overlap_paths: set[Path] = set()
    for parts, work_key, path in scopes:
        prefixes = (parts[:length] for length in range(0, len(parts) + 1))
        for prefix in prefixes:
            if any(previous_key != work_key for previous_key, _ in prior_scopes.get(prefix, ())):
                overlap_paths.add(path)
                break
        prior_scopes.setdefault(parts, []).append((work_key, path))
    for path in overlap_paths:
        add("OVERLAPPING_CLAIM", "Distinct work claims have overlapping normalized paths.", path)

    handoffs = _check_handoffs(root, git_ok, add, children)
    work_keys.update(handoffs)
    archive_keys = _check_archives(root, add, children)
    active_keys = set()
    active = root / ".agent-coordination/runtime/active.json"
    try:
        _reject_linked_components(active, "active index")
        if active.exists():
            data = _json(_read(active), "active index", reject_duplicates=True)
            if not isinstance(data, dict) or set(data) != {"records"} or not isinstance(data["records"], list):
                raise ConfigError("invalid active index")
            store = ActiveIndexStore(root)
            seen = set()
            if len(data["records"]) > 20:
                add("INVALID_JSON", "Active index exceeds its record limit.", active)
            for record in data["records"][:4096]:
                try:
                    store._validate([record], persisted=True)
                    for scope in record["scope"]:
                        _relative(root, scope)
                    key = record["workKey"]
                    if key in seen:
                        raise ConfigError("duplicate active key")
                    seen.add(key)
                    active_keys.add(key)
                    handoff = handoffs.get(key)
                    if handoff is not None and (
                        record["lifecycleState"] != handoff["lifecycle"] or
                        record["verificationResult"] != handoff["verificationResult"]
                    ):
                        add("ACTIVE_HANDOFF_MISMATCH", "Active state disagrees with partial handoff.", root / f".agent-coordination/handoffs/{key}.md")
                    if key not in work_keys:
                        add("ORPHAN_ACTIVE_RECORD", "Active record has no corresponding handoff or claim.", active)
                    work_keys.add(key)
                except _READ_ERRORS:
                    add("INVALID_JSON", "Active record schema or timestamp is invalid.", active)
    except _READ_ERRORS:
        add("INVALID_JSON", "Active index JSON or schema is invalid.", active)

    for key, handoff in handoffs.items():
        if handoff["lifecycle"] != "handoff-pending" and key not in active_keys:
            add("ACTIVE_HANDOFF_MISMATCH", "Partial handoff has no active record.", root / f".agent-coordination/handoffs/{key}.md")

    try:
        duplicates = detect_duplicate_keys(root)
    except _READ_ERRORS:
        # Discovery is all-or-nothing; retain useful known keys after a bad entry.
        try:
            p2s_fallback_keys = work_keys | archive_keys
            duplicates = sorted(
                (legacy_keys(root) | _ledger_keys(root)) & p2s_fallback_keys
            )
        except _READ_ERRORS:
            duplicates = ()
            add("INVALID_CONFIG", "Legacy records cannot be inspected safely.")
    for key in duplicates:
        add("DUPLICATE_WORK_KEY", f"Work-Key {key} exists in both legacy and P2S records.")
    return DoctorResult(tuple(issues))


def _check_handoffs(root, git_ok, add, children):
    records = {}
    handoff_directory = root / ".agent-coordination/handoffs"
    handoff_paths = children(handoff_directory, "MALFORMED_HANDOFF")
    if len(handoff_paths) > _MAX_HANDOFFS:
        add(
            "DIAGNOSTIC_LIMIT",
            "Handoff files exceed the Active Index diagnostic limit.",
            handoff_directory,
        )
        handoff_paths = handoff_paths[:_MAX_HANDOFFS]
    for path in handoff_paths:
        try:
            key = _file_key(path, allow_generation=False)
            _reject_linked_components(path, "handoff")
            metadata, _, _, _ = _read_handoff(root, key)
            records[key] = metadata
            if git_ok and not _consume_metadata(root, metadata).snapshot_matches:
                add("SNAPSHOT_DRIFT", "Public working state differs from the handoff snapshot.", path)
        except (*_READ_ERRORS, subprocess.CalledProcessError):
            add("MALFORMED_HANDOFF", "Handoff JSON, schema, or snapshot is invalid or unreadable.", path)
    return records


def _check_archives(root, add, children):
    archives = {}
    archive_root = root / ".agent-coordination/archive"
    collections = []
    file_count = 0
    for month in children(archive_root, "ARCHIVE_LEDGER_MISMATCH"):
        if month.name != "legacy" and not _ARCHIVE_MONTH.fullmatch(month.name):
            add("ARCHIVE_LEDGER_MISMATCH", "Archive collection name is invalid.", month)
            continue
        paths = children(month, "ARCHIVE_LEDGER_MISMATCH")
        file_count += len(paths)
        if file_count > _MAX_ARCHIVE_FILES:
            add(
                "ARCHIVE_LEDGER_MISMATCH",
                "Archive collection exceeds its global file limit.",
                archive_root,
            )
            return set()
        collections.append((month, paths))
    for month, paths in collections:
        for path in paths:
            try:
                key = _file_key(path, allow_generation=month.name != "legacy")
                _reject_linked_components(path, "archive")
                if month.name == "legacy":
                    text = _read(path).decode("utf-8")
                    if not text.startswith("---\n"):
                        raise ConfigError("invalid candidate")
                    front, _ = text[4:].split("\n---\n", 1)
                    metadata = _json(front.encode("utf-8"), "legacy candidate", reject_duplicates=True)
                    if not isinstance(metadata, dict) or set(metadata) != {"schemaVersion", "workKey", "source", "migrationClassification"} or metadata["schemaVersion"] != 1 or metadata["workKey"] != key or metadata["migrationClassification"] != "terminal" or metadata["source"] not in {"AGENT_WORK_LOG.md", "AGENT_WORK_LEDGER.md", "AGENT_WORK_LOG.md + AGENT_WORK_LEDGER.md"}:
                        raise ConfigError("invalid candidate")
                    continue
                metadata, body = _read_archive(path, key)
                generation = _reopen_generation(metadata)
                expected = f"{key}.md" if generation == 0 else f"{key}.r{generation}.md"
                if path.name != expected or metadata["finalizeFingerprint"] != _artifact_fingerprint(metadata, body):
                    raise ConfigError("invalid archive identity")
                archives[path] = (key, generation, metadata)
            except _READ_ERRORS:
                add("INVALID_JSON", "Archive JSON, schema, or identity is invalid.", path)
    ledger = root / ".agent-coordination/ledger.md"
    rows = {}
    matched = set()
    try:
        _reject_linked_components(ledger, "ledger")
        text = _ledger_text(ledger)
        for line in text[len(_LEDGER_HEADER):].splitlines():
            if not line.strip():
                continue
            try:
                match = re.fullmatch(r"\| ([^|]+) \| finalized \| Work-Key=([A-Za-z0-9][A-Za-z0-9._-]{0,127}); (?:generation=([0-9]{1,3}); )?result=([^;|]+); archive=([^;|]+); evidence=([0-9a-f]{64}) \|", line)
                if match is None:
                    raise ConfigError("invalid ledger row")
                key = match.group(2)
                path = _safe_ledger_archive(root, key, line)
                generation = _ledger_generation(line)
                if key in rows or path not in archives:
                    raise ConfigError("ambiguous or missing archive")
                archived_key, archived_generation, metadata = archives[path]
                if (archived_key, archived_generation) != (key, generation) or metadata["finalizeFingerprint"] != match.group(6) or metadata["verificationResult"] != match.group(4) or metadata["finalizedAt"] != match.group(1):
                    raise ConfigError("ledger archive disagreement")
                rows[key] = path
                matched.add(path)
                history = metadata.get("reopenHistory", [])
                for index, event in enumerate(history):
                    previous = _relative(root, event["archive"])
                    prior = archives.get(previous)
                    if prior is None or prior[:2] != (key, index) or prior[2].get("reopenHistory", []) != history[:index]:
                        raise ConfigError("incomplete generation history")
                    matched.add(previous)
            except _READ_ERRORS:
                add("ARCHIVE_LEDGER_MISMATCH", "Ledger row does not identify one matching archive generation.", ledger)
    except _READ_ERRORS:
        add("ARCHIVE_LEDGER_MISMATCH", "Ledger is unsafe, unreadable, or invalid.", ledger)
    for path in archives.keys() - matched:
        add("MISSING_LEDGER_ROW", "Archive has no matching current ledger row or generation history.", path)
    return {key for key, _, _ in archives.values()}
