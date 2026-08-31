# P2S Agent Coordinator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Codex와 Claude Code가 같은 로컬 Git checkout에서 적은 시작 문맥으로 충돌을 피하고, Work-Key 단위 handoff를 Claude가 독립 검증한 뒤 정리할 수 있는 설치형 P2S 플러그인과 공용 CLI를 만든다.

**Architecture:** Python 표준 라이브러리 기반 `p2s-coord`가 프로젝트의 모든 협업 상태 변경을 담당하고, Codex·Claude 스킬은 역할별로 이 CLI를 호출하는 얇은 진입점으로 유지한다. 프로젝트에는 Git 추적 장기 기록과 Git ignore runtime을 분리하며, setup·migration·detach는 읽기 전용 계획과 plan-id 적용의 두 단계로 실행한다.

**Tech Stack:** Python 3.11+, 표준 라이브러리(`argparse`, `dataclasses`, `json`, `hashlib`, `pathlib`, `tempfile`, `subprocess`), pytest, PowerShell 7, Codex plugin manifest, Claude Code 사용자 범위 skills.

---

## 기준 문서와 구현 불변조건

- 설계 정본: `docs/specs/2026-08-31-p2s-agent-coordination-design.ko.md`
- 영문 동기화본: `docs/specs/2026-08-31-p2s-agent-coordination-design.md`
- runtime 의존성은 Python 표준 라이브러리만 허용한다. pytest는 개발 의존성이다.
- CLI가 협업 상태의 유일한 writer다.
- setup, migration, detach는 플래그 없이 실행하면 절대 파일을 수정하지 않는다.
- 일반 context는 8KB, Active Index 20건, summary 120자, 조건부 문서 3개 제한을 지킨다.
- 실제 `math_play`에는 모든 fixture와 Windows 종단 간 검증이 끝난 뒤 읽기 전용 adopt 계획만 실행한다.

## 목표 파일 구조

```text
P2S-Agent-Coordinator/
  .codex-plugin/
    plugin.json
  skills/
    p2s-coordination-setup/SKILL.md
    p2s-coordination-start/SKILL.md
    p2s-coordination-docs-route/SKILL.md
    p2s-coordination-handoff/SKILL.md
    p2s-coordination-doctor/SKILL.md
  templates/claude/skills/
    p2s-coordination-setup/SKILL.md
    p2s-coordination-start/SKILL.md
    p2s-coordination-docs-route/SKILL.md
    p2s-coordination-handoff/SKILL.md
    p2s-coordination-consume/SKILL.md
    p2s-coordination-doctor/SKILL.md
  src/p2s_coord/
    __init__.py
    __main__.py
    cli.py
    errors.py
    models.py
    config.py
    paths.py
    atomic.py
    git_facts.py
    planning.py
    markers.py
    setup_service.py
    state_store.py
    claims.py
    context_service.py
    routing.py
    snapshots.py
    handoff_service.py
    finalize_service.py
    legacy.py
    doctor.py
  scripts/
    install.ps1
    uninstall.ps1
  tests/
    conftest.py
    test_config.py
    test_paths.py
    test_atomic.py
    test_setup_plan.py
    test_markers.py
    test_claims.py
    test_context.py
    test_routing.py
    test_handoff.py
    test_finalize.py
    test_legacy.py
    test_doctor.py
    test_cli.py
    test_install_scripts.py
    fixtures/math_play_adopt/
  pyproject.toml
  README.md
```

각 모듈은 한 책임만 가진다. `cli.py`는 인자 파싱과 종료 코드만, service 모듈은 유스케이스만, `state_store.py`는 저장 형식만, `atomic.py`는 파일 일관성만 담당한다.

### Task 1: Git 저장소와 Python 패키지 기반

**Files:**
- Create: `.gitignore`
- Create: `pyproject.toml`
- Create: `src/p2s_coord/__init__.py`
- Create: `src/p2s_coord/__main__.py`
- Create: `tests/test_version.py`

- [ ] **Step 1: 저장소를 초기화하고 기존 명세를 첫 커밋 대상으로 확인**

Run:

```powershell
git init -b main
git status --short
```

Expected: `docs/`가 untracked로 표시되고 오류가 없다.

- [ ] **Step 2: 패키지 메타데이터와 테스트 설정 작성**

```toml
[build-system]
requires = ["setuptools>=75", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "p2s-agent-coordinator"
version = "1.0.0"
description = "Local-first Codex and Claude Code coordination"
requires-python = ">=3.11"
dependencies = []

[project.optional-dependencies]
test = ["pytest>=8.3,<9"]

[project.scripts]
p2s-coord = "p2s_coord.cli:main"

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
addopts = "-q"
```

```gitignore
__pycache__/
.pytest_cache/
*.pyc
.venv/
build/
dist/
*.egg-info/
```

- [ ] **Step 3: 버전 테스트를 먼저 작성**

```python
from p2s_coord import __version__


def test_package_version_matches_v1_contract() -> None:
    assert __version__ == "1.0.0"
```

- [ ] **Step 4: 테스트 실패 확인**

Run: `python -m pytest tests/test_version.py -q`  
Expected: FAIL with `ModuleNotFoundError: No module named 'p2s_coord'`.

- [ ] **Step 5: 최소 패키지 진입점 구현**

```python
# src/p2s_coord/__init__.py
__version__ = "1.0.0"
```

```python
# src/p2s_coord/__main__.py
from p2s_coord.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 6: 개발 의존성 설치와 테스트 통과 확인**

Run:

```powershell
python -m pip install -e ".[test]"
python -m pytest tests/test_version.py -q
```

Expected: `1 passed`.

- [ ] **Step 7: 커밋**

```powershell
git add .gitignore pyproject.toml src tests/test_version.py docs
git commit -m "chore: bootstrap p2s coordinator package"
```

### Task 2: 상태 타입과 설정 계약

**Files:**
- Create: `src/p2s_coord/errors.py`
- Create: `src/p2s_coord/models.py`
- Create: `src/p2s_coord/config.py`
- Create: `tests/test_config.py`

- [ ] **Step 1: 기본 설정과 잘못된 설정 테스트 작성**

```python
import json

import pytest

from p2s_coord.config import default_config, load_config
from p2s_coord.errors import ConfigError


def test_default_config_has_bounded_context_and_transition_state(tmp_path) -> None:
    config = default_config()
    assert config["schemaVersion"] == 1
    assert config["coordinationVersion"] == "1.0.0"
    assert config["legacy"]["state"] == "legacy-active"
    assert config["claimPolicy"]["defaultTtlMinutes"] == 120
    assert config["outputBudget"] == {
        "contextBytes": 8192,
        "activeRecordLimit": 20,
        "activeSummaryCharacters": 120,
        "conditionalDocumentLimit": 3,
    }


def test_load_config_rejects_absolute_project_path(tmp_path) -> None:
    path = tmp_path / "config.json"
    data = default_config()
    data["rootInstructionPaths"] = ["C:/private/CLAUDE.md"]
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="repository-relative"):
        load_config(path)
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_config.py -q`  
Expected: FAIL because `p2s_coord.config` and `p2s_coord.errors` do not exist.

- [ ] **Step 3: enum과 오류 타입 구현**

```python
# src/p2s_coord/errors.py
class P2SError(Exception):
    exit_code = 2


class ConfigError(P2SError):
    pass


class ConflictError(P2SError):
    exit_code = 1


class PlanChangedError(P2SError):
    exit_code = 1
```

```python
# src/p2s_coord/models.py
from dataclasses import dataclass, field
from enum import StrEnum


