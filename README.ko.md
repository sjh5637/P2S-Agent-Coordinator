# P2S Agent Coordinator

> **이 글은 옛 제품(`backup/` 에 보관) 설명이다. 이 글대로 설치하지 않는다.** 지금 스킬 `p2s-coordinator` 설치는 [skill/INSTALL.ko.md](skill/INSTALL.ko.md), 쓰는 법은 [skill/README.md](skill/README.md).

[English guide](README.md)

## Overview

P2S는 Codex와 Claude Code가 같은 프로젝트를 안전하게 협업하도록 돕는 로컬 도구입니다. Codex는 조사·구현·인계를, Claude는 독립 검증·지속 메모리 판단·마무리를 담당합니다. Git과 현재 파일은 언제나 사실의 정본입니다.

대상 프로젝트에는 `.agent-coordination/` 아래에 설정, Git-ignored runtime, handoff, archive, ledger가 생성됩니다. 장기적으로 검토할 기록만 Git에 남기고, runtime과 owner token은 추적하지 않습니다.

## Safety guarantees

- `setup`, `migrate-legacy`, `detach`는 먼저 읽기 전용 plan JSON을 만들며, 검토한 `planId`로만 변경합니다.
- 설치물은 `install-manifest.json`, `.p2s-owner.json`, SHA-256 payload hash로 소유권을 확인합니다. 외부 파일, 수정된 구성요소, 겹치거나 링크된 경로는 거부합니다.
- install/update는 stage·검증 후 교체하며 실패하면 rollback합니다.
- uninstall은 모든 manifest·hash를 먼저 검증하고 manifest가 소유한 구성요소만 제거합니다. 대상 프로젝트 기록과 관련 없는 사용자 파일은 지우지 않습니다.
- claim은 같은 checkout 안의 협업 신호이지 파일시스템 lock이 아닙니다.

소유권 검증을 우회하려고 manifest/marker/hash를 직접 수정하지 마십시오.

## Requirements

Windows, PowerShell 7 (`pwsh`), Git, Python **3.11 이상**이 필요합니다.

```powershell
$PSVersionTable.PSVersion
git --version
py -3 -c 'import sys; print(sys.executable); assert sys.version_info >= (3, 11)'
```

설치 경로와 TEMP는 로컬 drive-letter 경로를 사용하십시오. UNC와 링크된 install root는 지원 대상으로 보지 않습니다.

## Install

`$CoordinatorRoot`는 이 저장소, `$ProjectRoot`는 협업할 별도 프로젝트입니다.

```powershell
$CoordinatorRoot = 'C:\Dev\P2S-Agent-Coordinator'
$ProjectRoot = 'C:\Dev\MyProject'
$InstallRoot = Join-Path $env:USERPROFILE '.p2s-agent-coordinator'
$ClaudeSkillsRoot = Join-Path $env:USERPROFILE '.claude\skills'
$CodexPluginRoot = Join-Path $env:USERPROFILE '.codex\plugins\p2s-agent-coordination'
$CodexSkillsRoot = Join-Path $env:USERPROFILE '.agents\skills'
$P2S = Join-Path $InstallRoot 'bin\p2s-coord.cmd'
Set-Location -LiteralPath $CoordinatorRoot
& .\scripts\install.ps1 -Scope CurrentUser -PythonLauncher 'py' -InstallRoot $InstallRoot -ClaudeSkillsRoot $ClaudeSkillsRoot -CodexPluginRoot $CodexPluginRoot -CodexSkillsRoot $CodexSkillsRoot
```

installer는 PATH를 바꾸지 않습니다. 이후에는 `& $P2S`로 실행합니다. 기본 경로의 표준 launcher 표현은 아래와 같습니다.

```powershell
$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'
```

공개 install 옵션은 `-Scope`, `-Update`, `-Recover`, `-PythonLauncher`, `-InstallRoot`, `-ClaudeSkillsRoot`, `-CodexPluginRoot`, `-CodexSkillsRoot`입니다. custom root는 겹치면 안 되며 update/uninstall 때도 동일한 root를 전달해야 합니다.

| 설치 상태 | 안전한 다음 단계 |
| --- | --- |
| fresh | 일반 설치를 실행합니다. |
| complete | 그대로 두거나, 더 높은 package version일 때만 `-Update`를 사용합니다. |
| `recoverable-partial` | 사용자 검토·명시적 승인 전 중단합니다. P2S marker로 소유 확인된 component에만 `-Recover`를 사용합니다. |
| foreign·marker 불일치·unsafe | 삭제·덮어쓰기·ownership 우회를 하지 말고 오류를 보존합니다. |

