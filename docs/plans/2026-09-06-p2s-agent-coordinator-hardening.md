# P2S Agent Coordinator 안정화 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 기존 사용자 파일을 보존하는 안전한 설치·업데이트·제거를 완성하고, 실제 설치본의 전체 협업 흐름을 검증하며, 영문·한글 사용 안내서를 제공한다.

**Architecture:** 설치 상태의 정본은 `InstallRoot/install-manifest.json`으로 두고, 설치 ID·버전·소유 경로·payload hash를 기록한다. runtime, Claude skills, Codex plugin을 모두 transaction staging에 준비하고 검증한 뒤 교체하며, 실패하면 backup에서 복구한다. CLI 출력 계약은 에이전트 파싱 안정성을 위해 구조화 명령은 JSON 기본을 유지하고, 사람용 context와 doctor는 현재 텍스트 출력을 유지하도록 명세를 명확히 한다.

**Tech Stack:** Python 3.11+, PowerShell 7, pytest, Git, Codex plugin manifest, Claude Code SKILL.md

---

## 기준 문서와 결정

- 영문 명세: `docs/specs/2026-08-31-p2s-agent-coordination-design.md`
- 한글 명세: `docs/specs/2026-08-31-p2s-agent-coordination-design.ko.md`
- 기존 전체 구현 계획: `docs/plans/2026-08-31-p2s-agent-coordinator-implementation.md`
- 현재 구현 상태: `docs/plans/IMPLEMENTATION_STATUS.md`
- 제품 버전 정본은 `pyproject.toml`의 `project.version`이다.
- `version`은 CLI package version만 출력한다. 설치 구성요소와 schema 호환성은 `doctor --setup`이 담당한다.
- setup, claim, docs-route, handoff, consume, finalize 같은 구조화 명령은 안정적인 에이전트 소비를 위해 JSON 기본 출력을 유지한다.
- `context`는 제한된 사람용 텍스트, `doctor`는 사람용 텍스트와 `--json`을 제공한다.
- 설치기는 소유권이 확인되지 않은 기존 skill/plugin을 절대 삭제하거나 덮어쓰지 않는다.
- 사용자가 설치 산출물을 수정했다면 update와 uninstall은 쓰기 전에 중단하고 충돌 경로를 보고한다.

## 파일 구조

- Create: `scripts/P2S.Install.psm1` — 버전 탐색, Python 검사, hash, ownership manifest, staging/backup/rollback 공통 함수
- Modify: `scripts/install.ps1` — 공통 모듈을 사용하는 transaction 설치·업데이트 진입점
- Modify: `scripts/uninstall.ps1` — manifest로 소유권을 확인하는 비파괴 제거
- Modify: `tests/test_install_scripts.py` — 외부 파일 보존, 버전 업데이트, 단계별 rollback, Python preflight 테스트
- Modify: `tests/test_e2e.py` — 설치된 launcher를 통한 전체 lifecycle과 읽기 예산 검증
- Modify: `tests/test_cli.py` — 명시된 JSON/text/version 계약 회귀 테스트
- Modify: `docs/specs/2026-08-31-p2s-agent-coordination-design.md` — 출력과 version 책임을 명확화
- Modify: `docs/specs/2026-08-31-p2s-agent-coordination-design.ko.md` — 동일한 한글 명세
- Modify: `README.md` — 완전한 영문 설치·사용 안내서
- Create: `README.ko.md` — 영문판과 같은 범위의 완전한 한국어 안내서
- Modify: `docs/plans/IMPLEMENTATION_STATUS.md` — 안정화 작업과 검증 증거 기록

### Task 1: CLI 출력과 버전 계약을 명세·테스트에 고정

**Files:**
- Modify: `docs/specs/2026-08-31-p2s-agent-coordination-design.md`
- Modify: `docs/specs/2026-08-31-p2s-agent-coordination-design.ko.md`
- Modify: `tests/test_cli.py`

- [ ] **Step 1: 현재 계약을 표현하는 회귀 테스트 작성**

`tests/test_cli.py`에 다음 테스트를 추가한다.

