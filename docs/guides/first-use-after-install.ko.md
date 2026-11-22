# P2S 설치 직후 첫 사용 가이드

## 먼저 알아둘 점

`install.ps1 -Scope CurrentUser`는 현재 Windows 사용자 계정에 runtime, Codex plugin, JetBrains용 Codex 독립 skill 다섯 개, Claude Code skill 여섯 개를 설치할 뿐이다. 어떤 프로젝트의 코드·`CLAUDE.md`·`AGENTS.md`·`.agent-coordination`도 자동으로 바꾸지 않는다. installer는 PATH도 수정하지 않는다.

따라서 IDE를 재시작한 뒤, 모든 명령은 아래 절대 launcher를 사용한다. `p2s-coord`만 입력해 command-not-found가 난다면 설치 실패로 단정하지 말고 이 변수를 먼저 확인한다.

```powershell
$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'
& $P2S version
& $P2S --help
```

launcher가 없으면 설치·PATH 수정·프로젝트 setup을 섞지 않는다. [JetBrains IDE 설치 프롬프트](jetbrains-ide-install-prompts.ko.md)의 Claude Code 설치 전용 단계부터 다시 수행한다. 설치가 부분 삭제되어 P2S owner marker만 남은 `recoverable-partial` 상태는 사용자가 검토·승인한 경우에만 `-Recover`로 복구한다. foreign 파일·marker 불일치·unsafe 상태는 P2S가 삭제하거나 덮어쓰지 않는다.

JetBrains Codex IDE는 Codex plugin 안의 skills를 읽지 않고 `%USERPROFILE%\.agents\skills`의 독립 skills를 읽는다. P2S 1.0.2 이상 설치 후 IDE를 완전히 재시작한 뒤 `$p2s-coordination-start` 또는 `/skills`로 다섯 P2S skill이 보이는지 확인한다.

## 첫 프로젝트 연결 순서

### 1. 읽기 전용 설치·프로젝트 진단

현재 프로젝트를 열고 다음 명령만 실행한다.

```powershell
& $P2S --repo <현재 Git root> doctor --setup
& $P2S --repo <현재 Git root> doctor --setup --json
```

Codex에서는 `p2s-coordination-doctor` skill, Claude Code에서는 같은 이름의 P2S doctor skill이 이 단계에 맞는다. 이 진단은 프로젝트를 수정하지 않는다.

### 2. setup plan 생성

기존 프로젝트는 `adopt`, 새 Git 프로젝트는 `new`를 쓴다. 둘 다 아직 파일을 바꾸지 않는다.

```powershell
& $P2S --repo <현재 Git root> setup --mode adopt
```

planId, Git 상태, 변경 예정 파일, 기존 `CLAUDE.md`/`AGENTS.md` 영향, unresolved를 검토한다. 작업 중인 사용자 변경이 있으면 apply 전에 그 변경과 plan의 before-hash가 충돌하지 않는지 특히 확인한다.

### 3. 검토한 plan만 apply

사용자가 그 planId를 승인한 경우에만 실행한다.

```powershell
& $P2S --repo <현재 Git root> setup --mode adopt --apply <planId>
& $P2S --repo <현재 Git root> doctor --setup --json
```

이 시점에만 `.agent-coordination/`과 P2S가 관리하는 instruction marker block이 추가될 수 있다.

### 4. baseline을 ready로 올리기

처음 apply한 프로젝트는 `CONFIG_BASELINE` warning을 낼 수 있다. 이는 설치 실패가 아니라, 문서 라우팅과 verification command를 아직 프로젝트 소유자가 검토·선택하지 않았다는 뜻이다.

에이전트가 후보를 읽기 전용으로 조사한 뒤, 사용자가 고른 `rootInstructionPaths`, `documentRoutes`, `verificationProfiles`만 담은 selection JSON을 만든다. 이후에도 먼저 plan을 확인한다.

```powershell
& $P2S --repo <현재 Git root> configure --selection <selection.json>
& $P2S --repo <현재 Git root> configure --selection <selection.json> --apply <planId>
& $P2S --repo <현재 Git root> doctor --setup --json
```

`ready`는 root instruction·문서 route·검증 profile을 사용자 검토로 확정했다는 표시일 뿐, 특정 기능의 테스트 통과를 뜻하지는 않는다.

## 이후 일상 사용

프로젝트 연결 뒤 매 작업마다 모든 skill을 수동 실행할 필요는 없다. 작업 의도를 자연어로 말하면 description에 맞는 skill이 선택될 수 있다. 확실히 적용하려면 이름을 요청에 포함한다. 설치된 P2S skill은 `$P2S` 절대 launcher를 사용하도록 안내한다.

Ready 상태와 설치된 skill을 한 번에 읽기 전용으로 확인하려면 다음을 실행한다.

```powershell
& $P2S --repo <현재 Git root> selftest --json
```

`READY`가 아니면 각 check의 remediation을 따른다. selftest는 파일을 수정하지 않고 claim도 만들지 않는다.

| 상황 | 권장 skill | 예시 요청 |
| --- | --- | --- |
| 작업 시작·현재 규칙 확인 | `p2s-coordination-start` | `p2s-coordination-start을 사용해 lib/a.dart 수정 작업을 시작해줘.` |
| 필요한 문서 최소 조회 | `p2s-coordination-docs-route` | `이 data-contract 변경에 필요한 문서만 docs-route로 골라줘.` |
| 큰 작업 예약 | start 흐름의 claim | `두 파일과 데이터 규칙을 수정하니 claim을 만들고 시작해줘.` |
| Codex 작업 인계 | `p2s-coordination-handoff` | `이 Work-Key 작업을 Claude 검증용으로 handoff해줘.` |
| 문제 진단 | `p2s-coordination-doctor` | `P2S 상태를 doctor로 읽기 전용 진단해줘.` |

Claude Code는 handoff를 받은 뒤 `consume`으로 Git·코드·테스트를 독립 확인하고, evidence가 있을 때만 `finalize`한다. Codex가 handoff했다고 자동 완료되지는 않는다.

## 자동인 것과 아닌 것

| 항목 | 자동 여부 |
| --- | --- |
| 설치 뒤 IDE가 skill을 발견 | 보통 자동, 보이지 않으면 IDE 재시작 |
| 현재 프로젝트에 P2S 적용 | 자동 아님: setup plan과 사용자 승인 필요 |
| baseline에서 ready 설정 | 자동 아님: selection 검토·configure plan·승인 필요 |
| 작업에 맞는 skill 선택 | description에 따라 선택될 수 있음; 확실히 하려면 이름을 명시 |
| claim 생성 | 큰 작업에서는 권장하지만 자동 lock 아님 |
| Codex handoff 뒤 Claude 검증/finalize | 자동 아님: Claude Code가 독립 검증 후 수행 |

owner token은 Git, report, evidence, 채팅 전문에 기록하지 않는다. Git과 현재 작업 트리가 언제나 최종 사실이다.