`-Recover`는 자동 재설치나 정리 명령이 아니며 `-Update`와 함께 쓸 수 없습니다. 실제 설치·복구 prompt는 [JetBrains IDE용 P2S 설치 프롬프트](docs/guides/jetbrains-ide-install-prompts.ko.md), 설치 후 프로젝트 연결은 [P2S 설치 직후 첫 사용 가이드](docs/guides/first-use-after-install.ko.md)를 참고하십시오.

### 설치 범위: 컴퓨터 전체와 프로젝트별 적용

`install.ps1 -Scope CurrentUser`는 **현재 Windows 사용자 계정에 한 번** 설치합니다. 이 단계는 대상 프로젝트의 코드나 기록을 변경하지 않습니다.

| 구성요소 | 설치 위치 | 범위 |
| --- | --- | --- |
| P2S runtime·`p2s-coord.cmd` | `$InstallRoot` | 내 계정의 모든 프로젝트에서 사용 가능 |
| Codex plugin | `$CodexPluginRoot` | Codex desktop/CLI에서 사용할 수 있음 |
| Codex 독립 skills 5개 | `$CodexSkillsRoot` (`%USERPROFILE%\.agents\skills`) | JetBrains Codex IDE가 읽는 사용자 전체 skills |
| Claude Code skills | `$ClaudeSkillsRoot` | Claude Code가 어느 프로젝트에서든 사용할 수 있음 |
| 협업 config·runtime·archive·ledger | `<프로젝트>\.agent-coordination` | 해당 프로젝트에만 적용 |
| managed `AGENTS.md`/`CLAUDE.md` block | `<프로젝트>` 루트 | 해당 프로젝트에만 적용 |

따라서 도구는 한 번 설치하고, 필요한 프로젝트마다 별도로 `setup`을 적용합니다. 기존 프로젝트는 `setup --mode adopt`, 새 프로젝트는 `setup --mode new`를 사용합니다. 설치만으로는 어느 프로젝트도 변경되지 않습니다. Claude Code의 로컬 skill은 사용자 전체 설치이지만, 브라우저의 Claude/ChatGPT 대화가 이 폴더를 자동으로 읽는 것은 아닙니다.

JetBrains IDE의 Claude Code/Codex에 붙여넣어 사용할 수 있는 설치·확인 프롬프트는 [JetBrains IDE용 P2S 설치 프롬프트](docs/guides/jetbrains-ide-install-prompts.ko.md)를 참고하십시오.

설치가 끝난 뒤 프로젝트를 연결하고 일상 작업을 시작하는 순서는 [P2S 설치 직후 첫 사용 가이드](docs/guides/first-use-after-install.ko.md)를 참고하십시오.

JetBrains Codex IDE는 plugin 내부 skills를 표시하지 않습니다. 설치 뒤 IDE를 완전히 재시작하고 `$p2s-coordination-start` 또는 `/skills`에서 독립 skill을 확인하십시오. 제거도 분리됩니다. `uninstall.ps1`은 사용자 계정의 P2S runtime·Codex plugin·Codex 독립 skills·Claude Code skills만 제거합니다. `detach`는 특정 프로젝트의 managed instruction block만 제거하며 `.agent-coordination` 기록은 자동 삭제하지 않습니다.

## Verify installation

```powershell
& $P2S version
& $P2S --help
& $P2S --repo $ProjectRoot doctor --setup
& $P2S --repo $ProjectRoot doctor --setup --json
```

`version`은 package version만 출력합니다. `doctor --setup`은 runtime, project config, Codex plugin, Codex 독립 skills, Claude skills의 호환성을 보고합니다.

custom root 설치에서 `doctor --setup`은 기본 설치 위치를 진단해 component missing을 보일 수 있습니다. 이를 custom-install ownership audit으로 해석하지 말고 실행한 `$P2S`와 configured root를 확인하십시오. `-PythonLauncher`는 임의 interpreter path가 아니라 `-3 -c`를 받는 launcher 이름입니다.

## Quick start: new project

P2S는 Git을 초기화하지 않습니다. claim/handoff는 Git HEAD가 필요하므로 새 프로젝트에는 먼저 initial commit을 만드십시오.