```python
def test_output_contract_separates_human_and_machine_commands(git_repo: Path) -> None:
    _setup(git_repo)

    context = _cli(git_repo, "context")
    assert context.returncode == 0
    assert "READ ALWAYS" in context.stdout
    with pytest.raises(json.JSONDecodeError):
        json.loads(context.stdout)

    claim = _cli(
        git_repo,
        "claim",
        "--work-key", "OUTPUT-CONTRACT",
        "--agent", "codex",
        "--path", "src/output.py",
        "--summary", "Verify output contract",
    )
    assert claim.returncode == 0
    assert set(json.loads(claim.stdout)) == {"ownerToken", "workKey"}

    version = _cli(git_repo, "version")
    assert version.stdout == "1.0.0\n"
```

- [ ] **Step 2: 계약 테스트 실행**

Run: `py -3 -m pytest tests/test_cli.py::test_output_contract_separates_human_and_machine_commands -v`

Expected: PASS. 이 단계는 현재 구현을 바꾸기보다 의도된 계약을 잠근다.

- [ ] **Step 3: 영문·한글 명세 수정**

두 명세에서 “기본 출력은 항상 사람용 텍스트”라는 문장을 다음 계약으로 교체한다.

```text
context는 8 KiB 이하의 사람용 텍스트를 출력한다.
상태 변경 및 구조화 조회 명령은 안정적인 에이전트 소비를 위해 JSON을 기본으로 출력한다.
doctor는 사람용 텍스트가 기본이며 --json을 제공한다.
version은 runtime package version만 출력하고, doctor --setup이 runtime/plugin/skills/config schema 호환성을 보고한다.
```

- [ ] **Step 4: 명세와 테스트 검사**

Run: `rg -n "기본 출력|default output|version|doctor --setup" docs/specs tests/test_cli.py`

Expected: 서로 충돌하는 출력 설명이 없고 위 책임 분리가 양쪽 명세에 존재한다.

- [ ] **Step 5: 커밋**

```bash
git add docs/specs/2026-08-31-p2s-agent-coordination-design.md docs/specs/2026-08-31-p2s-agent-coordination-design.ko.md tests/test_cli.py
git commit -m "docs: align CLI output and version contracts"
```

### Task 2: 설치 소유권 manifest와 공통 안전 함수 구현

**Files:**
- Create: `scripts/P2S.Install.psm1`
- Modify: `tests/test_install_scripts.py`

- [ ] **Step 1: 외부 설치물 거부와 manifest schema 테스트 작성**

`tests/test_install_scripts.py`의 tuple 기반 `roots`를 다음 명시적 helper로 교체한 뒤, 임시 Claude skill과 Codex plugin을 먼저 만든 테스트를 추가한다.

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class InstallRoots:
    install: Path
    claude_skills: Path
    codex_plugin: Path

    def arguments(self) -> tuple[str, ...]:
        return (
            "-Scope", "CurrentUser",
            "-InstallRoot", str(self.install),
            "-ClaudeSkillsRoot", str(self.claude_skills),
            "-CodexPluginRoot", str(self.codex_plugin),
        )

def install_roots(tmp_path: Path) -> InstallRoots:
    return InstallRoots(
        install=tmp_path / "p2s",
        claude_skills=tmp_path / "claude-skills",
        codex_plugin=tmp_path / "codex-plugin",
    )

def run_install(
    roots: InstallRoots,
    *,
    update: bool = False,
    fail_point: str | None = None,
    script_root: Path = ROOT,
) -> subprocess.CompletedProcess[str]:
    extra = ("-Update",) if update else ()
    if fail_point is not None:
        extra += ("-TestFailurePoint", fail_point)
    return run_ps(
        script_root / "scripts" / "install.ps1",
        *roots.arguments(), *extra, check=False,
    )

def run_uninstall(roots: InstallRoots) -> subprocess.CompletedProcess[str]:
    return run_ps(
        ROOT / "scripts" / "uninstall.ps1",
        *roots.arguments(), check=False,
    )