class LifecycleState(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    BLOCKED = "blocked"
    HANDOFF_PENDING = "handoff-pending"
    ARCHIVED = "archived"


class VerificationResult(StrEnum):
    UNVERIFIED = "unverified"
    PARTIAL = "partial"
    COMPLETE = "complete"
    ACCEPTED_NO_CHANGE = "accepted-no-change"
    SUPERSEDED = "superseded"


class MemoryDisposition(StrEnum):
    UPDATED = "updated"
    NOT_REQUIRED = "not-required"
    FAILED = "failed"


class LegacyState(StrEnum):
    LEGACY_ACTIVE = "legacy-active"
    TRANSITION = "transition"
    P2S_ACTIVE = "p2s-active"


@dataclass(frozen=True)
class WorkItem:
    item_id: str
    summary: str
    required: bool = True
    verification: VerificationResult = VerificationResult.UNVERIFIED
    evidence: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
```

- [ ] **Step 4: 기본 설정과 검증 구현**

```python
# src/p2s_coord/config.py
from __future__ import annotations

import json
from pathlib import Path, PurePath
from typing import Any

from p2s_coord.errors import ConfigError


def default_config() -> dict[str, Any]:
    return {
        "schemaVersion": 1,
        "coordinationVersion": "1.0.0",
        "rootInstructionPaths": [],
        "documentRoutes": [],
        "verificationProfiles": {
            "read-only": {"requiredCommands": []},
            "targeted-change": {"requiredCommands": []},
            "contract-change": {"requiredCommands": []},
            "repository-policy": {"requiredCommands": []},
        },
        "claimPolicy": {
            "requiredWhenFileCountAtLeast": 2,
            "requiredChangeTypes": [
                "domain-logic",
                "data-contract",
                "security-rule",
            ],
            "requiredWhenEstimatedMinutesAtLeast": 30,
            "defaultTtlMinutes": 120,
        },
        "memoryPolicy": "durable-decisions-only",
        "legacy": {"state": "legacy-active"},
        "outputBudget": {
            "contextBytes": 8192,
            "activeRecordLimit": 20,
            "activeSummaryCharacters": 120,
            "conditionalDocumentLimit": 3,
        },
    }


def _validate_relative_paths(values: list[str]) -> None:
    for value in values:
        path = PurePath(value)
        if path.is_absolute() or ".." in path.parts:
            raise ConfigError(f"project path must be repository-relative: {value}")


def validate_config(data: dict[str, Any]) -> None:
    if data.get("schemaVersion") != 1:
        raise ConfigError("unsupported schemaVersion")
    if data.get("coordinationVersion") != "1.0.0":
        raise ConfigError("unsupported coordinationVersion")
    _validate_relative_paths(list(data.get("rootInstructionPaths", [])))
    for route in data.get("documentRoutes", []):
        _validate_relative_paths(list(route.get("read", [])))
        profile = route.get("verificationProfile")
        if profile not in data.get("verificationProfiles", {}):
            raise ConfigError(f"unknown verification profile: {profile}")
    budget = data.get("outputBudget", {})
    if budget.get("contextBytes") != 8192:
        raise ConfigError("contextBytes must be 8192 in v1")
    if budget.get("activeRecordLimit") != 20:
        raise ConfigError("activeRecordLimit must be 20 in v1")


def load_config(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"invalid config: {exc}") from exc
    validate_config(data)
    return data
```

- [ ] **Step 5: 전체 설정 테스트 통과 확인**

Run: `python -m pytest tests/test_config.py -q`  
Expected: `2 passed`.

- [ ] **Step 6: 커밋**

```powershell
git add src/p2s_coord/errors.py src/p2s_coord/models.py src/p2s_coord/config.py tests/test_config.py
git commit -m "feat: define coordination config and state types"
```

### Task 3: 경로 정규화와 원자적 파일 쓰기

**Files:**
- Create: `src/p2s_coord/paths.py`
- Create: `src/p2s_coord/atomic.py`
- Create: `tests/test_paths.py`
- Create: `tests/test_atomic.py`

- [ ] **Step 1: Windows 경로와 디렉터리 겹침 테스트 작성**

```python
import pytest

from p2s_coord.errors import ConfigError
from p2s_coord.paths import normalize_repo_path, paths_overlap


def test_windows_comparison_normalizes_case_and_slashes(tmp_path) -> None:
    assert normalize_repo_path(tmp_path, "Lib\\Pages\\A.dart", True) == "lib/pages/a.dart"


def test_directory_claim_overlaps_descendant() -> None:
    assert paths_overlap("lib/pages", "lib/pages/a.dart")
    assert not paths_overlap("lib/page", "lib/pages/a.dart")


def test_parent_escape_is_rejected(tmp_path) -> None:
    with pytest.raises(ConfigError, match="outside repository"):
        normalize_repo_path(tmp_path, "../secret.txt", True)
```

- [ ] **Step 2: 원자적 JSON 쓰기 테스트 작성**

```python
import json

from p2s_coord.atomic import atomic_write_json


def test_atomic_write_json_replaces_complete_document(tmp_path) -> None:
    target = tmp_path / "state.json"
    target.write_text('{"old": true}', encoding="utf-8")
    atomic_write_json(target, {"new": True})
    assert json.loads(target.read_text(encoding="utf-8")) == {"new": True}
    assert list(tmp_path.glob("*.tmp")) == []
```

- [ ] **Step 3: 실패 확인**

Run: `python -m pytest tests/test_paths.py tests/test_atomic.py -q`  
Expected: FAIL because both modules are missing.

- [ ] **Step 4: 경로 정규화 구현**

```python
# src/p2s_coord/paths.py
from pathlib import Path

from p2s_coord.errors import ConfigError


def normalize_repo_path(root: Path, raw: str, case_insensitive: bool) -> str:
    resolved_root = root.resolve()
    candidate = (resolved_root / raw).resolve(strict=False)
    try:
        relative = candidate.relative_to(resolved_root).as_posix()
    except ValueError as exc:
        raise ConfigError(f"path is outside repository: {raw}") from exc
    return relative.casefold() if case_insensitive else relative


def paths_overlap(left: str, right: str) -> bool:
    left_parts = tuple(part for part in left.strip("/").split("/") if part)
    right_parts = tuple(part for part in right.strip("/").split("/") if part)
    common = min(len(left_parts), len(right_parts))
    return left_parts[:common] == right_parts[:common]
```

- [ ] **Step 5: 원자적 쓰기 구현**

```python
# src/p2s_coord/atomic.py
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
        text=True,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
```

- [ ] **Step 6: 테스트 통과 확인**

Run: `python -m pytest tests/test_paths.py tests/test_atomic.py -q`  
Expected: `4 passed`.

- [ ] **Step 7: 커밋**

```powershell
git add src/p2s_coord/paths.py src/p2s_coord/atomic.py tests/test_paths.py tests/test_atomic.py
git commit -m "feat: add safe path and atomic write primitives"
```

### Task 4: setup 계획, plan-id, marker 멱등성

**Files:**
- Create: `src/p2s_coord/planning.py`
- Create: `src/p2s_coord/markers.py`
- Create: `src/p2s_coord/setup_service.py`
- Create: `tests/test_setup_plan.py`
- Create: `tests/test_markers.py`

- [ ] **Step 1: marker 반복 적용과 계획 변경 거부 테스트 작성**

```python
from pathlib import Path

import pytest

from p2s_coord.errors import PlanChangedError
from p2s_coord.markers import upsert_marker
from p2s_coord.planning import FileMutation, apply_plan, create_plan


def test_marker_upsert_is_idempotent() -> None:
    source = "# Rules\n"
    body = "- run p2s-coord context\n"
    first = upsert_marker(source, body)
    second = upsert_marker(first, body)
    assert first == second
    assert first.count("P2S_AGENT_COORDINATION:START") == 1


def test_apply_plan_rejects_changed_target(tmp_path: Path) -> None:
    target = tmp_path / "AGENTS.md"
    target.write_text("before\n", encoding="utf-8")
    plan = create_plan([FileMutation(target, "after\n")])
    target.write_text("changed concurrently\n", encoding="utf-8")
    with pytest.raises(PlanChangedError, match="changed after planning"):
        apply_plan(plan)
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_setup_plan.py tests/test_markers.py -q`  
Expected: FAIL because planning and marker modules are missing.

- [ ] **Step 3: marker 함수 구현**

```python
# src/p2s_coord/markers.py
START = "<!-- P2S_AGENT_COORDINATION:START -->"
END = "<!-- P2S_AGENT_COORDINATION:END -->"


def upsert_marker(source: str, body: str) -> str:
    block = f"{START}\n{body.rstrip()}\n{END}"
    if START not in source and END not in source:
        separator = "" if source.endswith("\n") else "\n"
        return f"{source}{separator}\n{block}\n"
    if source.count(START) != 1 or source.count(END) != 1:
        raise ValueError("marker block is duplicated or malformed")
    prefix, remainder = source.split(START, 1)
    _, suffix = remainder.split(END, 1)
    return f"{prefix}{block}{suffix}"
```

- [ ] **Step 4: 해시 기반 계획 구현**

```python
# src/p2s_coord/planning.py
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from p2s_coord.atomic import atomic_write_text
from p2s_coord.errors import PlanChangedError


def _hash_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _current_bytes(path: Path) -> bytes:
    return path.read_bytes() if path.exists() else b""


@dataclass(frozen=True)
class FileMutation:
    path: Path
    after: str


@dataclass(frozen=True)
class PlannedMutation:
    path: Path
    before_hash: str
    after: str


@dataclass(frozen=True)
class MutationPlan:
    plan_id: str
    mutations: tuple[PlannedMutation, ...]
    metadata: dict[str, object]


def create_plan(
    mutations: list[FileMutation],
    metadata: dict[str, object] | None = None,
) -> MutationPlan:
    plan_metadata = metadata or {}
    planned = tuple(
        PlannedMutation(item.path, _hash_bytes(_current_bytes(item.path)), item.after)
        for item in sorted(mutations, key=lambda value: str(value.path))
    )
    payload = {
        "metadata": plan_metadata,
        "mutations": [
            {
            "path": str(item.path),
            "beforeHash": item.before_hash,
            "afterHash": _hash_bytes(item.after.encode("utf-8")),
            }
            for item in planned
        ],
    }
    plan_id = _hash_bytes(json.dumps(payload, sort_keys=True).encode("utf-8"))
    return MutationPlan(plan_id, planned, plan_metadata)


def apply_plan(plan: MutationPlan) -> None:
    for item in plan.mutations:
        if _hash_bytes(_current_bytes(item.path)) != item.before_hash:
            raise PlanChangedError(f"target changed after planning: {item.path}")
    for item in plan.mutations:
        atomic_write_text(item.path, item.after)
```

- [ ] **Step 5: setup discovery와 계획 생성 구현**

```python
# src/p2s_coord/setup_service.py
import json
from pathlib import Path

from p2s_coord.config import default_config, load_config
from p2s_coord.errors import ConfigError
from p2s_coord.markers import upsert_marker
from p2s_coord.planning import FileMutation, MutationPlan, create_plan


def build_setup_plan(repo: Path, mode: str) -> MutationPlan:
    if mode not in {"new", "adopt", "repair"}:
        raise ValueError(f"unsupported setup mode: {mode}")
    marker_body = (
        f"- P2S mode: {'transition' if mode == 'adopt' else 'p2s-active'}\n"
        "- Start: p2s-coord context --path <repo-path>\n"
        "- Implementer: p2s-coord handoff\n"
        "- Claude: p2s-coord consume, then finalize\n"
    )
    mutations: list[FileMutation] = []
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = repo / name
        if path.exists() or mode == "new":
            source = path.read_text(encoding="utf-8") if path.exists() else ""
            mutations.append(FileMutation(path, upsert_marker(source, marker_body)))
    config_path = repo / ".agent-coordination" / "config.json"
    config_replacement_reason: str | None = None
    if config_path.exists():
        try:
            config = load_config(config_path)
        except ConfigError as exc:
            config = default_config()
            config_replacement_reason = str(exc)
    else:
        config = default_config()
    if mode == "adopt":
        config["legacy"]["state"] = "transition"
    elif mode == "new":
        config["legacy"]["state"] = "p2s-active"
    if ((repo / "CLAUDE.md").exists() or mode == "new") and not config[
        "rootInstructionPaths"
    ]:
        config["rootInstructionPaths"] = ["CLAUDE.md"]
    index = repo / "development_guidelines" / "developer_guidelines_index.md"
    index_candidates = (
        ["development_guidelines/developer_guidelines_index.md"]
        if index.exists()
        else []
    )
    if index_candidates:
        config["documentRoutes"] = [
            {
                "changeType": change_type,
                "pathGlobs": ["**"],
                "read": index_candidates,
                "priority": 1,
                "updateWhen": "the selected project contract or guide changes",
                "verificationProfile": profile,
            }
            for change_type, profile in (
                ("ui", "targeted-change"),
                ("domain-logic", "contract-change"),
                ("data-contract", "contract-change"),
                ("security-rule", "contract-change"),
                ("documentation", "repository-policy"),
            )
        ]
    mutations.append(
        FileMutation(config_path, json.dumps(config, ensure_ascii=False, indent=2) + "\n")
    )
    mutations.append(
        FileMutation(repo / ".agent-coordination" / ".gitignore", "runtime/\n")
    )
    mutations.append(
        FileMutation(
            repo / ".agent-coordination" / "ledger.md",
            "# P2S Work Ledger\n\n| Work-Key | Result | Finalized | Archive |\n|---|---|---|---|\n",
        )
    )
    metadata = {
        "mode": mode,
        "legacyState": config["legacy"]["state"],
        "rootInstructionCandidates": config["rootInstructionPaths"],
        "documentIndexCandidates": index_candidates,
        "documentRoutePreview": config["documentRoutes"],
        "verificationProfileCandidates": list(config["verificationProfiles"]),
        "markerPreview": marker_body,
        "unresolved": not bool(config["rootInstructionPaths"]),
        "configReplacementReason": config_replacement_reason,
    }
    return create_plan(mutations, metadata)
```

- [ ] **Step 6: 테스트 통과 확인**

Run: `python -m pytest tests/test_setup_plan.py tests/test_markers.py -q`  
Expected: `2 passed`.

- [ ] **Step 7: 커밋**

```powershell
git add src/p2s_coord/planning.py src/p2s_coord/markers.py src/p2s_coord/setup_service.py tests/test_setup_plan.py tests/test_markers.py
git commit -m "feat: add reviewable setup plans"
```

### Task 5: Active Index와 claim 생명주기

**Files:**
- Modify: `src/p2s_coord/atomic.py`
- Create: `src/p2s_coord/state_store.py`
- Create: `src/p2s_coord/claims.py`
- Create: `tests/test_claims.py`

- [ ] **Step 1: 인덱스 제한과 겹치는 claim 테스트 작성**

```python
from datetime import UTC, datetime, timedelta

import pytest

from p2s_coord.claims import ClaimRequest, ClaimService
from p2s_coord.errors import ConflictError


def request(key: str, path: str) -> ClaimRequest:
    now = datetime.now(UTC)
    return ClaimRequest(
        work_key=key,
        owner="codex",
        paths=[path],
        summary=key,
        base_head="a" * 40,
        now=now,
        expires_at=now + timedelta(minutes=120),
    )


def test_overlapping_directory_claim_is_rejected(tmp_path) -> None:
    service = ClaimService(tmp_path, case_insensitive=True)
    service.claim(request("first", "lib/pages"))
    with pytest.raises(ConflictError, match="first"):
        service.claim(request("second", "lib/pages/a.dart"))


def test_twenty_first_active_work_is_rejected(tmp_path) -> None:
    service = ClaimService(tmp_path, case_insensitive=True)
    for index in range(20):
        service.claim(request(f"work-{index}", f"lib/{index}.dart"))
    with pytest.raises(ConflictError, match="20"):
        service.claim(request("overflow", "lib/overflow.dart"))
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_claims.py -q`  
Expected: FAIL because claim and state-store modules are missing.

- [ ] **Step 3: 배타 lock과 신규 JSON 생성 함수 추가**

```python
# append to src/p2s_coord/atomic.py
from contextlib import contextmanager
from collections.abc import Iterator


@contextmanager
def exclusive_lock(path: Path) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise RuntimeError(f"state lock is busy: {path}") from exc
    try:
        os.close(descriptor)
        yield
    finally:
        path.unlink(missing_ok=True)


def create_json_exclusive(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())
```

- [ ] **Step 4: Active Index 저장소 구현**

```python
# src/p2s_coord/state_store.py
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from p2s_coord.atomic import atomic_write_json, exclusive_lock
from p2s_coord.errors import ConflictError


class StateStore:
    def __init__(self, repo: Path) -> None:
        self.runtime = repo / ".agent-coordination" / "runtime"
        self.active_path = self.runtime / "active.json"
        self.lock_path = self.runtime / "locks" / "active.lock"

    def load(self) -> list[dict[str, Any]]:
        if not self.active_path.exists():
            return []
        payload = json.loads(self.active_path.read_text(encoding="utf-8"))
        return list(payload.get("records", []))

    def append(self, record: dict[str, Any]) -> None:
        with exclusive_lock(self.lock_path):
            records = self.load()
            if len(records) >= 20:
                raise ConflictError("Active Index already contains 20 records")
            records.append(record)
            atomic_write_json(self.active_path, {"records": records})

    def replace_records(self, records: list[dict[str, Any]]) -> None:
        if len(records) > 20:
            raise ConflictError("Active Index cannot exceed 20 records")
        atomic_write_json(self.active_path, {"records": records})
```

- [ ] **Step 5: claim service 구현**

```python
# src/p2s_coord/claims.py
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from p2s_coord.atomic import atomic_write_json, exclusive_lock
from p2s_coord.errors import ConflictError
from p2s_coord.paths import normalize_repo_path, paths_overlap
from p2s_coord.state_store import StateStore


@dataclass(frozen=True)
class ClaimRequest:
    work_key: str
    owner: str
    paths: list[str]
    summary: str
    base_head: str
    now: datetime
    expires_at: datetime


class ClaimService:
    def __init__(self, repo: Path, case_insensitive: bool) -> None:
        self.repo = repo
        self.case_insensitive = case_insensitive
        self.store = StateStore(repo)
        self.claim_dir = repo / ".agent-coordination" / "runtime" / "claims"

    def _claim_files(self) -> list[Path]:
        return sorted(self.claim_dir.glob("*.json")) if self.claim_dir.exists() else []

    def claim(self, request: ClaimRequest) -> str:
        import json

        normalized = [
            normalize_repo_path(self.repo, value, self.case_insensitive)
            for value in request.paths
        ]
        token = secrets.token_urlsafe(24)
        digest = hashlib.sha256(request.work_key.encode("utf-8")).hexdigest()
        claim_path = self.claim_dir / f"{digest}.json"
        payload = {
            "workKey": request.work_key,
            "owner": request.owner,
            "ownerToken": token,
            "paths": normalized,
            "baseHead": request.base_head,
            "claimedAt": request.now.isoformat(),
            "expiresAt": request.expires_at.isoformat(),
        }
        with exclusive_lock(self.store.lock_path):
            records = self.store.load()
            if len(records) >= 20:
                raise ConflictError("Active Index already contains 20 records")
            for path in self._claim_files():
                existing = json.loads(path.read_text(encoding="utf-8"))
                if existing["workKey"] == request.work_key:
                    raise ConflictError(f"Work-Key already claimed: {request.work_key}")
                if any(
                    paths_overlap(left, right)
                    for left in existing["paths"]
                    for right in normalized
                ):
                    raise ConflictError(
                        f"claim overlaps Work-Key {existing['workKey']}: "
                        f"{existing['paths']}"
                    )
            record = {
                "workKey": request.work_key,
                "lifecycleState": "active",
                "verificationResult": "unverified",
                "owner": request.owner,
                "scope": normalized,
                "baseHead": request.base_head,
                "claimedAt": request.now.isoformat(),
                "expiresAt": request.expires_at.isoformat(),
                "summary": request.summary[:120],
                "itemCounts": {"total": 1, "terminal": 0},
            }
            atomic_write_json(claim_path, payload)
            try:
                atomic_write_json(self.store.active_path, {"records": records + [record]})
            except Exception:
                claim_path.unlink(missing_ok=True)
                raise
        return token

    def _path_for_key(self, work_key: str) -> Path:
        digest = hashlib.sha256(work_key.encode("utf-8")).hexdigest()
        return self.claim_dir / f"{digest}.json"

    def has_claim(self, work_key: str) -> bool:
        return self._path_for_key(work_key).exists()

    def public_metadata(self, work_key: str) -> dict[str, object]:
        import json

        payload = json.loads(
            self._path_for_key(work_key).read_text(encoding="utf-8")
        )
        return {
            key: value
            for key, value in payload.items()
            if key != "ownerToken"
        }

    def validate_owner_token(self, work_key: str, token: str) -> None:
        import json

        payload = json.loads(
            self._path_for_key(work_key).read_text(encoding="utf-8")
        )
        if not secrets.compare_digest(payload["ownerToken"], token):
            raise ConflictError("owner token does not match")

    def release(self, work_key: str, token: str) -> None:
        import json

        path = self._path_for_key(work_key)
        with exclusive_lock(self.store.lock_path):
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not secrets.compare_digest(payload["ownerToken"], token):
                raise ConflictError("owner token does not match")
            records = [
                record for record in self.store.load()
                if record["workKey"] != work_key
            ]
            atomic_write_json(self.store.active_path, {"records": records})
            path.unlink()

    def release_to_handoff(self, work_key: str, token: str) -> None:
        import json

        path = self._path_for_key(work_key)
        with exclusive_lock(self.store.lock_path):
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not secrets.compare_digest(payload["ownerToken"], token):
                raise ConflictError("owner token does not match")
            records = self.store.load()
            matched = False
            for record in records:
                if record["workKey"] == work_key:
                    record["lifecycleState"] = "handoff-pending"
                    record["verificationResult"] = "unverified"
                    matched = True
            if not matched:
                raise ConflictError("claim has no matching Active Index record")
            atomic_write_json(self.store.active_path, {"records": records})
            path.unlink()

    def retain_for_handoff(
        self,
        work_key: str,
        token: str,
        lifecycle: str,
    ) -> None:
        if lifecycle not in {"blocked", "paused"}:
            raise ConflictError("--keep-claim requires blocked or paused lifecycle")
        self.validate_owner_token(work_key, token)
        with exclusive_lock(self.store.lock_path):
            records = self.store.load()
            for record in records:
                if record["workKey"] == work_key:
                    record["lifecycleState"] = lifecycle
            atomic_write_json(self.store.active_path, {"records": records})

    def renew(self, work_key: str, token: str, expires_at: datetime) -> None:
        import json

        path = self._path_for_key(work_key)
        with exclusive_lock(self.store.lock_path):
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not secrets.compare_digest(payload["ownerToken"], token):
                raise ConflictError("owner token does not match")
            payload["expiresAt"] = expires_at.isoformat()
            atomic_write_json(path, payload)
            records = self.store.load()
            for record in records:
                if record["workKey"] == work_key:
                    record["expiresAt"] = expires_at.isoformat()
            atomic_write_json(self.store.active_path, {"records": records})

    def takeover(
        self,
        work_key: str,
        new_owner: str,
        reason: str,
        expires_at: datetime,
    ) -> str:
        import json

        if not reason.strip():
            raise ValueError("takeover reason is required")
        path = self._path_for_key(work_key)
        token = secrets.token_urlsafe(24)
        with exclusive_lock(self.store.lock_path):
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["previousOwner"] = payload["owner"]
            payload["owner"] = new_owner
            payload["ownerToken"] = token
            payload["takeoverReason"] = reason
            payload["expiresAt"] = expires_at.isoformat()
            atomic_write_json(path, payload)
        return token
```

- [ ] **Step 6: renew, release, takeover 테스트와 구현**

```python
def test_release_requires_owner_token(tmp_path) -> None:
    service = ClaimService(tmp_path, case_insensitive=True)
    token = service.claim(request("one", "lib/a.dart"))
    with pytest.raises(ConflictError, match="owner token"):
        service.release("one", "wrong")
    service.release("one", token)
    assert service.store.load() == []


def test_takeover_records_previous_owner_and_reason(tmp_path) -> None:
    import json

    service = ClaimService(tmp_path, case_insensitive=True)
    service.claim(request("one", "lib/a.dart"))
    expires = datetime.now(UTC) + timedelta(minutes=120)
    service.takeover("one", "claude", "owner unavailable", expires)
    payload = json.loads(service._path_for_key("one").read_text(encoding="utf-8"))
    assert payload["previousOwner"] == "codex"
    assert payload["owner"] == "claude"
    assert payload["takeoverReason"] == "owner unavailable"


def test_expired_claim_remains_until_explicit_release(tmp_path) -> None:
    service = ClaimService(tmp_path, case_insensitive=True)
    now = datetime.now(UTC)
    expired = ClaimRequest(
        work_key="stale",
        owner="codex",
        paths=["lib/stale.dart"],
        summary="stale",
        base_head="a" * 40,
        now=now - timedelta(minutes=121),
        expires_at=now - timedelta(minutes=1),
    )
    service.claim(expired)
    assert service._path_for_key("stale").exists()


def test_has_claim_is_exact_by_work_key(tmp_path) -> None:
    service = ClaimService(tmp_path, case_insensitive=True)
    service.claim(request("one", "lib/a.dart"))
    assert service.has_claim("one") is True
    assert service.has_claim("two") is False


def test_release_to_handoff_preserves_discoverable_pending_record(tmp_path) -> None:
    service = ClaimService(tmp_path, case_insensitive=True)
    token = service.claim(request("one", "lib/a.dart"))
    service.release_to_handoff("one", token)
    assert service.has_claim("one") is False
    assert service.store.load()[0]["lifecycleState"] == "handoff-pending"
```

- [ ] **Step 7: 테스트 통과 확인**

Run: `python -m pytest tests/test_claims.py tests/test_atomic.py -q`  
Expected: all claim, token, stale, takeover, index-limit, and atomic-write tests PASS.

- [ ] **Step 8: 커밋**

```powershell
git add src/p2s_coord/atomic.py src/p2s_coord/state_store.py src/p2s_coord/claims.py tests/test_claims.py
git commit -m "feat: add active index and atomic claims"
```

### Task 6: Git 사실 수집과 제한된 context

**Files:**
- Create: `src/p2s_coord/git_facts.py`
- Create: `src/p2s_coord/context_service.py`
- Create: `tests/conftest.py`
- Create: `tests/test_context.py`

- [ ] **Step 1: 임시 Git 저장소 fixture 작성**

```python
# tests/conftest.py
import subprocess
from pathlib import Path

import pytest


def run_git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return completed.stdout.strip()


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    run_git(tmp_path, "init", "-b", "main")
    run_git(tmp_path, "config", "user.email", "p2s-test@example.invalid")
    run_git(tmp_path, "config", "user.name", "P2S Test")
    (tmp_path / "README.md").write_text("fixture\n", encoding="utf-8")
    run_git(tmp_path, "add", "README.md")
    run_git(tmp_path, "commit", "-m", "fixture")
    return tmp_path
```

- [ ] **Step 2: context 출력 예산 테스트 작성**

```python
from p2s_coord.config import default_config
from p2s_coord.context_service import build_context


def test_context_lists_root_instructions_without_reading_body(git_repo) -> None:
    secret = "BODY_THAT_MUST_NOT_BE_PRINTED"
    (git_repo / "CLAUDE.md").write_text(secret, encoding="utf-8")
    config = default_config()
    config["rootInstructionPaths"] = ["CLAUDE.md"]
    output = build_context(git_repo, config)
    assert "READ ALWAYS" in output
    assert "CLAUDE.md" in output
    assert secret not in output
    assert len(output.encode("utf-8")) <= 8192
```

- [ ] **Step 3: 실패 확인**

Run: `python -m pytest tests/test_context.py -q`  
Expected: FAIL because context and Git-facts modules are missing.

- [ ] **Step 4: Git 사실 수집 구현**

```python
# src/p2s_coord/git_facts.py
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return result.stdout.rstrip("\r\n")


@dataclass(frozen=True)
class GitFacts:
    head: str
    status_lines: tuple[str, ...]


def collect_git_facts(repo: Path) -> GitFacts:
    head = _git(repo, "rev-parse", "HEAD")
    status = _git(repo, "status", "--short")
    lines = tuple(line for line in status.splitlines() if line)
    return GitFacts(head=head, status_lines=lines)
```

- [ ] **Step 5: context renderer 구현**

```python
# src/p2s_coord/context_service.py
from pathlib import Path
from typing import Any

from p2s_coord.git_facts import collect_git_facts
from p2s_coord.paths import paths_overlap
from p2s_coord.state_store import StateStore


def build_context(
    repo: Path,
    config: dict[str, Any],
    paths: list[str] | None = None,
    work_key: str | None = None,
) -> str:
    facts = collect_git_facts(repo)
    records = StateStore(repo).load()[:20]
    if paths:
        records = [
            record
            for record in records
            if any(
                paths_overlap(scope, requested)
                for scope in record["scope"]
                for requested in paths
            )
        ]
    if work_key:
        records = [record for record in records if record["workKey"] == work_key]
    lines = ["READ ALWAYS"]
    lines.extend(f"- {path}" for path in config["rootInstructionPaths"])
    lines.extend(["", f"HEAD {facts.head}", "GIT STATUS"])
    lines.extend(f"- {line}" for line in facts.status_lines[:40])
    lines.extend(["", "ACTIVE WORK"])
    for record in records:
        lines.append(
            f"- {record['workKey']} [{record['lifecycleState']}] "
            f"{record['summary'][:120]}"
        )
    if work_key:
        handoff = repo / ".agent-coordination" / "handoffs" / f"{work_key}.md"
        if handoff.exists():
            lines.extend(["", "SELECTED HANDOFF", handoff.read_text(encoding="utf-8")[:2048]])
    output = "\n".join(lines).rstrip() + "\n"
    limit = int(config["outputBudget"]["contextBytes"])
    encoded = output.encode("utf-8")
    if len(encoded) > limit:
        output = encoded[: limit - 32].decode("utf-8", errors="ignore")
        output += "\n[output truncated by budget]\n"
    return output
```

- [ ] **Step 6: context 경로 필터와 Work-Key 상세 조회 테스트 추가**

```python
from pathlib import Path


def test_plain_context_never_reads_archive(git_repo, monkeypatch) -> None:
    archive = git_repo / ".agent-coordination" / "archive" / "2026-08" / "old.md"
    archive.parent.mkdir(parents=True)
    archive.write_text("ARCHIVE_BODY", encoding="utf-8")
    opened: list[Path] = []
    original = Path.read_text

    def recording_read(path: Path, *args, **kwargs):
        opened.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", recording_read)
    build_context(git_repo, default_config())
    assert archive not in opened


def test_work_key_context_opens_only_selected_handoff(git_repo) -> None:
    handoffs = git_repo / ".agent-coordination" / "handoffs"
    handoffs.mkdir(parents=True)
    (handoffs / "one.md").write_text("ONE", encoding="utf-8")
    (handoffs / "two.md").write_text("TWO", encoding="utf-8")
    output = build_context(git_repo, default_config(), work_key="one")
    assert "ONE" in output
    assert "TWO" not in output
```

- [ ] **Step 7: 테스트 통과 확인과 커밋**

Run: `python -m pytest tests/test_context.py -q`  
Expected: context body, budget, path-filter, Work-Key, and forbidden-read tests PASS.

```powershell
git add src/p2s_coord/git_facts.py src/p2s_coord/context_service.py tests/conftest.py tests/test_context.py
git commit -m "feat: add bounded coordination context"
```

### Task 7: 문서 라우팅과 위험 기반 검증 profile

**Files:**
- Create: `src/p2s_coord/routing.py`
- Create: `tests/test_routing.py`

- [ ] **Step 1: 결정론적 라우팅 테스트 작성**

```python
from p2s_coord.routing import route_documents


def test_route_uses_type_path_priority_and_three_document_limit() -> None:
    config = {
        "rootInstructionPaths": ["CLAUDE.md"],
        "outputBudget": {"conditionalDocumentLimit": 3},
        "documentRoutes": [
            {
                "changeType": "ui",
                "pathGlobs": ["lib/pages/teacher/**"],
                "read": ["docs/ui/a.md", "docs/ui/b.md", "docs/ui/c.md", "docs/ui/d.md"],
                "priority": 10,
                "updateWhen": "shared UI contract changes",
                "verificationProfile": "targeted-change",
            }
        ],
    }
    result = route_documents(
        config,
        change_type="ui",
        intent="학생 상세 카드 수정",
        paths=["lib/pages/teacher/student_detail.dart"],
    )
    assert result.read_always == ("CLAUDE.md",)
    assert result.read_now == ("docs/ui/a.md", "docs/ui/b.md", "docs/ui/c.md")
    assert result.verification_profile == "targeted-change"
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_routing.py -q`  
Expected: FAIL because routing module is missing.

- [ ] **Step 3: 라우터 구현**

```python
# src/p2s_coord/routing.py
from dataclasses import dataclass
from fnmatch import fnmatch
from typing import Any


@dataclass(frozen=True)
class RouteResult:
    read_always: tuple[str, ...]
    read_now: tuple[str, ...]
    update_when: tuple[str, ...]
    verification_profile: str
    rationale: str


def route_documents(
    config: dict[str, Any],
    change_type: str,
    intent: str,
    paths: list[str],
) -> RouteResult:
    matches = []
    for route in config.get("documentRoutes", []):
        if route["changeType"] != change_type:
            continue
        globs = route.get("pathGlobs", [])
        if globs and not any(fnmatch(path, pattern) for path in paths for pattern in globs):
            continue
        matches.append(route)
    matches.sort(key=lambda item: (-int(item.get("priority", 0)), item["read"]))
    limit = int(config["outputBudget"]["conditionalDocumentLimit"])
    documents: list[str] = []
    updates: list[str] = []
    profile = "read-only"
    for route in matches:
        profile = route["verificationProfile"]
        updates.append(route["updateWhen"])
        for document in route["read"]:
            if document not in documents and len(documents) < limit:
                documents.append(document)
    return RouteResult(
        read_always=tuple(config.get("rootInstructionPaths", [])),
        read_now=tuple(documents),
        update_when=tuple(dict.fromkeys(updates)),
        verification_profile=profile,
        rationale=f"{change_type}: {intent}",
    )
```

- [ ] **Step 4: verification profile 검증 추가**

```python
def test_profile_evidence_requires_command_exit_code_and_time() -> None:
    profile = {"requiredCommands": ["python -m pytest"]}
    ok, failures = validate_profile_evidence(
        profile,
        [{"command": "python -m pytest", "exitCode": 1, "executedAt": "2026-08-31T00:00:00Z"}],
    )
    assert ok is False
    assert failures == ("failed: python -m pytest",)


def test_profile_evidence_reports_missing_command() -> None:
    ok, failures = validate_profile_evidence(
        {"requiredCommands": ["python -m pytest"]},
        [],
    )
    assert ok is False
    assert failures == ("missing: python -m pytest",)
```

```python
def validate_profile_evidence(
    profile: dict[str, object],
    evidence: list[dict[str, object]],
) -> tuple[bool, tuple[str, ...]]:
    by_command = {str(item["command"]): item for item in evidence}
    failures: list[str] = []
    for command in profile.get("requiredCommands", []):
        record = by_command.get(str(command))
        if record is None:
            failures.append(f"missing: {command}")
            continue
        if "executedAt" not in record or "exitCode" not in record:
            failures.append(f"incomplete: {command}")
            continue
        if int(record["exitCode"]) != 0:
            failures.append(f"failed: {command}")
    return not failures, tuple(failures)
```

- [ ] **Step 5: 전체 라우팅 테스트 통과와 커밋**

Run: `python -m pytest tests/test_routing.py -q`  
Expected: route priority, max-three, no-match, and profile-evidence tests PASS.

```powershell
git add src/p2s_coord/routing.py tests/test_routing.py
git commit -m "feat: add deterministic document routing"
```

### Task 8: 항목화된 handoff와 파일 해시 스냅샷

**Files:**
- Create: `src/p2s_coord/snapshots.py`
- Create: `src/p2s_coord/handoff_service.py`
- Create: `tests/test_handoff.py`

- [ ] **Step 1: handoff 스냅샷 테스트 작성**

```python
import hashlib
import json

from p2s_coord.handoff_service import create_handoff


def test_handoff_captures_item_status_and_changed_file_hash(git_repo) -> None:
    source = git_repo / "lib" / "a.txt"
    source.parent.mkdir()
    source.write_text("changed\n", encoding="utf-8")
    report = git_repo / "report.json"
    report.write_text(
        json.dumps(
            {
                "lifecycleState": "handoff-pending",
                "summary": "change a",
                "items": [
                    {
                        "id": "item-1",
                        "summary": "change a",
                        "required": True,
                        "verification": "unverified",
                    }
                ],
                "tests": [{"command": "python -m pytest", "exitCode": 0}],
                "risks": [],
                "documentImpact": [],
                "memoryCandidate": False,
                "memoryReasons": [],
                "verificationProfile": "targeted-change",
            }
        ),
        encoding="utf-8",
    )
    handoff = create_handoff(git_repo, "change-a", report)
    metadata = json.loads(handoff.read_text(encoding="utf-8").split("---", 2)[1])
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    assert metadata["snapshot"]["files"]["lib/a.txt"]["sha256"] == expected
    assert metadata["items"][0]["id"] == "item-1"
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_handoff.py -q`  
Expected: FAIL because snapshot and handoff modules are missing.

- [ ] **Step 3: 변경 파일 스냅샷 구현**

```python
# src/p2s_coord/snapshots.py
from __future__ import annotations

import hashlib
from pathlib import Path

from p2s_coord.git_facts import _git


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture_snapshot(repo: Path) -> dict[str, object]:
    head = _git(repo, "rev-parse", "HEAD")
    raw = _git(repo, "status", "--porcelain=v1")
    files: dict[str, dict[str, str]] = {}
    for entry in raw.splitlines():
        if not entry:
            continue
        code = entry[:2]
        path_text = entry[3:]
        if " -> " in path_text:
            old_path, new_path = path_text.split(" -> ", 1)
            paths = (old_path, new_path)
        else:
            paths = (path_text,)
        for relative in paths:
            path = repo / relative
            files[relative.replace("\\", "/")] = {
                "classification": code,
                "sha256": _sha256(path) if path.is_file() else "missing",
            }
    return {"head": head, "files": files}
```

- [ ] **Step 4: report schema와 Markdown handoff 구현**

```python
# src/p2s_coord/handoff_service.py
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from p2s_coord.atomic import atomic_write_text
from p2s_coord.snapshots import capture_snapshot


REQUIRED_REPORT_KEYS = {
    "lifecycleState",
    "summary",
    "items",
    "tests",
    "risks",
    "documentImpact",
    "memoryCandidate",
    "memoryReasons",
    "verificationProfile",
}


def create_handoff(
    repo: Path,
    work_key: str,
    report_path: Path,
    claim_metadata: dict[str, object] | None = None,
) -> Path:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    missing = REQUIRED_REPORT_KEYS - report.keys()
    if missing:
        raise ValueError(f"handoff report missing fields: {sorted(missing)}")
    if not report["items"]:
        raise ValueError("handoff requires at least one item")
    snapshot = capture_snapshot(repo)
    claim = claim_metadata or {}
    metadata = {
        "schemaVersion": 1,
        "workKey": work_key,
        "recordedAt": datetime.now(UTC).isoformat(),
        "lifecycleState": report["lifecycleState"],
        "verificationResult": "unverified",
        "items": report["items"],
        "tests": report["tests"],
        "risks": report["risks"],
        "documentImpact": report["documentImpact"],
        "memoryCandidate": report["memoryCandidate"],
        "memoryReasons": report["memoryReasons"],
        "verificationProfile": report["verificationProfile"],
        "updates": report.get("updates", []),
        "claimScope": claim.get("paths", []),
        "baseHead": claim.get("baseHead"),
        "handoffHead": snapshot["head"],
        "snapshot": snapshot,
    }
    body = (
        "---\n"
        + json.dumps(metadata, ensure_ascii=False, sort_keys=True)
        + "\n---\n"
        + f"# {work_key}\n\n{report['summary']}\n"
    )
    target = repo / ".agent-coordination" / "handoffs" / f"{work_key}.md"
    atomic_write_text(target, body)
    return target
```

- [ ] **Step 5: rename, untracked, deleted, full-diff exclusion 테스트 추가**

```python
from conftest import run_git
from p2s_coord.snapshots import capture_snapshot


def test_snapshot_covers_rename_delete_and_untracked(git_repo) -> None:
    old = git_repo / "old.txt"
    deleted = git_repo / "deleted.txt"
    old.write_text("old\n", encoding="utf-8")
    deleted.write_text("deleted\n", encoding="utf-8")
    run_git(git_repo, "add", "old.txt", "deleted.txt")
    run_git(git_repo, "commit", "-m", "tracked")
    run_git(git_repo, "mv", "old.txt", "new.txt")
    deleted.unlink()
    (git_repo / "untracked.txt").write_text("untracked\n", encoding="utf-8")
    snapshot = capture_snapshot(git_repo)
    assert {"old.txt", "new.txt", "deleted.txt", "untracked.txt"} <= set(snapshot["files"])
    assert snapshot["files"]["deleted.txt"]["sha256"] == "missing"


def test_handoff_excludes_file_bodies_and_full_diff(git_repo, tmp_path) -> None:
    secret = "CONTENT_NOT_ALLOWED_IN_HANDOFF"
    (git_repo / "secret.txt").write_text(secret, encoding="utf-8")
    report = tmp_path / "safe-report.json"
    report.write_text(
        json.dumps(
            {
                "lifecycleState": "handoff-pending",
                "summary": "safe handoff",
                "items": [{"id": "one", "summary": "one", "required": True, "verification": "unverified"}],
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
    path = create_handoff(git_repo, "safe-handoff", report)
    text = path.read_text(encoding="utf-8")
    assert secret not in text
    assert "@@ -0,0" not in text
    assert "ownerToken" not in text
```

- [ ] **Step 6: 테스트 통과 확인과 커밋**

Run: `python -m pytest tests/test_handoff.py -q`  
Expected: item, staged/unstaged/untracked, rename/delete, hash, and no-full-diff tests PASS.

```powershell
git add src/p2s_coord/snapshots.py src/p2s_coord/handoff_service.py tests/test_handoff.py
git commit -m "feat: capture evidence-based handoffs"
```

### Task 9: consume, memory 판단, finalize, ledger와 archive

**Files:**
- Create: `src/p2s_coord/finalize_service.py`
- Create: `tests/test_finalize.py`

- [ ] **Step 1: 파일 drift와 부분 완료 차단 테스트 작성**

```python
import json

import pytest

from p2s_coord.config import default_config
from p2s_coord.finalize_service import consume, finalize


def write_handoff(repo, metadata) -> None:
    path = repo / ".agent-coordination" / "handoffs" / "work.md"
    path.parent.mkdir(parents=True)
    path.write_text("---\n" + json.dumps(metadata) + "\n---\n# work\n", encoding="utf-8")


def write_config(repo, required_commands=()) -> None:
    config = default_config()
    config["verificationProfiles"]["read-only"]["requiredCommands"] = list(
        required_commands
    )
    path = repo / ".agent-coordination" / "config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config), encoding="utf-8")


def test_consume_detects_snapshot_drift(git_repo) -> None:
    metadata = {
        "workKey": "work",
        "items": [{"id": "one", "required": True, "verification": "unverified"}],
        "snapshot": {
            "head": "a" * 40,
            "files": {"README.md": {"classification": " M", "sha256": "bad"}},
        },
    }
    write_handoff(git_repo, metadata)
    result = consume(git_repo, "work")
    assert result.snapshot_matches is False
    assert result.changed_paths == ("README.md",)


def test_finalize_rejects_nonterminal_required_item(git_repo, tmp_path) -> None:
    write_config(git_repo)
    metadata = {
        "workKey": "work",
        "items": [{"id": "one", "required": True, "verification": "partial"}],
        "snapshot": {"head": "a" * 40, "files": {}},
    }
    write_handoff(git_repo, metadata)
    evidence = tmp_path / "evidence.json"
    evidence.write_text('{"tests": []}', encoding="utf-8")
    with pytest.raises(ValueError, match="required item"):
        finalize(git_repo, "work", "complete", "not-required", evidence, None)
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_finalize.py -q`  
Expected: FAIL because finalize service is missing.

- [ ] **Step 3: handoff parser와 consume 비교 구현**

```python
# src/p2s_coord/finalize_service.py
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from p2s_coord.atomic import atomic_write_json, atomic_write_text, exclusive_lock
from p2s_coord.config import load_config
from p2s_coord.routing import validate_profile_evidence
from p2s_coord.state_store import StateStore


TERMINAL_ITEM_RESULTS = {"complete", "accepted-no-change", "superseded"}


def _read_metadata(path: Path) -> dict[str, object]:
    parts = path.read_text(encoding="utf-8").split("---", 2)
    if len(parts) != 3:
        raise ValueError(f"malformed handoff frontmatter: {path}")
    return dict(json.loads(parts[1]))


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"


@dataclass(frozen=True)
class ConsumeResult:
    metadata: dict[str, object]
    snapshot_matches: bool
    changed_paths: tuple[str, ...]


def consume(repo: Path, work_key: str) -> ConsumeResult:
    handoff = repo / ".agent-coordination" / "handoffs" / f"{work_key}.md"
    metadata = _read_metadata(handoff)
    files = dict(dict(metadata["snapshot"])["files"])
    changed = tuple(
        relative
        for relative, record in files.items()
        if _file_hash(repo / relative) != dict(record)["sha256"]
    )
    return ConsumeResult(metadata, not changed, changed)
```

- [ ] **Step 4: memory 정책과 finalize 구현**

```python
def memory_required(metadata: dict[str, object]) -> bool:
    durable = {
        "architecture",
        "data-contract",
        "security-rule",
        "durable-user-decision",
        "persistent-risk",
    }
    return bool(set(metadata.get("memoryReasons", [])) & durable)


def transition_active_record(
    repo: Path,
    work_key: str,
    lifecycle: str | None,
) -> None:
    store = StateStore(repo)
    with exclusive_lock(store.lock_path):
        records = store.load()
        if lifecycle is None:
            records = [
                record for record in records if record["workKey"] != work_key
            ]
        else:
            for record in records:
                if record["workKey"] == work_key:
                    record["lifecycleState"] = lifecycle
        atomic_write_json(store.active_path, {"records": records})


def finalize(
    repo: Path,
    work_key: str,
    verification: str,
    memory_disposition: str,
    evidence_path: Path,
    next_lifecycle: str | None,
) -> None:
    result = consume(repo, work_key)
    metadata = result.metadata
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    if not result.snapshot_matches and verification != "partial":
        raise ValueError("handoff snapshot differs from current files")
    items = list(metadata.get("items", []))
    item_results = dict(evidence.get("items", {}))
    for item in items:
        if item["id"] in item_results:
            item["verification"] = item_results[item["id"]]
    profile_name = str(metadata.get("verificationProfile", "read-only"))
    config = load_config(repo / ".agent-coordination" / "config.json")
    profile = dict(config.get("verificationProfiles", {}).get(profile_name, {}))
    profile_ok, profile_failures = validate_profile_evidence(
        profile,
        list(evidence.get("tests", [])),
    )
    if verification in TERMINAL_ITEM_RESULTS and not profile_ok:
        raise ValueError(f"verification profile failed: {profile_failures}")
    if verification in TERMINAL_ITEM_RESULTS and any(
        item.get("required", True)
        and item.get("verification") not in TERMINAL_ITEM_RESULTS
        for item in items
    ):
        raise ValueError("required item is not terminal")
    if verification == "partial" and next_lifecycle not in {"active", "blocked"}:
        raise ValueError("partial requires next lifecycle active or blocked")
    if memory_required(metadata) and memory_disposition != "updated":
        raise ValueError("durable memory is required before completion")
    if memory_disposition == "failed" and verification != "partial":
        raise ValueError("failed memory disposition cannot complete")
    metadata.update(
        {
            "verificationResult": verification,
            "memoryDisposition": memory_disposition,
            "evidence": evidence,
            "finalizedAt": datetime.now(UTC).isoformat(),
        }
    )
    handoff = repo / ".agent-coordination" / "handoffs" / f"{work_key}.md"
    if verification == "partial":
        metadata["lifecycleState"] = next_lifecycle
        body = "---\n" + json.dumps(metadata, ensure_ascii=False) + "\n---\n# " + work_key + "\n"
        atomic_write_text(handoff, body)
        transition_active_record(repo, work_key, next_lifecycle)
        return
    metadata["lifecycleState"] = "archived"
    month = datetime.now(UTC).strftime("%Y-%m")
    archive = repo / ".agent-coordination" / "archive" / month / f"{work_key}.md"
    body = "---\n" + json.dumps(metadata, ensure_ascii=False) + "\n---\n# " + work_key + "\n"
    atomic_write_text(archive, body)
    handoff.unlink()
    ledger = repo / ".agent-coordination" / "ledger.md"
    previous = ledger.read_text(encoding="utf-8") if ledger.exists() else "# P2S Work Ledger\n\n"
    row = f"| {work_key} | {verification} | {metadata['finalizedAt']} | {archive.as_posix()} |\n"
    if row not in previous:
        atomic_write_text(ledger, previous + row)
    transition_active_record(repo, work_key, None)
```

- [ ] **Step 5: verification profile evidence와 archive 테스트 작성**

```python
def test_complete_requires_profile_evidence(git_repo, tmp_path) -> None:
    write_config(git_repo, ["python -m pytest"])
    write_handoff(
        git_repo,
        {
            "workKey": "work",
            "verificationProfile": "read-only",
            "memoryReasons": [],
            "items": [{"id": "one", "required": True, "verification": "complete"}],
            "snapshot": {"head": "a" * 40, "files": {}},
        },
    )
    evidence = tmp_path / "evidence.json"
    evidence.write_text(
        '{"tests":[{"command":"python -m pytest","exitCode":1,"executedAt":"2026-08-31T00:00:00Z"}]}',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="verification profile"):
        finalize(git_repo, "work", "complete", "not-required", evidence, None)
```

```python
def test_successful_finalize_archives_once(git_repo, tmp_path) -> None:
    write_config(git_repo, ["python -m pytest"])
    write_handoff(
        git_repo,
        {
            "workKey": "work",
            "verificationProfile": "read-only",
            "memoryReasons": [],
            "items": [{"id": "one", "required": True, "verification": "unverified"}],
            "snapshot": {"head": "a" * 40, "files": {}},
        },
    )
    evidence = tmp_path / "evidence.json"
    evidence.write_text(
        json.dumps(
            {
                "items": {"one": "complete"},
                "tests": [
                    {
                        "command": "python -m pytest",
                        "exitCode": 0,
                        "executedAt": "2026-08-31T00:00:00Z",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    finalize(git_repo, "work", "complete", "not-required", evidence, None)
    ledger = (git_repo / ".agent-coordination" / "ledger.md").read_text(encoding="utf-8")
    assert ledger.count("| work | complete |") == 1
    assert list((git_repo / ".agent-coordination" / "archive").rglob("work.md"))
```

- [ ] **Step 6: 테스트 통과와 커밋**

Run: `python -m pytest tests/test_finalize.py tests/test_routing.py -q`  
Expected: drift, sub-item, profile, memory, partial-next-state, ledger-idempotence, and archive tests PASS.

```powershell
git add src/p2s_coord/finalize_service.py tests/test_finalize.py
git commit -m "feat: verify and finalize handoffs"
```

### Task 10: 레거시 transition, migration, reopen, detach

**Files:**
- Modify: `src/p2s_coord/markers.py`
- Create: `src/p2s_coord/legacy.py`
- Create: `tests/test_legacy.py`

- [ ] **Step 1: 이중 Work-Key와 읽기 전용 migration 테스트 작성**

```python
import pytest

from p2s_coord.legacy import (
    build_migration_plan,
    detect_duplicate_keys,
    ensure_new_key_allowed,
)


def test_duplicate_key_in_legacy_and_p2s_is_conflict(tmp_path) -> None:
    legacy = tmp_path / "AGENT_WORK_LOG.md"
    legacy.write_text("- Work-Key: `same-key`\n", encoding="utf-8")
    handoff = tmp_path / ".agent-coordination" / "handoffs" / "same-key.md"
    handoff.parent.mkdir(parents=True)
    handoff.write_text("# same-key\n", encoding="utf-8")
    assert detect_duplicate_keys(tmp_path) == ("same-key",)


def test_migration_without_apply_changes_no_file(tmp_path) -> None:
    legacy = tmp_path / "AGENT_WORK_LOG.md"
    legacy.write_text("- Work-Key: `legacy-key`\n- 상태: reported\n", encoding="utf-8")
    before = legacy.read_bytes()
    plan = build_migration_plan(tmp_path)
    assert plan.plan_id
    assert legacy.read_bytes() == before
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_legacy.py -q`  
Expected: FAIL because legacy module is missing.

- [ ] **Step 3: legacy key 탐색과 migration 계획 구현**

```python
# src/p2s_coord/legacy.py
from __future__ import annotations

import re
from pathlib import Path

from p2s_coord.planning import FileMutation, MutationPlan, create_plan


WORK_KEY = re.compile(r"Work-Key:\s*`?([a-z0-9][a-z0-9-]*)`?")


def legacy_keys(repo: Path) -> set[str]:
    path = repo / "AGENT_WORK_LOG.md"
    if not path.exists():
        return set()
    return set(WORK_KEY.findall(path.read_text(encoding="utf-8")))


def p2s_keys(repo: Path) -> set[str]:
    handoffs = repo / ".agent-coordination" / "handoffs"
    return {path.stem for path in handoffs.glob("*.md")} if handoffs.exists() else set()


def detect_duplicate_keys(repo: Path) -> tuple[str, ...]:
    return tuple(sorted(legacy_keys(repo) & p2s_keys(repo)))


def _legacy_blocks(repo: Path) -> dict[str, str]:
    path = repo / "AGENT_WORK_LOG.md"
    if not path.exists():
        return {}
    source = path.read_text(encoding="utf-8")
    matches = list(WORK_KEY.finditer(source))
    return {
        match.group(1): source[
            match.start() : matches[index + 1].start()
            if index + 1 < len(matches)
            else len(source)
        ]
        for index, match in enumerate(matches)
    }


def _ledger_keys(repo: Path) -> set[str]:
    path = repo / "AGENT_WORK_LEDGER.md"
    if not path.exists():
        return set()
    return set(WORK_KEY.findall(path.read_text(encoding="utf-8")))


def classify_legacy_entries(repo: Path) -> dict[str, str]:
    classifications: dict[str, str] = {}
    ledger = _ledger_keys(repo)
    for key, block in _legacy_blocks(repo).items():
        lowered = block.casefold()
        if key in ledger or "verified-complete" in lowered:
            classifications[key] = "terminal"
        elif any(state in lowered for state in ("reported", "partial", "active")):
            classifications[key] = "active"
        else:
            classifications[key] = "ambiguous"
    return classifications


def build_migration_plan(repo: Path) -> MutationPlan:
    mutations: list[FileMutation] = []
    classifications = classify_legacy_entries(repo)
    for key, classification in sorted(classifications.items()):
        if classification != "terminal":
            continue
        target = repo / ".agent-coordination" / "archive" / "legacy" / f"{key}.md"
        body = (
            "---\n"
            f'{{"schemaVersion":1,"workKey":"{key}","source":"AGENT_WORK_LOG.md",'
            f'"migrationClassification":"{classification}"}}\n'
            "---\n"
            f"# Legacy migration candidate: {key}\n"
        )
        mutations.append(FileMutation(target, body))
    return create_plan(
        mutations,
        {
            "classifications": classifications,
            "sourcePreserved": True,
            "requiresUserReview": [
                key
                for key, value in classifications.items()
                if value in {"active", "ambiguous"}
            ],
        },
    )
```

- [ ] **Step 4: marker 제거와 detach 계획 구현**

```python
# append to src/p2s_coord/markers.py
def remove_marker(source: str) -> str:
    if START not in source and END not in source:
        return source
    if source.count(START) != 1 or source.count(END) != 1:
        raise ValueError("marker block is duplicated or malformed")
    prefix, remainder = source.split(START, 1)
    _, suffix = remainder.split(END, 1)
    return (prefix.rstrip() + "\n" + suffix.lstrip()).rstrip() + "\n"
```

```python
# append to src/p2s_coord/legacy.py
from p2s_coord.markers import remove_marker


def build_detach_plan(repo: Path) -> MutationPlan:
    mutations: list[FileMutation] = []
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = repo / name
        if path.exists():
            source = path.read_text(encoding="utf-8")
            mutations.append(FileMutation(path, remove_marker(source)))
    return create_plan(mutations)
```

- [ ] **Step 5: transition과 reopen 테스트 작성**

```python
def test_transition_rejects_duplicate_and_preserves_legacy(tmp_path) -> None:
    legacy = tmp_path / "AGENT_WORK_LOG.md"
    legacy.write_text("- Work-Key: `old`\n", encoding="utf-8")
    before = legacy.read_bytes()
    assert detect_duplicate_keys(tmp_path) == ()
    build_migration_plan(tmp_path)
    assert legacy.read_bytes() == before
```

```python
# append to src/p2s_coord/legacy.py
import json
from datetime import UTC, datetime

from p2s_coord.atomic import atomic_write_text
from p2s_coord.errors import ConflictError


def ensure_new_key_allowed(repo: Path, work_key: str, legacy_state: str) -> None:
    if legacy_state == "legacy-active":
        raise ConflictError("P2S writes are disabled while legacy-active")
    if work_key in detect_duplicate_keys(repo):
        raise ConflictError(f"Work-Key exists in legacy and P2S: {work_key}")
    if legacy_state == "transition" and work_key in legacy_keys(repo):
        raise ConflictError(f"legacy Work-Key must finish or migrate first: {work_key}")


def reopen(repo: Path, work_key: str, reason: str) -> Path:
    matches = list((repo / ".agent-coordination" / "archive").rglob(f"{work_key}.md"))
    if len(matches) != 1:
        raise ValueError(f"expected one archived Work-Key, found {len(matches)}")
    text = matches[0].read_text(encoding="utf-8")
    parts = text.split("---", 2)
    metadata = json.loads(parts[1])
    history = list(metadata.get("reopenHistory", []))
    history.append({"reason": reason, "reopenedAt": datetime.now(UTC).isoformat()})
    metadata["reopenHistory"] = history
    metadata["lifecycleState"] = "active"
    metadata["verificationResult"] = "partial"
    target = repo / ".agent-coordination" / "handoffs" / f"{work_key}.md"
    body = "---\n" + json.dumps(metadata, ensure_ascii=False) + "\n---\n" + parts[2]
    atomic_write_text(target, body)
    return target
```

```python
def test_legacy_active_rejects_new_key(tmp_path) -> None:
    with pytest.raises(ConflictError, match="legacy-active"):
        ensure_new_key_allowed(tmp_path, "new-key", "legacy-active")


def test_transition_rejects_key_already_in_legacy(tmp_path) -> None:
    (tmp_path / "AGENT_WORK_LOG.md").write_text(
        "- Work-Key: `old`\n",
        encoding="utf-8",
    )
    with pytest.raises(ConflictError, match="finish or migrate"):
        ensure_new_key_allowed(tmp_path, "old", "transition")
```

- [ ] **Step 6: 테스트 통과와 커밋**

Run: `python -m pytest tests/test_legacy.py tests/test_markers.py -q`  
Expected: transition, duplicate, read-only plan, detach preservation, and reopen tests PASS.

```powershell
git add src/p2s_coord/legacy.py src/p2s_coord/markers.py tests/test_legacy.py
git commit -m "feat: add safe legacy transition"
```

### Task 11: doctor 진단과 복구 가능성

**Files:**
- Create: `src/p2s_coord/doctor.py`
- Create: `tests/test_doctor.py`

- [ ] **Step 1: stale claim과 이중 Work-Key 진단 테스트 작성**

```python
import json
from datetime import UTC, datetime, timedelta

from p2s_coord.doctor import run_doctor


def test_doctor_reports_stale_claim_and_duplicate_key(git_repo) -> None:
    claims = git_repo / ".agent-coordination" / "runtime" / "claims"
    claims.mkdir(parents=True)
    stale = {
        "workKey": "same",
        "owner": "codex",
        "paths": ["lib/a.dart"],
        "baseHead": "a" * 40,
        "expiresAt": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
    }
    (claims / "same.json").write_text(json.dumps(stale), encoding="utf-8")
    (git_repo / "AGENT_WORK_LOG.md").write_text("- Work-Key: `same`\n", encoding="utf-8")
    handoff = git_repo / ".agent-coordination" / "handoffs" / "same.md"
    handoff.parent.mkdir(parents=True)
    handoff.write_text("# same\n", encoding="utf-8")
    result = run_doctor(git_repo)
    assert {"STALE_CLAIM", "DUPLICATE_WORK_KEY"} <= {
        issue.code for issue in result.issues
    }
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_doctor.py -q`  
Expected: FAIL because doctor module is missing.

- [ ] **Step 3: 진단 타입과 기본 runner 구현**

```python
# src/p2s_coord/doctor.py
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from p2s_coord.legacy import detect_duplicate_keys


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    path: str | None = None


@dataclass(frozen=True)
class DoctorResult:
    issues: tuple[Issue, ...]

    @property
    def exit_code(self) -> int:
        return 0 if not self.issues else 1

    def to_json(self) -> str:
        return json.dumps(
            {"issues": [asdict(issue) for issue in self.issues]},
            ensure_ascii=False,
            sort_keys=True,
        )


def run_doctor(repo: Path) -> DoctorResult:
    issues: list[Issue] = []
    claim_dir = repo / ".agent-coordination" / "runtime" / "claims"
    claim_paths = sorted(claim_dir.glob("*.json")) if claim_dir.exists() else []
    for path in claim_paths:
        try:
            claim = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            issues.append(Issue("INVALID_JSON", "claim JSON is invalid", str(path)))
            continue
        expires = datetime.fromisoformat(claim["expiresAt"])
        if expires < datetime.now(UTC):
            issues.append(Issue("STALE_CLAIM", claim["workKey"], str(path)))
    for key in detect_duplicate_keys(repo):
        issues.append(Issue("DUPLICATE_WORK_KEY", key))
    return DoctorResult(tuple(sorted(issues, key=lambda issue: (issue.code, issue.path or ""))))
```

- [ ] **Step 4: 각 진단 코드에 독립 테스트와 검사 함수 추가**

Replace `run_doctor` with a composition of these exact read-only checks:

```python
import subprocess

from p2s_coord import __version__
from p2s_coord.config import load_config
from p2s_coord.errors import ConfigError
from p2s_coord.finalize_service import consume
from p2s_coord.markers import END, START
from p2s_coord.paths import paths_overlap
from p2s_coord.state_store import StateStore


def check_config(repo: Path) -> list[Issue]:
    path = repo / ".agent-coordination" / "config.json"
    try:
        config = load_config(path)
    except ConfigError as exc:
        return [Issue("INVALID_CONFIG", str(exc), str(path))]
    issues: list[Issue] = []
    if config["coordinationVersion"] != __version__:
        issues.append(Issue("VERSION_MISMATCH", config["coordinationVersion"], str(path)))
    if config["outputBudget"]["contextBytes"] != 8192:
        issues.append(Issue("CONTEXT_BUDGET", "contextBytes must be 8192", str(path)))
    for root in config["rootInstructionPaths"]:
        target = repo / root
        if target.exists() and len(target.read_text(encoding="utf-8").splitlines()) > 480:
            issues.append(Issue("ROOT_INSTRUCTION_BUDGET", root, str(target)))
    for route in config.get("documentRoutes", []):
        for document in route.get("read", []):
            if not (repo / document).exists():
                issues.append(Issue("MISSING_DOCUMENT_ROUTE", document, document))
    return issues


def check_markers(repo: Path) -> list[Issue]:
    issues: list[Issue] = []
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = repo / name
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        if text.count(START) != text.count(END) or text.count(START) > 1:
            issues.append(Issue("MALFORMED_MARKER", name, str(path)))
    return issues


def check_runtime_tracking(repo: Path) -> list[Issue]:
    result = subprocess.run(
        ["git", "-C", str(repo), "ls-files", ".agent-coordination/runtime"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return (
        [Issue("TRACKED_RUNTIME", result.stdout.strip())]
        if result.stdout.strip()
        else []
    )


def check_active_and_claims(repo: Path) -> list[Issue]:
    issues: list[Issue] = []
    records = StateStore(repo).load()
    claim_dir = repo / ".agent-coordination" / "runtime" / "claims"
    claims: list[dict[str, object]] = []
    for path in sorted(claim_dir.glob("*.json")) if claim_dir.exists() else []:
        try:
            claim = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            issues.append(Issue("INVALID_JSON", "claim JSON is invalid", str(path)))
            continue
        claims.append(claim)
        if datetime.fromisoformat(str(claim["expiresAt"])) < datetime.now(UTC):
            issues.append(Issue("STALE_CLAIM", str(claim["workKey"]), str(path)))
    known = {claim["workKey"] for claim in claims}
    known |= {
        path.stem
        for path in (repo / ".agent-coordination" / "handoffs").glob("*.md")
    } if (repo / ".agent-coordination" / "handoffs").exists() else set()
    for record in records:
        if record["workKey"] not in known:
            issues.append(Issue("ORPHAN_ACTIVE_RECORD", record["workKey"]))
    for index, left in enumerate(claims):
        for right in claims[index + 1:]:
            if any(paths_overlap(a, b) for a in left["paths"] for b in right["paths"]):
                issues.append(Issue("OVERLAPPING_CLAIM", f"{left['workKey']} / {right['workKey']}"))
        ancestor = subprocess.run(
            ["git", "-C", str(repo), "merge-base", "--is-ancestor", left["baseHead"], "HEAD"],
            check=False,
        )
        if ancestor.returncode != 0:
            issues.append(Issue("BASE_HEAD_DIVERGED", left["workKey"]))
    return issues


def check_handoffs(repo: Path) -> list[Issue]:
    issues: list[Issue] = []
    handoff_dir = repo / ".agent-coordination" / "handoffs"
    for path in sorted(handoff_dir.glob("*.md")) if handoff_dir.exists() else []:
        try:
            result = consume(repo, path.stem)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            issues.append(Issue("MALFORMED_HANDOFF", f"{path.name}: {exc}", str(path)))
            continue
        if not result.snapshot_matches:
            issues.append(Issue("SNAPSHOT_DRIFT", path.stem, str(path)))
    ledger = repo / ".agent-coordination" / "ledger.md"
    ledger_text = ledger.read_text(encoding="utf-8") if ledger.exists() else ""
    archive_dir = repo / ".agent-coordination" / "archive"
    for path in sorted(archive_dir.rglob("*.md")) if archive_dir.exists() else []:
        if path.stem not in ledger_text:
            issues.append(Issue("MISSING_LEDGER_ROW", path.stem, str(path)))
    return issues


def run_doctor(repo: Path) -> DoctorResult:
    issues: list[Issue] = []
    for checker in (
        check_config,
        check_markers,
        check_runtime_tracking,
        check_active_and_claims,
        check_handoffs,
    ):
        issues.extend(checker(repo))
    for key in detect_duplicate_keys(repo):
        issues.append(Issue("DUPLICATE_WORK_KEY", key))
    return DoctorResult(tuple(sorted(issues, key=lambda issue: (issue.code, issue.path or ""))))
```

Create one fixture per issue code and assert the expected code. Before and after `run_doctor`, hash every repository file and assert the hash map is identical.

- [ ] **Step 5: JSON 출력과 종료 코드 테스트**

```python
def test_doctor_json_is_stable_and_contains_no_file_body(git_repo) -> None:
    result = run_doctor(git_repo)
    first = result.to_json()
    second = result.to_json()
    assert first == second
    assert "fixture" not in first
    assert result.exit_code in {0, 1}
```

- [ ] **Step 6: 테스트 통과와 커밋**

Run: `python -m pytest tests/test_doctor.py -q`  
Expected: every diagnostic code, stable JSON, read-only behavior, and exit-code test PASS.

```powershell
git add src/p2s_coord/doctor.py tests/test_doctor.py
git commit -m "feat: diagnose coordination inconsistencies"
```

### Task 12: argparse CLI와 모든 공개 명령 연결

**Files:**
- Create: `src/p2s_coord/cli.py`
- Create: `tests/test_cli.py`

- [ ] **Step 1: 공개 명령 파싱 테스트 작성**

```python
import pytest

from p2s_coord.cli import build_parser


@pytest.mark.parametrize(
    "arguments,command",
    [
        (["setup", "--mode", "adopt"], "setup"),
        (["context", "--path", "lib/a.py"], "context"),
        (["claim", "--work-key", "a", "--agent", "codex", "--path", "lib/a.py", "--summary", "a"], "claim"),
        (["docs-route", "--change-type", "ui", "--intent", "card"], "docs-route"),
        (["handoff", "--work-key", "a", "--report", "report.json", "--token", "secret"], "handoff"),
        (["consume", "--work-key", "a"], "consume"),
        (["doctor"], "doctor"),
        (["migrate-legacy"], "migrate-legacy"),
        (["detach"], "detach"),
        (["version"], "version"),
    ],
)
def test_public_commands_parse(arguments, command) -> None:
    namespace = build_parser().parse_args(arguments)
    assert namespace.command == command
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_cli.py -q`  
Expected: FAIL because CLI module is missing.

- [ ] **Step 3: parser 구현**

```python
# src/p2s_coord/cli.py
from __future__ import annotations

import argparse
from pathlib import Path

from p2s_coord import __version__
from p2s_coord.errors import ConflictError, P2SError, PlanChangedError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="p2s-coord")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    setup = sub.add_parser("setup")
    setup.add_argument("--mode", choices=("new", "adopt", "repair"), required=True)
    setup.add_argument("--apply", metavar="PLAN_ID")
    context = sub.add_parser("context")
    context.add_argument("--path", action="append", default=[])
    context.add_argument("--work-key")
    claim = sub.add_parser("claim")
    claim.add_argument("--work-key", required=True)
    claim.add_argument("--agent", choices=("codex", "claude"), required=True)
    claim.add_argument("--path", action="append", required=True)
    claim.add_argument("--summary", required=True)
    for name in ("renew", "release"):
        command = sub.add_parser(name)
        command.add_argument("--work-key", required=True)
        command.add_argument("--token", required=True)
    takeover = sub.add_parser("takeover")
    takeover.add_argument("--work-key", required=True)
    takeover.add_argument("--agent", choices=("codex", "claude"), required=True)
    takeover.add_argument("--reason", required=True)
    route = sub.add_parser("docs-route")
    route.add_argument("--change-type", required=True)
    route.add_argument("--intent", required=True)
    route.add_argument("--path", action="append", default=[])
    handoff = sub.add_parser("handoff")
    handoff.add_argument("--work-key", required=True)
    handoff.add_argument("--report", type=Path, required=True)
    handoff.add_argument("--token")
    handoff.add_argument("--keep-claim", action="store_true")
    consume = sub.add_parser("consume")
    consume.add_argument("--work-key", required=True)
    finalize_parser = sub.add_parser("finalize")
    finalize_parser.add_argument("--work-key", required=True)
    finalize_parser.add_argument(
        "--verification",
        choices=("complete", "accepted-no-change", "superseded", "partial"),
        required=True,
    )
    finalize_parser.add_argument(
        "--memory-disposition",
        choices=("updated", "not-required", "failed"),
        required=True,
    )
    finalize_parser.add_argument("--evidence-file", type=Path, required=True)
    finalize_parser.add_argument("--next-lifecycle", choices=("active", "blocked"))
    reopen = sub.add_parser("reopen")
    reopen.add_argument("--work-key", required=True)
    reopen.add_argument("--reason", required=True)
    doctor = sub.add_parser("doctor")
    doctor.add_argument("--setup", action="store_true")
    doctor.add_argument("--json", action="store_true")
    for name in ("migrate-legacy", "detach"):
        command = sub.add_parser(name)
        command.add_argument("--apply", metavar="PLAN_ID")
    sub.add_parser("version")
    return parser
```

- [ ] **Step 4: command dispatcher와 종료 코드 구현**

```python
def dispatch(namespace: argparse.Namespace) -> int:
    handlers = {
        "setup": handle_setup,
        "context": handle_context,
        "claim": handle_claim,
        "renew": handle_renew,
        "release": handle_release,
        "takeover": handle_takeover,
        "docs-route": handle_docs_route,
        "handoff": handle_handoff,
        "consume": handle_consume,
        "finalize": handle_finalize,
        "reopen": handle_reopen,
        "doctor": handle_doctor,
        "migrate-legacy": handle_migrate_legacy,
        "detach": handle_detach,
    }
    return handlers[namespace.command](namespace)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        namespace = parser.parse_args(argv)
        if namespace.command == "version":
            print(__version__)
            return 0
        return dispatch(namespace)
    except P2SError as exc:
        print(f"error: {exc}")
        return exc.exit_code
```

Add these imports and handlers directly above `dispatch`. Plan commands recompute the plan on apply; they do not persist a plan file, so a changed target produces a different plan-id and is rejected without a plan-mode write.

```python
import hashlib
import json
from datetime import UTC, datetime, timedelta

from p2s_coord.claims import ClaimRequest, ClaimService
from p2s_coord.config import load_config
from p2s_coord.context_service import build_context
from p2s_coord.doctor import run_doctor
from p2s_coord.finalize_service import consume, finalize
from p2s_coord.git_facts import collect_git_facts
from p2s_coord.handoff_service import create_handoff
from p2s_coord.legacy import (
    build_detach_plan,
    build_migration_plan,
    ensure_new_key_allowed,
    reopen,
)
from p2s_coord.planning import MutationPlan, apply_plan
from p2s_coord.routing import route_documents
from p2s_coord.setup_service import build_setup_plan


def _emit(payload: object) -> None:
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))


def _plan_payload(plan: MutationPlan) -> dict[str, object]:
    return {
        "planId": plan.plan_id,
        **plan.metadata,
        "mutations": [
            {
                "path": str(item.path),
                "beforeHash": item.before_hash,
                "afterHash": hashlib.sha256(item.after.encode("utf-8")).hexdigest(),
            }
            for item in plan.mutations
        ],
    }


def _apply_or_print(plan: MutationPlan, requested: str | None) -> int:
    if requested is None:
        _emit(_plan_payload(plan))
        return 0
    if requested != plan.plan_id:
        raise PlanChangedError("plan-id no longer matches current targets")
    apply_plan(plan)
    _emit({"applied": plan.plan_id})
    return 0


def handle_setup(args: argparse.Namespace) -> int:
    return _apply_or_print(build_setup_plan(args.repo, args.mode), args.apply)


def handle_context(args: argparse.Namespace) -> int:
    config = load_config(args.repo / ".agent-coordination" / "config.json")
    print(build_context(args.repo, config, args.path, args.work_key), end="")
    return 0


def handle_claim(args: argparse.Namespace) -> int:
    config = load_config(args.repo / ".agent-coordination" / "config.json")
    ensure_new_key_allowed(args.repo, args.work_key, config["legacy"]["state"])
    now = datetime.now(UTC)
    ttl = int(config["claimPolicy"]["defaultTtlMinutes"])
    request = ClaimRequest(
        work_key=args.work_key,
        owner=args.agent,
        paths=args.path,
        summary=args.summary,
        base_head=collect_git_facts(args.repo).head,
        now=now,
        expires_at=now + timedelta(minutes=ttl),
    )
    token = ClaimService(args.repo, case_insensitive=True).claim(request)
    _emit({"workKey": args.work_key, "ownerToken": token})
    return 0


def handle_renew(args: argparse.Namespace) -> int:
    config = load_config(args.repo / ".agent-coordination" / "config.json")
    expires = datetime.now(UTC) + timedelta(
        minutes=int(config["claimPolicy"]["defaultTtlMinutes"])
    )
    ClaimService(args.repo, True).renew(args.work_key, args.token, expires)
    return 0


def handle_release(args: argparse.Namespace) -> int:
    ClaimService(args.repo, True).release(args.work_key, args.token)
    return 0


def handle_takeover(args: argparse.Namespace) -> int:
    config = load_config(args.repo / ".agent-coordination" / "config.json")
    expires = datetime.now(UTC) + timedelta(
        minutes=int(config["claimPolicy"]["defaultTtlMinutes"])
    )
    token = ClaimService(args.repo, True).takeover(
        args.work_key, args.agent, args.reason, expires
    )
    _emit({"workKey": args.work_key, "ownerToken": token})
    return 0


def handle_docs_route(args: argparse.Namespace) -> int:
    config = load_config(args.repo / ".agent-coordination" / "config.json")
    result = route_documents(config, args.change_type, args.intent, args.path)
    _emit(
        {
            "readAlways": result.read_always,
            "readNow": result.read_now,
            "updateAfter": result.update_when,
            "verificationProfile": result.verification_profile,
            "rationale": result.rationale,
        }
    )
    return 0


def handle_handoff(args: argparse.Namespace) -> int:
    config = load_config(args.repo / ".agent-coordination" / "config.json")
    ensure_new_key_allowed(args.repo, args.work_key, config["legacy"]["state"])
    claims = ClaimService(args.repo, True)
    claimed = claims.has_claim(args.work_key)
    if claimed and not args.token:
        raise ConflictError("claimed handoff requires --token")
    if claimed:
        claims.validate_owner_token(args.work_key, args.token)
    claim_metadata = claims.public_metadata(args.work_key) if claimed else None
    target = create_handoff(
        args.repo,
        args.work_key,
        args.report,
        claim_metadata,
    )
    if claimed and args.keep_claim:
        lifecycle = json.loads(args.report.read_text(encoding="utf-8"))[
            "lifecycleState"
        ]
        claims.retain_for_handoff(args.work_key, args.token, lifecycle)
    elif claimed:
        claims.release_to_handoff(args.work_key, args.token)
    _emit({"path": str(target), "claimReleased": claimed and not args.keep_claim})
    return 0


def handle_consume(args: argparse.Namespace) -> int:
    result = consume(args.repo, args.work_key)
    _emit(
        {
            "metadata": result.metadata,
            "snapshotMatches": result.snapshot_matches,
            "changedPaths": result.changed_paths,
        }
    )
    return 0


def handle_finalize(args: argparse.Namespace) -> int:
    finalize(
        args.repo,
        args.work_key,
        args.verification,
        args.memory_disposition,
        args.evidence_file,
        args.next_lifecycle,
    )
    return 0


def handle_reopen(args: argparse.Namespace) -> int:
    _emit({"path": str(reopen(args.repo, args.work_key, args.reason))})
    return 0


def handle_doctor(args: argparse.Namespace) -> int:
    result = run_doctor(args.repo)
    print(result.to_json() if args.json else "\n".join(
        f"{issue.code}: {issue.message}" for issue in result.issues
    ))
    return result.exit_code


def handle_migrate_legacy(args: argparse.Namespace) -> int:
    return _apply_or_print(build_migration_plan(args.repo), args.apply)


def handle_detach(args: argparse.Namespace) -> int:
    return _apply_or_print(build_detach_plan(args.repo), args.apply)
```

- [ ] **Step 5: subprocess CLI 테스트 작성**

```python
import subprocess
import sys


def test_setup_plan_is_read_only_until_apply(git_repo) -> None:
    before = {path: path.read_bytes() for path in git_repo.rglob("*") if path.is_file()}
    completed = subprocess.run(
        [sys.executable, "-m", "p2s_coord", "--repo", str(git_repo), "setup", "--mode", "adopt"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    after = {path: path.read_bytes() for path in git_repo.rglob("*") if path.is_file()}
    assert before == after
    assert "planId" in completed.stdout
```

- [ ] **Step 6: 전체 CLI 테스트와 커밋**

Run: `python -m pytest tests/test_cli.py -q`  
Expected: parser, dispatch, subprocess, read-only plan, plan apply, stale plan, and exit-code tests PASS.

```powershell
git add src/p2s_coord/cli.py tests/test_cli.py
git commit -m "feat: expose p2s coordination cli"
```

### Task 13: Codex 플러그인과 Claude 역할별 스킬

**Files:**
- Create: `.codex-plugin/plugin.json`
- Create: `skills/p2s-coordination-setup/SKILL.md`
- Create: `skills/p2s-coordination-start/SKILL.md`
- Create: `skills/p2s-coordination-docs-route/SKILL.md`
- Create: `skills/p2s-coordination-handoff/SKILL.md`
- Create: `skills/p2s-coordination-doctor/SKILL.md`
- Create: `templates/claude/skills/p2s-coordination-setup/SKILL.md`
- Create: `templates/claude/skills/p2s-coordination-start/SKILL.md`
- Create: `templates/claude/skills/p2s-coordination-docs-route/SKILL.md`
- Create: `templates/claude/skills/p2s-coordination-handoff/SKILL.md`
- Create: `templates/claude/skills/p2s-coordination-consume/SKILL.md`
- Create: `templates/claude/skills/p2s-coordination-doctor/SKILL.md`
- Create: `tests/test_plugin_skills.py`

- [ ] **Step 1: 역할 노출과 manifest 테스트 작성**

```python
import json
from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_codex_plugin_excludes_claude_consume_skill() -> None:
    manifest = json.loads(
        (ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    assert manifest["name"] == "p2s-agent-coordination"
    assert manifest["version"] == "1.0.0"
    assert not (ROOT / "skills" / "p2s-coordination-consume").exists()
    assert (
        ROOT / "templates" / "claude" / "skills"
        / "p2s-coordination-consume" / "SKILL.md"
    ).exists()


def test_every_skill_is_thin_and_points_to_cli() -> None:
    skill_files = list((ROOT / "skills").glob("*/SKILL.md"))
    skill_files += list((ROOT / "templates/claude/skills").glob("*/SKILL.md"))
    assert len(skill_files) == 11
    for path in skill_files:
        text = path.read_text(encoding="utf-8")
        assert text.startswith("---\nname:")
        assert "p2s-coord" in text
        assert len(text.encode("utf-8")) <= 4096
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_plugin_skills.py -q`  
Expected: FAIL because manifest and skill files do not exist.

- [ ] **Step 3: plugin manifest 작성**

At execution time, invoke the available `plugin-creator` skill before scaffolding, then preserve this validated identity and version:

```json
{
  "name": "p2s-agent-coordination",
  "version": "1.0.0",
  "description": "Local-first coordination for Codex and Claude Code",
  "author": {"name": "P2S"}
}
```

If the current manifest schema adds required metadata, add only schema-required fields and extend `test_plugin_skills.py` with exact assertions.

- [ ] **Step 4: Codex start 스킬을 기준 형식으로 작성**

```markdown
---
name: p2s-coordination-start
description: Start a substantive Codex task with bounded context and an advisory claim.
---

# P2S Coordination Start

1. Run `p2s-coord context --path <planned-repository-path>`.
2. Read every path under `READ ALWAYS`.
3. If the change is documented, invoke `p2s-coordination-docs-route`.
4. Apply the configured claim threshold. When required, run `p2s-coord claim` before edits.
5. Treat claims as same-checkout advisory coordination; use a Git worktree for strong isolation.
6. Never read archive or the full legacy log unless the selected Work-Key is a legacy item.
```

- [ ] **Step 5: Codex setup·docs-route·handoff·doctor 스킬 4개 작성**

```text
p2s-coordination-setup:
  setup --mode new|adopt|repair
  show plan-id and wait for user approval
  repeat the selected mode with --apply <plan-id>
  doctor --setup

p2s-coordination-docs-route:
  docs-route --change-type <type> --intent <task-summary> --path <repository-path>
  read READ ALWAYS and READ NOW only
  update only when UPDATE AFTER is true
  record unrelated drift in handoff

p2s-coordination-handoff:
  create report.json with numbered items, test exit codes, risks,
  documentImpact, memoryCandidate and memoryReasons
  handoff --work-key <key> --report report.json --token <owner-token>
  use --keep-claim only for an explicitly paused or blocked handoff
  never call finalize or write Claude memory

p2s-coordination-doctor:
  doctor or doctor --json
  report inconsistencies without modifying files
  use setup --mode repair to create a repair plan
```

- [ ] **Step 6: Claude consume 스킬과 공통 역할 스킬 작성**

```markdown
---
name: p2s-coordination-consume
description: Independently verify one P2S Work-Key, update durable Claude memory when required, and finalize safely.
---

# P2S Coordination Consume

1. Run `p2s-coord consume --work-key <key>`.
2. Read only that Work-Key lineage and its selected verification profile.
3. Compare current files, Git status, current HEAD, and file hashes with the handoff snapshot.
4. Re-run every required verification command and record command, exit code, and execution time.
5. Verify every numbered required item independently.
6. Under `durable-decisions-only`, update memory only for durable design, contract, user decision, project rule, or persistent risk.
7. Set memory disposition to `updated`, `not-required`, or `failed`.
8. Use a terminal result only when all required items and snapshot/profile checks pass.
9. Partial work requires `--verification partial --next-lifecycle active|blocked`.
10. Never delete legacy sources; successful terminal finalize writes ledger and archive through the CLI.
```

Claude setup/start/docs-route/handoff/doctor files use the same command contracts as Codex but identify Claude Code in their description. Only Claude receives `p2s-coordination-consume`.

- [ ] **Step 7: skill 크기·역할 테스트 통과와 커밋**

Run: `python -m pytest tests/test_plugin_skills.py -q`  
Expected: manifest identity, 5 Codex skills, 6 Claude skills, 4KB limit, Codex consume exclusion, and CLI reference tests PASS.

```powershell
git add .codex-plugin skills templates/claude tests/test_plugin_skills.py
git commit -m "feat: add role-scoped codex and claude skills"
```

### Task 14: Windows 설치, 업데이트, version, uninstall

**Files:**
- Create: `scripts/install.ps1`
- Create: `scripts/uninstall.ps1`
- Create: `tests/test_install_scripts.py`
- Create: `README.md`

- [ ] **Step 1: 격리된 설치 경로 테스트 작성**

```python
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).parents[1]


def run_ps(script: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["pwsh", "-NoProfile", "-File", str(script), *arguments],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_install_update_and_uninstall_are_scoped(tmp_path) -> None:
    install_root = tmp_path / "p2s"
    claude_root = tmp_path / "claude-skills"
    codex_root = tmp_path / "codex-plugin"
    common = (
        "-Scope", "CurrentUser",
        "-InstallRoot", str(install_root),
        "-ClaudeSkillsRoot", str(claude_root),
        "-CodexPluginRoot", str(codex_root),
    )
    run_ps(ROOT / "scripts" / "install.ps1", *common)
    current = json.loads((install_root / "current.json").read_text(encoding="utf-8"))
    assert current["version"] == "1.0.0"
    assert (claude_root / "p2s-coordination-consume" / "SKILL.md").exists()
    assert (codex_root / ".codex-plugin" / "plugin.json").exists()
    run_ps(ROOT / "scripts" / "uninstall.ps1", *common)
    assert not install_root.exists()
    assert not codex_root.exists()
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_install_scripts.py -q`  
Expected: FAIL because PowerShell scripts do not exist.

- [ ] **Step 3: side-by-side installer 작성**

```powershell
# scripts/install.ps1
[CmdletBinding()]
param(
    [ValidateSet('CurrentUser')][string]$Scope = 'CurrentUser',
    [switch]$Update,
    [switch]$TestFailAfterStage,
    [string]$InstallRoot = "$env:USERPROFILE\.p2s-agent-coordinator",
    [string]$ClaudeSkillsRoot = "$env:USERPROFILE\.claude\skills",
    [string]$CodexPluginRoot = "$env:USERPROFILE\.codex\plugins\p2s-agent-coordination"
)

$ErrorActionPreference = 'Stop'

function Assert-SafeOwnedRoot([string]$Value, [string]$Label) {
    if ([string]::IsNullOrWhiteSpace($Value)) {
        throw "$Label must not be empty"
    }
    $Full = [IO.Path]::GetFullPath($Value).TrimEnd('\')
    $DriveRoot = [IO.Path]::GetPathRoot($Full).TrimEnd('\')
    $UserRoot = [IO.Path]::GetFullPath(
        [Environment]::GetFolderPath('UserProfile')
    ).TrimEnd('\')
    if ($Full -eq $DriveRoot -or $Full -eq $UserRoot) {
        throw "$Label is too broad for recursive operations: $Full"
    }
    return $Full
}

function Assert-ChildPath([string]$Child, [string]$Parent, [string]$Label) {
    $ChildFull = [IO.Path]::GetFullPath($Child)
    $ParentFull = [IO.Path]::GetFullPath($Parent).TrimEnd('\') + '\'
    if (-not $ChildFull.StartsWith(
        $ParentFull,
        [StringComparison]::OrdinalIgnoreCase
    )) {
        throw "$Label escapes its owned root: $ChildFull"
    }
    return $ChildFull
}

$InstallRoot = Assert-SafeOwnedRoot $InstallRoot 'InstallRoot'
$ClaudeSkillsRoot = Assert-SafeOwnedRoot $ClaudeSkillsRoot 'ClaudeSkillsRoot'
$CodexPluginRoot = Assert-SafeOwnedRoot $CodexPluginRoot 'CodexPluginRoot'
$Version = '1.0.0'
$SourceRoot = Split-Path -Parent $PSScriptRoot
$VersionsRoot = Join-Path $InstallRoot 'versions'
$Staging = Join-Path $VersionsRoot "$Version.staging"
$Target = Join-Path $VersionsRoot $Version
$Staging = Assert-ChildPath $Staging $VersionsRoot 'staging path'
$Target = Assert-ChildPath $Target $VersionsRoot 'version target'

if (Test-Path -LiteralPath $Staging) {
    Remove-Item -LiteralPath $Staging -Recurse -Force
}
New-Item -ItemType Directory -Path $Staging -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $SourceRoot 'src') -Destination $Staging -Recurse
Copy-Item -LiteralPath (Join-Path $SourceRoot 'pyproject.toml') -Destination $Staging
if ($TestFailAfterStage) {
    throw 'injected update failure after staging'
}

if (-not (Test-Path -LiteralPath $Target)) {
    Move-Item -LiteralPath $Staging -Destination $Target
} else {
    Remove-Item -LiteralPath $Staging -Recurse -Force
}

New-Item -ItemType Directory -Path $ClaudeSkillsRoot -Force | Out-Null
Get-ChildItem -LiteralPath (Join-Path $SourceRoot 'templates\claude\skills') -Directory |
    ForEach-Object {
        $Destination = Join-Path $ClaudeSkillsRoot $_.Name
        $Destination = Assert-ChildPath $Destination $ClaudeSkillsRoot 'Claude skill'
        if (Test-Path -LiteralPath $Destination) {
            Remove-Item -LiteralPath $Destination -Recurse -Force
        }
        Copy-Item -LiteralPath $_.FullName -Destination $Destination -Recurse
    }

if (Test-Path -LiteralPath $CodexPluginRoot) {
    Remove-Item -LiteralPath $CodexPluginRoot -Recurse -Force
}
New-Item -ItemType Directory -Path $CodexPluginRoot -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $SourceRoot '.codex-plugin') -Destination $CodexPluginRoot -Recurse
Copy-Item -LiteralPath (Join-Path $SourceRoot 'skills') -Destination $CodexPluginRoot -Recurse

$Current = @{ version = $Version; runtime = $Target } | ConvertTo-Json
$CurrentPath = Join-Path $InstallRoot 'current.json'
$TemporaryCurrent = "$CurrentPath.tmp"
Set-Content -LiteralPath $TemporaryCurrent -Value $Current -Encoding utf8NoBOM
Move-Item -LiteralPath $TemporaryCurrent -Destination $CurrentPath -Force
Write-Output "Installed P2S Agent Coordinator $Version"
```

- [ ] **Step 4: 소유 경로만 지우는 uninstaller 작성**

```powershell
# scripts/uninstall.ps1
[CmdletBinding()]
param(
    [ValidateSet('CurrentUser')][string]$Scope = 'CurrentUser',
    [string]$InstallRoot = "$env:USERPROFILE\.p2s-agent-coordinator",
    [string]$ClaudeSkillsRoot = "$env:USERPROFILE\.claude\skills",
    [string]$CodexPluginRoot = "$env:USERPROFILE\.codex\plugins\p2s-agent-coordination"
)

$ErrorActionPreference = 'Stop'

function Assert-SafeOwnedRoot([string]$Value, [string]$Label) {
    if ([string]::IsNullOrWhiteSpace($Value)) {
        throw "$Label must not be empty"
    }
    $Full = [IO.Path]::GetFullPath($Value).TrimEnd('\')
    $DriveRoot = [IO.Path]::GetPathRoot($Full).TrimEnd('\')
    $UserRoot = [IO.Path]::GetFullPath(
        [Environment]::GetFolderPath('UserProfile')
    ).TrimEnd('\')
    if ($Full -eq $DriveRoot -or $Full -eq $UserRoot) {
        throw "$Label is too broad for recursive operations: $Full"
    }
    return $Full
}

function Assert-ChildPath([string]$Child, [string]$Parent, [string]$Label) {
    $ChildFull = [IO.Path]::GetFullPath($Child)
    $ParentFull = [IO.Path]::GetFullPath($Parent).TrimEnd('\') + '\'
    if (-not $ChildFull.StartsWith(
        $ParentFull,
        [StringComparison]::OrdinalIgnoreCase
    )) {
        throw "$Label escapes its owned root: $ChildFull"
    }
    return $ChildFull
}

$InstallRoot = Assert-SafeOwnedRoot $InstallRoot 'InstallRoot'
$ClaudeSkillsRoot = Assert-SafeOwnedRoot $ClaudeSkillsRoot 'ClaudeSkillsRoot'
$CodexPluginRoot = Assert-SafeOwnedRoot $CodexPluginRoot 'CodexPluginRoot'
$SkillNames = @(
    'p2s-coordination-setup',
    'p2s-coordination-start',
    'p2s-coordination-docs-route',
    'p2s-coordination-handoff',
    'p2s-coordination-consume',
    'p2s-coordination-doctor'
)
foreach ($SkillName in $SkillNames) {
    $SkillPath = Join-Path $ClaudeSkillsRoot $SkillName
    $SkillPath = Assert-ChildPath $SkillPath $ClaudeSkillsRoot 'Claude skill'
    if (Test-Path -LiteralPath $SkillPath) {
        Remove-Item -LiteralPath $SkillPath -Recurse -Force
    }
}
if (Test-Path -LiteralPath $CodexPluginRoot) {
    Remove-Item -LiteralPath $CodexPluginRoot -Recurse -Force
}
if (Test-Path -LiteralPath $InstallRoot) {
    Remove-Item -LiteralPath $InstallRoot -Recurse -Force
}
Write-Output 'Uninstalled P2S Agent Coordinator; project records were not touched.'
```

- [ ] **Step 5: launcher와 실패 업데이트 rollback 테스트 작성**

The installer creates `InstallRoot/bin/p2s-coord.cmd`. The launcher reads `current.json` and runs `python -m p2s_coord` with `PYTHONPATH=<runtime>/src`. The rollback test runs `install.ps1 -Update -TestFailAfterStage`, asserts a non-zero exit, and asserts `current.json` is byte-for-byte unchanged and the launcher still prints `1.0.0`. A second safety test passes a drive root and the user-profile root as `InstallRoot` and requires rejection before any recursive operation. PATH modification is printed as a separate plan item and is never automatic in v1.

```batch
@echo off
for /f "usebackq tokens=*" %%i in (`powershell -NoProfile -Command "(Get-Content -Raw '%~dp0..\current.json' | ConvertFrom-Json).runtime"`) do set "P2S_RUNTIME=%%i"
set "PYTHONPATH=%P2S_RUNTIME%\src"
python -m p2s_coord %*
```

- [ ] **Step 6: 설치 테스트와 커밋**

Run: `python -m pytest tests/test_install_scripts.py -q`  
Expected: install, update, rollback, Claude skills, Codex plugin, version, launcher, uninstall, and project-preservation tests PASS.

```powershell
git add scripts tests/test_install_scripts.py README.md
git commit -m "feat: add windows installation lifecycle"
```

### Task 15: math_play adopt fixture, 전체 E2E, 문서와 실제 read-only 계획

**Files:**
- Create: `tests/fixtures/math_play_adopt/AGENTS.md`
- Create: `tests/fixtures/math_play_adopt/CLAUDE.md`
- Create: `tests/fixtures/math_play_adopt/AGENT_WORK_LOG.md`
- Create: `tests/fixtures/math_play_adopt/AGENT_WORK_LEDGER.md`
- Create: `tests/fixtures/math_play_adopt/development_guidelines/developer_guidelines_index.md`
- Create: `tests/test_e2e.py`
- Modify: `README.md`

- [ ] **Step 1: 최소 math_play 계층 fixture 작성**

```markdown
# CLAUDE.md fixture

`CLAUDE.md` is the always-read operating map.

| Change type | Read |
|---|---|
| UI | `development_guidelines/developer_guidelines_index.md` |
```

```markdown
# AGENTS.md fixture

Before P2S transition, read `AGENT_WORK_LOG.md` and `AGENT_WORK_LEDGER.md`.
Append substantive work to `AGENT_WORK_LOG.md`.
```

```markdown
# AGENT_WORK_LOG.md fixture

- Work-Key: `legacy-pending`
- 상태: reported
```

The ledger fixture contains one terminal key distinct from `legacy-pending`. The guideline index states that `CLAUDE.md` is always read and other guides are conditional.

- [ ] **Step 2: 전체 workflow E2E 테스트 작성**

```python
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import run_git


ROOT = Path(__file__).parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "math_play_adopt"


def cli_ok(repo: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "p2s_coord",
            "--repo",
            str(repo),
            *arguments,
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def cli_json(repo: Path, *arguments: str) -> dict[str, object]:
    return json.loads(cli_ok(repo, *arguments).stdout)


@pytest.fixture
def prepared_math_play_fixture(tmp_path: Path) -> Path:
    repo = tmp_path / "math_play"
    shutil.copytree(FIXTURE, repo)
    (repo / "lib").mkdir()
    (repo / "lib" / "a.py").write_text("VALUE = 1\n", encoding="utf-8")
    run_git(repo, "init", "-b", "main")
    run_git(repo, "config", "user.email", "p2s@example.invalid")
    run_git(repo, "config", "user.name", "P2S Test")
    run_git(repo, "add", ".")
    run_git(repo, "commit", "-m", "fixture")
    return repo


def test_full_coordination_flow_from_adopt_to_archive(prepared_math_play_fixture) -> None:
    repo = prepared_math_play_fixture
    plan = cli_json(repo, "setup", "--mode", "adopt")
    assert plan["mode"] == "adopt"
    assert plan["legacyState"] == "transition"
    cli_ok(repo, "setup", "--mode", "adopt", "--apply", plan["planId"])
    token = cli_json(
        repo,
        "claim",
        "--work-key", "new-work",
        "--agent", "codex",
        "--path", "lib/a.py",
        "--summary", "new work",
    )["ownerToken"]
    report = repo / "report.json"
    report.write_text(
        json.dumps(
            {
                "lifecycleState": "handoff-pending",
                "summary": "new work",
                "items": [
                    {
                        "id": "implementation",
                        "summary": "implement new work",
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
    evidence = repo / "evidence.json"
    evidence.write_text(
        json.dumps(
            {
                "items": {"implementation": "complete"},
                "tests": [],
            }
        ),
        encoding="utf-8",
    )
    handoff = cli_json(
        repo,
        "handoff",
        "--work-key", "new-work",
        "--report", str(report),
        "--token", str(token),
    )
    assert handoff["claimReleased"] is True
    consumed = cli_json(repo, "consume", "--work-key", "new-work")
    assert consumed["snapshotMatches"] is True
    cli_ok(
        repo,
        "finalize",
        "--work-key", "new-work",
        "--verification", "complete",
        "--memory-disposition", "not-required",
        "--evidence-file", str(evidence),
    )
    assert (repo / ".agent-coordination" / "ledger.md").exists()
    assert list((repo / ".agent-coordination" / "archive").rglob("new-work.md"))
    active = json.loads(
        (repo / ".agent-coordination" / "runtime" / "active.json").read_text(
            encoding="utf-8"
        )
    )
    assert active["records"] == []
```

- [ ] **Step 3: 토큰·파일 접근·전환 불변조건 테스트**

```text
context UTF-8 bytes <= 8192
active records <= 20
summary characters <= 120
conditional documents <= 3
plain context opens no archive file
plain context opens no full AGENT_WORK_LOG.md
consume opens only selected Work-Key
legacy-pending remains in legacy source
new-work never appears in AGENT_WORK_LOG.md
runtime is ignored by Git
```

Implement each line as one assertion in `tests/test_e2e.py`. Instrument `Path.read_text` for forbidden-read assertions and restore it through pytest `monkeypatch`.

- [ ] **Step 4: Windows 설치부터 uninstall까지 종단 간 실행**

Run:

```powershell
python -m pytest tests/test_e2e.py tests/test_install_scripts.py -q
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/install.ps1 -Scope CurrentUser
p2s-coord version
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/uninstall.ps1 -Scope CurrentUser
```

Expected: tests PASS, version prints `1.0.0`, uninstall states that project records were preserved.

- [ ] **Step 5: 전체 회귀 검증**

Run:

```powershell
python -m pytest -q
python -m p2s_coord --help
python -m p2s_coord version
git status --short
```

Expected: all tests PASS, every public command appears in help, version is `1.0.0`, and only intentional plan/document changes remain.

- [ ] **Step 6: 실제 math_play에는 읽기 전용 adopt 계획만 생성**

Run:

```powershell
p2s-coord --repo C:\CuFluProject\math_play setup --mode adopt
```

Expected: `transition`, `CLAUDE.md` root instruction, existing guideline index, legacy pending count, marker locations, verification candidates, and plan-id are printed. No `--apply` is used. Capture the output for user review and stop; do not modify `math_play`.

- [ ] **Step 7: README와 최종 커밋**

README includes installation, update, new/adopt/repair, claim threshold, docs-route, handoff/consume roles, detach, uninstall, output budgets, worktree limitation, migration transition, and the explicit warning that claims are advisory.

```powershell
git add README.md tests/fixtures tests/test_e2e.py
git commit -m "test: verify p2s coordinator end to end"
git log --oneline --decorate -15
```

## 실행 체크포인트

1. Task 1~4 뒤 setup 계획이 무수정·멱등인지 검토한다.
2. Task 5~8 뒤 claim/context/docs-route/handoff의 토큰·스냅샷 계약을 검토한다.
3. Task 9~12 뒤 partial 완료, memory, transition, doctor, CLI 종료 코드를 검토한다.
4. Task 13~14 뒤 plugin-creator 검증 결과와 Windows 설치 rollback을 검토한다.
5. Task 15의 fixture E2E가 통과한 뒤에만 실제 `math_play` 읽기 전용 계획을 실행한다.
6. 실제 `math_play` 적용은 이 계획의 범위 밖이며, 사용자가 plan-id 내용을 별도로 승인한 후 후속 작업으로 실행한다.