```powershell
New-Item -ItemType Directory -Path $ProjectRoot -ErrorAction Stop | Out-Null
git -C $ProjectRoot init
git -C $ProjectRoot commit --allow-empty -m 'Initialize project'
$plan = & $P2S --repo $ProjectRoot setup --mode new | ConvertFrom-Json
$plan | ConvertTo-Json -Depth 20
& $P2S --repo $ProjectRoot setup --mode new --apply $plan.planId
& $P2S --repo $ProjectRoot doctor --setup
```

plan의 변경 경로와 unresolved 항목을 검토한 뒤에만 apply 하십시오.

## Adopt existing project

기존 `CLAUDE.md`, `AGENTS.md`, legacy handoff가 있는 프로젝트는 `adopt`를 사용합니다. 기존 자료는 보존되며 상태는 `transition`이 됩니다.

```powershell
git -C $ProjectRoot status --short
$plan = & $P2S --repo $ProjectRoot setup --mode adopt | ConvertFrom-Json
$plan | ConvertTo-Json -Depth 20
& $P2S --repo $ProjectRoot setup --mode adopt --apply $plan.planId
& $P2S --repo $ProjectRoot doctor --setup
```

`repair`도 plan/apply 방식입니다. repair는 installation ownership이나 모든 legacy 충돌을 자동 복구하지 않습니다.

## Daily Codex → Claude workflow

Codex는 context·routing을 확인하고 필요할 때 claim합니다.

```powershell
$workKey = 'DOC-001'
& $P2S --repo $ProjectRoot context --path 'README.md' --work-key $workKey
$route = & $P2S --repo $ProjectRoot docs-route --change-type documentation --intent 'Review onboarding' --path 'README.md' | ConvertFrom-Json
$claim = & $P2S --repo $ProjectRoot claim --work-key $workKey --agent codex --path 'README.md' --summary 'Review onboarding' | ConvertFrom-Json
$ownerToken = $claim.ownerToken
```

`readAlways`와 `readNow`를 읽고 작업·테스트 후 schema에 맞는 report JSON을 만들어 handoff합니다.

`$reportPath`는 regular UTF-8 JSON(256 KiB 이하)이어야 하며 `lifecycleState`, `summary`, `items`, `tests`, `risks`, `documentImpact`, `memoryCandidate`, `memoryReasons`, `verificationProfile`를 포함합니다. item에는 `id`, `summary`, `required`, `verification`이 필요하고 test에는 `command`, integer `exitCode`가 필요합니다.

`lifecycleState`는 `handoff-pending`, `blocked`, `paused` 중 하나입니다. item ID는 고유하고 `required`는 boolean이며 `verification`은 `unverified`, `partial`, `complete`, `accepted-no-change`, `superseded` 중 하나입니다. item `evidence`/`risks`와 report `updates`는 선택 string list입니다. `--keep-claim`은 matching token과 `blocked` 또는 `paused` lifecycle일 때만 허용됩니다.

```powershell
$reportPath = Join-Path $env:TEMP ('p2s-report-' + [guid]::NewGuid().ToString('N') + '.json')
$report = @{ lifecycleState='handoff-pending'; summary='Review onboarding'; items=@(@{id='DOC-1';summary='Review onboarding';required=$true;verification='unverified'}); tests=@(); risks=@(); documentImpact=@(); memoryCandidate=$false; memoryReasons=@(); verificationProfile='read-only' }
$report | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $reportPath -Encoding utf8NoBOM
& $P2S --repo $ProjectRoot handoff --work-key $workKey --report $reportPath --token $ownerToken
if ($LASTEXITCODE -ne 0) { throw 'Handoff failed; preserve the token and error.' }
Remove-Variable ownerToken
$consumed = & $P2S --repo $ProjectRoot consume --work-key $workKey | ConvertFrom-Json
$evidencePath = Join-Path $env:TEMP ('p2s-evidence-' + [guid]::NewGuid().ToString('N') + '.json')
$evidence = @{ items=@{ 'DOC-1'='complete' }; tests=@() }
$evidence | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $evidencePath -Encoding utf8NoBOM
& $P2S --repo $ProjectRoot finalize --work-key $workKey --verification complete --memory-disposition not-required --evidence-file $evidencePath
```

`$evidencePath`는 regular UTF-8 JSON(1 MiB 이하)이며 정확히 `items`(item ID→`complete`/`accepted-no-change`/`superseded`)와 `tests`(`command`, `exitCode`, `executedAt`)를 가져야 합니다. required item과 profile check를 Claude가 재검증한 뒤 finalize하십시오. durable memory reason이 있으면 memory update 뒤 `--memory-disposition updated`를 사용합니다.