def copy_source_with_version(tmp_path: Path, version: str) -> Path:
    import shutil

    source = tmp_path / f"source-{version}"
    shutil.copytree(
        ROOT,
        source,
        ignore=shutil.ignore_patterns(".git", ".pytest_cache", "__pycache__"),
    )
    pyproject = source / "pyproject.toml"
    body = pyproject.read_text(encoding="utf-8")
    body = body.replace('version = "1.0.0"', f'version = "{version}"', 1)
    pyproject.write_text(body, encoding="utf-8")
    return source
```

```python
def test_install_refuses_foreign_skill_and_plugin_without_modifying_them(
    tmp_path: Path,
) -> None:
    roots = install_roots(tmp_path)
    foreign_skill = roots.claude_skills / "p2s-coordination-start"
    foreign_skill.mkdir(parents=True)
    (foreign_skill / "SKILL.md").write_text("user-owned\n", encoding="utf-8")
    roots.codex_plugin.mkdir(parents=True)
    (roots.codex_plugin / "custom.txt").write_text("user-owned\n", encoding="utf-8")

    result = run_install(roots)

    assert result.returncode != 0
    assert (foreign_skill / "SKILL.md").read_text(encoding="utf-8") == "user-owned\n"
    assert (roots.codex_plugin / "custom.txt").read_text(encoding="utf-8") == "user-owned\n"
    assert not (roots.install / "install-manifest.json").exists()
```

manifest 성공 형식도 검사한다.

```python
manifest = json.loads((roots.install / "install-manifest.json").read_text(encoding="utf-8"))
assert manifest["schemaVersion"] == 1
assert manifest["packageVersion"] == "1.0.0"
assert manifest["installationId"]
assert set(manifest["components"]) == {"launcher", "runtime", "codexPlugin", "claudeSkills"}
```

- [ ] **Step 2: 실패 확인**

Run: `py -3 -m pytest tests/test_install_scripts.py -k "foreign or manifest" -v`

Expected: FAIL because installer currently deletes foreign paths and writes no manifest.

- [ ] **Step 3: 공통 모듈에 버전·hash·소유권 함수 구현**

`scripts/P2S.Install.psm1`에 다음 공개 함수를 구현한다.

```powershell
Set-StrictMode -Version Latest

function Get-P2SPackageVersion([string]$SourceRoot) {
    $PyProject = Get-Content -Raw -LiteralPath (Join-Path $SourceRoot 'pyproject.toml')
    $Match = [regex]::Match($PyProject, '(?m)^version\s*=\s*"(?<version>[^"]+)"\s*$')
    if (-not $Match.Success) { throw 'project.version is missing from pyproject.toml' }
    return $Match.Groups['version'].Value
}