`memory-disposition`은 `updated`, `not-required`, `failed` 중 하나이며 `failed`는 partial에만 사용할 수 있습니다.

Claude는 consume 결과와 현재 코드·Git·테스트를 독립적으로 검증합니다. CLI는 테스트를 실행하거나 Claude memory를 직접 갱신하지 않습니다. snapshot drift나 미완료 항목은 `partial`/`reopen` 흐름을 사용합니다. partial에는 반드시 `--next-lifecycle active` 또는 `blocked`가 필요하며, terminal 결과에는 이를 쓰지 않습니다.

```powershell
& $P2S --repo $ProjectRoot finalize --work-key $workKey --verification partial --memory-disposition not-required --evidence-file $evidencePath --next-lifecycle active
& $P2S --repo $ProjectRoot reopen --work-key $workKey --reason 'Additional verification is needed'
```

## Claim threshold and owner token

기본 policy는 다음 중 하나면 claim을 요구합니다: path 2개 이상, `domain-logic`/`data-contract`/`security-rule`, 또는 예상 30분 이상. 기본 TTL은 120분입니다.

owner token은 **terminal history, Git-tracked file, report, evidence, transcript에 절대 기록하지 마십시오.** JSON을 바로 변수에 받아 `--token $ownerToken`으로만 전달합니다. runtime도 force-add하지 마십시오.

```powershell
& $P2S --repo $ProjectRoot renew --work-key $workKey --token $ownerToken
& $P2S --repo $ProjectRoot release --work-key $workKey --token $ownerToken
$taken = & $P2S --repo $ProjectRoot takeover --work-key $workKey --agent claude --reason 'Owner agreed to transfer work' | ConvertFrom-Json
$ownerToken = $taken.ownerToken
Remove-Variable taken
```

renew/release/takeover는 한꺼번에 실행할 순차 명령이 아니라 별도의 ownership 결정입니다.

## Documentation routing

`context`는 사람용 텍스트를 최대 8 KiB로 출력하며 최대 20 active record와 필요한 instruction path만 보여줍니다. 전체 legacy log를 매번 읽지 않습니다. `docs-route`는 JSON으로 `readAlways`, 최대 3개의 `readNow`, `updateAfter`, `verificationProfile`을 돌려줍니다. 기본 profile은 `read-only`이며 routing/required check가 충분한지는 project owner가 정해야 합니다.

`rationale`은 선택 이유이고 `updateAfter`는 자동 edit 목록이 아닌 configured condition입니다. built-in profile은 `read-only`, `targeted-change`, `contract-change`, `repository-policy`입니다.

```powershell
& $P2S --repo $ProjectRoot docs-route --change-type documentation --intent 'Update guide' --path 'README.md'
```

## Update and rollback

새 version은 설치본보다 엄격히 높아야 하며 supported downgrade/manual rollback은 없습니다.

```powershell
Set-Location -LiteralPath $CoordinatorRoot
& .\scripts\install.ps1 -Scope CurrentUser -Update -PythonLauncher 'py' -InstallRoot $InstallRoot -ClaudeSkillsRoot $ClaudeSkillsRoot -CodexPluginRoot $CodexPluginRoot
& $P2S version
```

update는 기존 ownership/hash를 먼저 검증합니다. 실패하면 자동 rollback하며 rollback 자체가 실패한 경우에만 retained transaction 위치를 보존해 보고합니다.

이전 실험 설치본 중 nested directory를 가진 것은 file-only hash manifest일 수 있습니다. 현재 hash는 directory 항목도 포함하므로 파일이 같아 보여도 update/uninstall이 `Owned content was modified`로 **안전하게 거부**될 수 있습니다. 설치본·사용자 데이터·오류를 보존하고, 유지보수자가 승인한 재설치 전에는 수정된 component와 그 안의 데이터를 backup·검토하십시오. marker/hash를 고치거나 force/bypass하지 마십시오.

## Detach versus uninstall

detach는 프로젝트의 P2S-managed instruction block만 지우고 `.agent-coordination` 기록을 보존합니다.

```powershell
$plan = & $P2S --repo $ProjectRoot detach | ConvertFrom-Json
$plan | ConvertTo-Json -Depth 20
& $P2S --repo $ProjectRoot detach --apply $plan.planId
```

uninstall은 local tool만 제거하고 detach·프로젝트 기록 삭제를 하지 않습니다. 둘 다 필요하면 launcher가 있을 때 detach를 먼저 하십시오. 삭제 단계는 atomic하지 않으므로 filesystem error 뒤 partial removal/metadata restoration error가 나면 그대로 보존하고 maintainer에게 문의하십시오.