function Get-P2SDirectoryHash([string]$Path) {
    $Rows = Get-ChildItem -LiteralPath $Path -File -Recurse |
        Where-Object { $_.Name -ne '.p2s-owner.json' } |
        Sort-Object FullName |
        ForEach-Object {
            $Relative = [IO.Path]::GetRelativePath($Path, $_.FullName).Replace('\', '/')
            "$Relative:$((Get-FileHash -Algorithm SHA256 -LiteralPath $_.FullName).Hash.ToLowerInvariant())"
        }
    $Bytes = [Text.Encoding]::UTF8.GetBytes(($Rows -join "`n"))
    $Sha = [Security.Cryptography.SHA256]::Create()
    try { return [Convert]::ToHexString($Sha.ComputeHash($Bytes)).ToLowerInvariant() }
    finally { $Sha.Dispose() }
}

function Assert-P2SOwnedDirectory(
    [string]$Path,
    [string]$InstallationId,
    [string]$ExpectedHash
) {
    $Marker = Join-Path $Path '.p2s-owner.json'
    if (-not (Test-Path -LiteralPath $Marker)) { throw "foreign installation path: $Path" }
    $Owner = Get-Content -Raw -LiteralPath $Marker | ConvertFrom-Json
    if ($Owner.installationId -ne $InstallationId) { throw "ownership mismatch: $Path" }
    if ((Get-P2SDirectoryHash $Path) -ne $ExpectedHash) { throw "installed content was modified: $Path" }
}
```

manifest는 UTF-8 JSON으로 쓰고 `installationId`는 최초 설치에서만 새 GUID를 만든다. 각 skill은 개별 component 항목으로 경로와 hash를 기록한다.

- [ ] **Step 4: 공통 함수 단위 테스트 실행**

Run: `pwsh -NoProfile -Command "Import-Module ./scripts/P2S.Install.psm1 -Force; Get-P2SPackageVersion ."`

Expected: `1.0.0`

Run: `py -3 -m pytest tests/test_install_scripts.py -k "foreign or manifest" -v`

Expected: installer 연결 전 manifest 성공 테스트는 FAIL하고 공통 함수 직접 검사는 PASS한다.

- [ ] **Step 5: 커밋**

```bash
git add scripts/P2S.Install.psm1 tests/test_install_scripts.py
git commit -m "feat: define owned installation manifest"
```

### Task 3: Python preflight와 transaction 설치·업데이트 구현

**Files:**
- Modify: `scripts/P2S.Install.psm1`
- Modify: `scripts/install.ps1`
- Modify: `tests/test_install_scripts.py`

- [ ] **Step 1: Python, update version, rollback 실패 테스트 작성**

다음 조건을 별도 테스트로 추가한다.

```python
def test_update_requires_existing_owned_install(tmp_path: Path) -> None:
    result = run_install(install_roots(tmp_path), update=True)
    assert result.returncode != 0
    assert "requires an existing P2S installation" in result.stderr

def test_reinstall_requires_update_switch(tmp_path: Path) -> None:
    roots = install_roots(tmp_path)
    assert run_install(roots).returncode == 0
    result = run_install(roots)
    assert result.returncode != 0
    assert "-Update" in result.stderr

def test_failure_after_component_swap_restores_previous_install(tmp_path: Path) -> None:
    roots = install_roots(tmp_path)
    assert run_install(roots).returncode == 0
    before = snapshot_owned_install(roots)
    updated_source = copy_source_with_version(tmp_path, "1.0.1")
    failed = run_install(
        roots,
        update=True,
        fail_point="AfterPluginSwap",
        script_root=updated_source,
    )
    assert failed.returncode != 0
    assert snapshot_owned_install(roots) == before
```

Python 3.10만 반환하는 fake launcher를 PATH 앞에 두는 테스트는 installer가 어떤 설치 경로도 만들기 전에 `Python 3.11 or newer is required`로 실패하는지 확인한다.

`snapshot_owned_install`은 다음처럼 component 파일의 상대 경로와 bytes만 비교하고 transaction 임시 파일은 제외한다.

```python
def snapshot_owned_install(roots: InstallRoots) -> dict[str, bytes]:
    snapshots: dict[str, bytes] = {}
    for label, root in (
        ("install", roots.install),
        ("claude", roots.claude_skills),
        ("codex", roots.codex_plugin),
    ):
        if not root.exists():
            continue
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            relative = path.relative_to(root).as_posix()
            if "/transactions/" not in f"/{relative}/":
                snapshots[f"{label}/{relative}"] = path.read_bytes()
    return snapshots
```

- [ ] **Step 2: 실패 확인**

Run: `py -3 -m pytest tests/test_install_scripts.py -k "update_requires or reinstall_requires or component_swap or python" -v`

Expected: FAIL.

- [ ] **Step 3: Python executable을 쓰기 전에 확정**

`P2S.Install.psm1`에 다음 함수를 추가한다.

```powershell
function Resolve-P2SPython {
    $Output = & py -3 -c 'import json,sys; print(json.dumps({"path":sys.executable,"major":sys.version_info.major,"minor":sys.version_info.minor}))'
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 or newer is required' }
    $Info = $Output | ConvertFrom-Json
    if ($Info.major -ne 3 -or $Info.minor -lt 11) { throw 'Python 3.11 or newer is required' }
    return [IO.Path]::GetFullPath($Info.path)
}
```

`install.ps1`은 경로 생성 전에 `Resolve-P2SPython`과 `Get-P2SPackageVersion`을 호출한다. launcher는 `current.json`의 `python` 값을 읽어 정확한 executable을 호출한다.

- [ ] **Step 4: 설치 모드와 버전 규칙 구현**

- manifest가 없고 `-Update`면 중단한다.
- manifest가 있고 `-Update`가 없으면 중단한다.
- update는 현재 manifest의 semantic version보다 새 version이 높아야 한다.
- 기존 대상이 소유권 marker/hash와 일치하지 않으면 모든 쓰기 전에 중단한다.
- 같은 버전 또는 낮은 버전은 명확한 오류로 거부한다.

- [ ] **Step 5: 전체 component staging과 rollback 구현**

`InstallRoot/transactions/<guid>/stage`에 runtime, launcher, plugin, six skills, manifest를 준비하고 hash와 plugin manifest를 검증한다. commit 단계에서 기존 component를 `backup`으로 이동하고 staged component를 목적지로 이동한다. 다음 형태로 실패 시 역순 복구한다.

```powershell
$Committed = [Collections.Generic.List[object]]::new()
try {
    foreach ($Component in $Transaction.Components) {
        Move-ExistingToBackup $Component
        Move-StagedToDestination $Component
        $Committed.Add($Component)
        Invoke-TestFailurePoint $Component.Name
    }
    Publish-CurrentAndManifest $Transaction
} catch {
    for ($Index = $Committed.Count - 1; $Index -ge 0; $Index--) {
        Restore-ComponentFromBackup $Committed[$Index]
    }
    throw
}
```

성공 후 backup과 transaction 디렉터리만 삭제한다. rollback 실패 시 원래 예외와 복구 실패 경로를 함께 출력하고 backup은 보존한다.

- [ ] **Step 6: installer 테스트 실행**

Run: `py -3 -m pytest tests/test_install_scripts.py -v`

Expected: 모든 설치·업데이트·rollback·외부 파일 보존 테스트 PASS.

- [ ] **Step 7: 커밋**

```bash
git add scripts/P2S.Install.psm1 scripts/install.ps1 tests/test_install_scripts.py
git commit -m "fix: make installation updates transactional"
```

### Task 4: manifest 기반 비파괴 uninstall 구현

**Files:**
- Modify: `scripts/uninstall.ps1`
- Modify: `tests/test_install_scripts.py`

- [ ] **Step 1: 수정·외부 파일 보존 테스트 작성**

```python
def test_uninstall_refuses_modified_owned_skill_without_deleting_any_component(
    tmp_path: Path,
) -> None:
    roots = install_roots(tmp_path)
    assert run_install(roots).returncode == 0
    skill = roots.claude_skills / "p2s-coordination-start" / "SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "\nuser edit\n", encoding="utf-8")

    result = run_uninstall(roots)

    assert result.returncode != 0
    assert skill.exists()
    assert roots.codex_plugin.exists()
    assert (roots.install / "install-manifest.json").exists()

def test_uninstall_leaves_unexpected_files_under_install_root(tmp_path: Path) -> None:
    roots = install_roots(tmp_path)
    assert run_install(roots).returncode == 0
    extra = roots.install / "user-notes.txt"
    extra.write_text("keep", encoding="utf-8")

    result = run_uninstall(roots)

    assert result.returncode == 0
    assert extra.read_text(encoding="utf-8") == "keep"
```

- [ ] **Step 2: 실패 확인**

Run: `py -3 -m pytest tests/test_install_scripts.py -k uninstall -v`

Expected: FAIL because current uninstaller deletes paths by fixed name.

- [ ] **Step 3: uninstall을 검증 단계와 삭제 단계로 분리**

먼저 manifest 전체를 읽고 모든 component의 marker, installation ID, hash를 검증한다. 하나라도 불일치하면 아무것도 삭제하지 않는다. 검증 성공 후 manifest에 열거된 component만 삭제한다. `InstallRoot` 아래에서는 launcher, current pointer, manifest, owned runtime versions, 비어 있는 transaction/version/bin 디렉터리만 제거하고 예상하지 않은 파일은 남긴다.

- [ ] **Step 4: 제거 테스트 실행**

Run: `py -3 -m pytest tests/test_install_scripts.py -k uninstall -v`

Expected: modified component에서 비파괴 실패, 정상 설치본에서 owned component 제거, 사용자 파일 보존 테스트 PASS.

- [ ] **Step 5: 커밋**

```bash
git add scripts/uninstall.ps1 tests/test_install_scripts.py
git commit -m "fix: uninstall only manifest-owned components"
```

### Task 5: 설치본 기준 전체 E2E와 읽기 예산 검증

**Files:**
- Modify: `tests/test_e2e.py`
- Modify: `tests/test_install_scripts.py`

- [ ] **Step 1: 실제 파일 접근 추적을 E2E에 추가**

`Path.open`을 감싸 읽힌 repository-relative 경로를 기록하고 일반 context가 archive, 전체 legacy log, 무관한 handoff를 열지 않는지 검사한다.

```python
opened: list[str] = []
original_open = Path.open

def tracking_open(path: Path, *args: object, **kwargs: object):
    try:
        opened.append(path.resolve().relative_to(git_repo.resolve()).as_posix())
    except ValueError:
        pass
    return original_open(path, *args, **kwargs)

monkeypatch.setattr(Path, "open", tracking_open)
payload = build_context(git_repo, load_config(config_path), [], "SELECTED")
assert all(not path.startswith(".agent-coordination/archive/") for path in opened)
assert "AGENT_WORK_LOG.md" not in opened
assert all("UNRELATED" not in path for path in opened)
assert len(payload) <= 8192
```

- [ ] **Step 2: Active Index와 routing 제한을 E2E에 명시**

E2E fixture에 active record 20개와 120자 summary, 우선순위가 다른 route 4개를 만들고 context와 docs-route 결과가 각각 20개, 120자, conditional document 3개를 넘지 않는지 검사한다.

- [ ] **Step 3: 설치된 launcher로 전체 lifecycle 실행**

임시 install root에 설치한 `p2s-coord.cmd`를 사용해 다음 순서를 실행한다.

```text
install
→ version
→ setup --mode adopt
→ setup --mode adopt --apply <planId>
→ claim
→ handoff
→ consume
→ finalize
→ doctor --setup --json
→ higher-version update
→ uninstall
```

각 단계에서 exit code, 생성 파일, owner token 비노출, legacy 보존, archive/ledger 결과, update 후 version, uninstall 후 프로젝트 기록 보존을 검사한다.

- [ ] **Step 4: 집중 E2E 실행**

Run: `py -3 -m pytest tests/test_e2e.py tests/test_install_scripts.py -v`

Expected: 전체 PASS.

- [ ] **Step 5: 커밋**

```bash
git add tests/test_e2e.py tests/test_install_scripts.py
git commit -m "test: cover installed coordination lifecycle"
```

### Task 6: 영문·한글 설치 및 사용 안내서 작성

**Files:**
- Modify: `README.md`
- Create: `README.ko.md`

- [ ] **Step 1: README 명령 검증 목록 작성**

실제 help와 요구 버전을 수집한다.

Run: `py -3 -m p2s_coord --help`

Expected: setup, context, claim, renew, release, takeover, docs-route, handoff, consume, finalize, reopen, doctor, migrate-legacy, detach, version이 표시된다.

Run: `pwsh -NoProfile -Command "$PSVersionTable.PSVersion.ToString()"`

Expected: PowerShell 7 계열 버전.

Run: `py -3 -c "import sys; print(sys.version_info >= (3, 11))"`

Expected: `True`

- [ ] **Step 2: 영문 README 작성**

`README.md`의 첫 부분에 `[한국어 안내서](README.ko.md)`를 두고 다음 순서로 작성한다.

```text
Overview
Safety guarantees
Requirements
Install
Verify installation
Quick start: new project
Adopt an existing project
Daily Codex → Claude workflow
Claim threshold and owner token
Documentation routing
Update and rollback
Detach versus uninstall
Legacy migration
Worktree limitation
Troubleshooting
CLI reference
Development and tests
```

모든 예제는 repository root와 target project root를 구분하고 PowerShell에서 복사 실행할 수 있게 한다. owner token은 terminal history나 Git 추적 파일에 저장하지 말라고 명시한다.

- [ ] **Step 3: 완전한 한국어 README 작성**

`README.ko.md` 첫 부분에 `[English](README.md)`를 두고 영문판과 동일한 제목·명령·안전 경계를 한국어로 작성한다. 영어판의 축약 번역이 아니라 새 사용자가 한국어 문서만 읽고 설치부터 finalize까지 수행할 수 있어야 한다.

- [ ] **Step 4: 문서가 구현보다 앞서가지 않는지 검사**

Run: `rg -n -- "--[a-z-]+" README.md README.ko.md`

각 옵션을 `py -3 -m p2s_coord <command> --help` 또는 PowerShell script param block과 대조한다. `-Update`와 rollback은 Task 3 테스트가 통과한 동작만 설명한다.

- [ ] **Step 5: 언어판 구조 일치 검사**

Run: `rg -n "^## " README.md README.ko.md`

Expected: 언어별 제목 수와 순서가 일치하며 양쪽 상호 링크가 존재한다.

- [ ] **Step 6: 커밋**

```bash
git add README.md README.ko.md
git commit -m "docs: add complete English and Korean user guides"
```

### Task 7: 전체 검증과 구현 상태 정리

**Files:**
- Modify: `docs/plans/IMPLEMENTATION_STATUS.md`

- [ ] **Step 1: Python 전체 테스트 실행**

Run: `py -3 -m pytest -W error`

Expected: 모든 테스트 PASS, 기존 의도된 skip 외 warning 없음.

- [ ] **Step 2: Python bytecode와 plugin/skill 형식 검증**

Run: `py -3 -m compileall -q src tests`

Expected: exit code 0.

Run: `py -3 -m pytest tests/test_plugin_skills.py -v`

Expected: Codex plugin manifest와 Codex/Claude skill 형식 검증 PASS.

- [ ] **Step 3: PowerShell parser 검사**

```powershell
$Files = 'scripts/install.ps1','scripts/uninstall.ps1','scripts/P2S.Install.psm1'
foreach ($File in $Files) {
    $Errors = $null
    [Management.Automation.Language.Parser]::ParseFile(
        (Resolve-Path $File), [ref]$null, [ref]$Errors
    ) | Out-Null
    if ($Errors.Count) { throw ($Errors | Out-String) }
}
```

Expected: 오류 없이 종료.

- [ ] **Step 4: diff와 소유권 안전성 재검토**

Run: `git diff --check`

Expected: 출력 없음.

다음을 코드 검색으로 확인한다.

```powershell
rg -n "Remove-Item.*Recurse|Move-Item|install-manifest|Assert-P2SOwned" scripts
```

각 recursive delete는 manifest로 검증된 정확한 component 또는 검증된 transaction/backup 경로만 대상으로 해야 한다.

- [ ] **Step 5: 구현 상태 문서 갱신**

`IMPLEMENTATION_STATUS.md`에 안정화 계획 경로, 최종 commit 범위, 실제 전체 테스트 수·시간, 설치 E2E 결과를 기록한다. Task 14와 15의 기존 “완료” 표현에는 후속 감사에서 발견된 문제와 이번 수정 커밋을 연결한다. “다음 단계가 Task 13”이라는 오래된 문장은 제거한다.

- [ ] **Step 6: 최종 문서 커밋**

```bash
git add docs/plans/IMPLEMENTATION_STATUS.md
git commit -m "docs: record coordinator hardening completion"
```

- [ ] **Step 7: 최종 상태 확인**

Run: `git status --short --branch`

Expected: 작업 트리가 깨끗하고 현재 branch가 의도한 원격보다 이번 안정화 커밋들만큼 앞서 있거나 이미 동기화되어 있다.