```powershell
Set-Location -LiteralPath $CoordinatorRoot
& .\scripts\uninstall.ps1 -Scope CurrentUser -InstallRoot $InstallRoot -ClaudeSkillsRoot $ClaudeSkillsRoot -CodexPluginRoot $CodexPluginRoot
```

missing manifest나 modified component면 대상 경로를 추측해 삭제하지 않고 실패합니다.

## Legacy migration

`legacy-active`는 새 P2S claim/handoff를 막습니다. adopt는 `transition`이며 새 Work-Key와 legacy key를 두 workflow에 중복하지 않습니다. `migrate-legacy`는 legacy log/ledger를 읽고 archive 후보 plan을 만듭니다. source 파일을 지우지 않으며 active/ambiguous work는 자동 변환하거나 `p2s-active`로 전환하지 않습니다.

`new` setup만 `p2s-active`를 선택합니다. adopted project를 새 setup으로 활성화하지 말고 legacy/P2S duplicate Work-Key를 auto-merge하지 마십시오.

```powershell
$plan = & $P2S --repo $ProjectRoot migrate-legacy | ConvertFrom-Json
$plan | ConvertTo-Json -Depth 20
& $P2S --repo $ProjectRoot migrate-legacy --apply $plan.planId
```

Git/source drift가 있으면 새 plan을 만들고, legacy/P2S 중복 Work-Key는 project owner와 해결하십시오.

## Worktree limitation

claim/runtime index는 checkout별 로컬 상태입니다. Git worktree는 파일은 격리하지만 cross-worktree claim registry를 만들지 않습니다. branch/integration은 명시적으로 조정해야 합니다.

## Troubleshooting

```powershell
& $P2S version
& $P2S --repo $ProjectRoot doctor
& $P2S --repo $ProjectRoot doctor --setup --json
```

| 문제 | 조치 |
| --- | --- |
| Launcher를 찾지 못함 | 실제 install root로 `$P2S`를 다시 만드십시오. PATH는 바뀌지 않습니다. |
| plan-id mismatch | 현재 상태로 새 plan을 만들고 다시 검토하십시오. |
| foreign/modified install | 파일·오류를 보존하고 ownership 검증을 우회하지 말고 maintainer에게 문의하십시오. |
| claim overlap/stale | Work-Key·scope·owner를 확인하고 release 또는 reasoned takeover를 조정하십시오. |
| snapshot drift | 현재 변경을 검토하고 partial/reopen을 사용하십시오. |

성공 exit code는 0입니다. 실패 stderr를 성공 JSON으로 parse하지 마십시오.

## CLI reference

모든 명령은 `& $P2S --repo $ProjectRoot COMMAND` 형식입니다. `--repo`는 command 앞에 오며 생략하면 현재 디렉터리입니다.

| Command | 주요 옵션 |
| --- | --- |
| `setup` | `--mode new/adopt/repair`, `[--apply PLAN_ID]` |
| `context` | `[--path PATH]`, `[--work-key KEY]` |
| `claim` | `--work-key --agent --path --summary` |
| `renew`, `release` | `--work-key --token` |
| `takeover` | `--work-key --agent --reason` |
| `docs-route` | `--change-type --intent`, `[--path]` |
| `handoff` | `--work-key --report`, `[--token]`, `[--keep-claim]` |
| `consume`, `reopen` | `--work-key`, reopen은 `--reason` 필요 |
| `finalize` | `--work-key --verification --memory-disposition --evidence-file`, partial이면 `--next-lifecycle active/blocked` |
| `doctor` | `[--setup]`, `[--json]` |
| `migrate-legacy`, `detach` | `[--apply PLAN_ID]` |
| `version` | command-specific option 없음 |

`context`는 text, `doctor`는 text 또는 `--json`, 나머지 successful structured command는 JSON입니다. `claim`/`takeover` JSON에는 민감한 owner token이 포함됩니다.

## Development and tests

coordinator repository에서 실행합니다.

```powershell
Set-Location -LiteralPath $CoordinatorRoot
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -e '.[test]'
& .\.venv\Scripts\python.exe -m p2s_coord --help
& .\.venv\Scripts\python.exe -m pytest
```

설계는 [design specification](docs/specs/2026-08-31-p2s-agent-coordination-design.md)과 [hardening plan](docs/plans/2026-09-06-p2s-agent-coordinator-hardening.md)을 참조하십시오. 계약 변경 시 두 언어 문서를 함께 갱신하십시오.
