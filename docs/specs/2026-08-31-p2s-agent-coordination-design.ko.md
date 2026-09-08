# P2S 에이전트 협업 설계 명세서

> 상태: 최종 사용자 검토용 개정 초안
> 날짜: 2026-08-31
> 개정: 2026-08-31 최종 점검 반영
> 제품명: P2S Agent Coordinator
> 플러그인 ID: `p2s-agent-coordination`
> 영문 원본: `2026-08-31-p2s-agent-coordination-design.md`

## 1. 목적

P2S Agent Coordinator는 같은 저장소에서 Codex와 Claude Code를 함께 사용하는 사용자를 위한 로컬 우선 협업 플러그인이다. 반복적인 문맥 읽기를 줄이고, 코드 수정 전에 동시 작업 충돌을 보이며, 에이전트 보고나 메모리를 구현 사실로 오인하지 않는 증거 기반 인수인계를 유지한다.

플러그인은 하나의 Git 추적 원본 저장소에서 배포한다. Codex와 Claude Code에는 각 역할에 맞는 얇은 진입 스킬을 설치하고, 두 도구는 같은 로컬 협업 명령을 호출한다.

## 2. 목표

1. 일반 작업은 과거 로그 전체가 아닌 짧은 Active Index에서 시작한다.
2. 중요한 수정 전 에이전트가 파일 범위를 예약하고 충돌을 발견한다.
3. 지속되어야 하는 인수인계 증거는 안정적인 `Work-Key`별로 묶는다.
4. Claude Code가 Codex 인수인계를 다시 검증한 뒤에만 완료 처리와 Claude 전용 memory 갱신을 한다.
5. 항상 읽는 압축 운영 지침과 요청된 변경에 관계 있는 하위 문서만 선택하고, 코드 변경이 문서에 영향을 줄 때만 최신화한다.
6. 현재 파일, Git 상태, 실행한 테스트를 최상위 사실 근거로 보존한다.
7. 신규 프로젝트와 `math_play` 같은 기존 프로젝트 모두에 기존 지침·스킬·로그·메모리를 덮어쓰지 않고 설치한다.

## 3. 비목표

- 버전 1에는 네트워크 서비스, 데이터베이스, 데몬, 클라우드 저장소, 백그라운드 폴링을 넣지 않는다.
- 코드 자동 수정, 문서 자동 재작성, commit, push, 배포, 레거시 기록 삭제를 하지 않는다.
- 파일 예약을 운영체제 수준 보안 경계라고 주장하지 않는다.
- Codex 또는 공용 명령이 Claude Code memory에 직접 쓰지 않는다.
- 사용자가 dry-run 결과를 검토하기 전에는 기존 인수인계 파일을 이전하지 않는다.
- 강한 편집 격리가 필요할 때 Git worktree를 대체하지 않는다.
- 모든 Markdown 파일을 의미적으로 스캔하거나 문서 내용을 자동 분류하지 않는다.
- 버전 1에서는 서로 다른 Git worktree 사이의 claim·메시지를 동기화하지 않는다.

## 4. 설계 원칙

### 4.1 서술보다 증거

`git status`, 현재 checkout, 현재 `HEAD`, diff 내용, 테스트 결과가 구현 사실을 결정한다. handoff 파일, ledger, Claude memory는 재개를 돕는 자료이며 반드시 다시 검증한다.

### 4.2 작은 색인, 필요할 때만 깊게 조회

일반 작업 시작 시 협업 상태로 읽는 것은 제한된 Active Index뿐이다. 프로젝트의 `rootInstructionPaths`는 항상 필요한 압축 운영 지도이지만 CLI가 내용을 다시 출력하지 않고 경로만 안내한다. 상세 handoff는 같은 `Work-Key`일 때만 읽고, archive는 시작 문맥에 넣지 않는다.

### 4.3 권고형 조율, 명시적 격리

claim은 수정 전 충돌을 보여 줘 실수를 막는다. 그러나 도구를 우회해 직접 파일을 수정하는 에이전트를 막지는 못한다. 의미 있는 병렬 코드 수정에는 별도 worktree가 최종 수단이다.

### 4.4 프로젝트 규칙은 프로젝트가 소유

플러그인은 프로젝트의 아키텍처·게임·UI·문서 규칙을 자체 스킬에 복사하지 않는다. 해당 프로젝트의 규칙 진입점과 문서 인덱스가 어디인지 기록할 뿐이다.

### 4.5 반복 실행 가능한 setup

setup을 다시 실행해도 지정 marker 블록과 협업 소유 상태만 갱신한다. 기존 `AGENTS.md`, `CLAUDE.md`, `.claude` 폴더, 프로젝트 고유 인수인계 자료를 삭제하지 않는다. 기존 규칙과 P2S 규칙이 충돌할 때는 승인된 marker가 새 Work-Key의 전환 우선순위를 명시한다.

## 5. 구성 요소

```text
P2S-Agent-Coordinator 원본 저장소
  ├─ Codex 플러그인 메타데이터와 Codex 스킬 진입점
  ├─ Claude 호환 스킬 템플릿
  ├─ 표준 라이브러리만 쓰는 Python 협업 CLI
  ├─ Windows용 PowerShell 설치 래퍼
  └─ 테스트와 fixture

대상 프로젝트
  ├─ 기존 AGENTS.md / CLAUDE.md      marker 블록 외에는 보존
  ├─ .agent-coordination/            플러그인 관리 프로젝트 상태
  └─ 기존 로그, ledger, memory        레거시/프로젝트 자료로 보존
```

### 5.1 공용 명령

`p2s-coord`만 협업 상태를 쓴다. Python 표준 라이브러리만 사용하고 로컬에서 실행한다. `context`는 사람이 읽는 텍스트를 기본으로 출력하며 8KiB로 제한한다. 상태를 변경하는 명령과 구조화된 조회 명령은 에이전트가 안정적으로 소비할 수 있도록 기본 출력이 JSON이다. `doctor`는 사람이 읽는 텍스트가 기본이며 `--json`을 제공한다. `version`은 runtime 패키지 버전만 보고하고, `doctor --setup`은 runtime/plugin/skills/config-schema 호환성을 보고한다.

### 5.2 스킬

| 스킬 | 주 역할 | 쓰기 범위 |
|---|---|---|
| `p2s-coordination-setup` | 사용자 요청에 따른 프로젝트 초기화·adopt | 확인 뒤 setup 소유 config와 marker 블록 |
| `p2s-coordination-start` | Codex 또는 Claude의 범위 있는 작업 시작 | 중요한 수정의 claim/runtime 상태 |
| `p2s-coordination-docs-route` | 필요한 문서와 작업 후 최신화 후보 선택 | 기본적으로 없음. 필요하면 handoff 후보만 |
| `p2s-coordination-handoff` | 구현자 작업 결과 기록 | Work-Key handoff 한 건 |
| `p2s-coordination-consume` | Claude Code의 재검증과 완료 처리 | ledger/archive/runtime, Claude memory는 Claude 전용 흐름으로 |
| `p2s-coordination-doctor` | 오래되거나 모순된 상태 진단 | 명시적 repair 외에는 없음 |

스킬 파일은 짧은 행동 지침만 둔다. 상태 검증, 원자적 쓰기, 출력 형식은 `p2s-coord`에 한 번만 구현하며 스킬마다 중복하지 않는다.

### 5.3 설치·업데이트·제거 모델

`P2S-Agent-Coordinator` Git 저장소가 배포 정본이다. 설치 래퍼는 버전이 지정된 로컬 runtime과 얇은 실행 래퍼를 기본적으로 `%USERPROFILE%\\.p2s-agent-coordinator` 아래에 설치하고, Codex에는 `.codex-plugin/plugin.json` 기반 개인 플러그인을 등록하며, Claude Code에는 사용자 범위 `p2s-coordination-*` 스킬을 설치한다. 대상 프로젝트에는 도구 바이너리나 사용자 PC 절대 경로를 복사하지 않고 `.agent-coordination` 상태와 marker만 둔다.

업데이트는 새 버전을 나란히 설치한 뒤 `current` 포인터를 원자적으로 전환한다. 실패하면 이전 버전이 계속 동작한다. 제거는 설치된 P2S runtime·플러그인·스킬과 명시 승인된 marker만 제거할 수 있다. 프로젝트의 handoff, ledger, archive, 레거시 로그는 자동 삭제하지 않는다. `p2s-coord version`은 runtime 패키지 버전만 보고하고, `doctor --setup`은 runtime/plugin/skills/config-schema 호환성을 보고한다.

## 6. 대상 프로젝트 파일 구조

```text
.agent-coordination/
  config.json                 # Git 추적. setup 결과, 운영 지침, 라우팅·검증·전환 정책
  ledger.md                   # Git 추적. Work-Key당 짧은 최종 한 행
  runtime/                    # Git ignore. 같은 worktree의 실시간 상태
    active.json               # 제한된 Active Index
    claims/                   # 예약된 정규화 경로마다 JSON 하나
    locks/                    # 짧게 유지되는 상태 갱신 잠금
  handoffs/                   # Git 추적. 처리 대기 Work-Key 기록
    <work-key>.md
  archive/                    # Git 추적. 완료 상세 기록을 년-월별 보관
```

`runtime/`은 현재 로컬 실행 상태라 Git ignore한다. `handoffs/`, `archive/`, `ledger.md`는 장기 프로젝트 기록이다. claim 조율 범위는 하나의 같은 checkout이다. 별도 worktree는 독립 runtime을 가지므로 서로의 claim을 보지 않으며, Git의 소스 격리와 이후 merge가 충돌 관리를 담당한다. 버전 1은 worktree 사이의 예약·메시지 동기화를 제공하지 않는다.

### 6.1 `config.json` 계약

설정에는 다음 필드를 둔다.

```json
{
  "schemaVersion": 1,
  "coordinationVersion": "1.0.0",
  "rootInstructionPaths": ["CLAUDE.md"],
  "documentRoutes": [],
  "verificationProfiles": {},
  "claimPolicy": {
    "requiredWhenFileCountAtLeast": 2,
    "requiredChangeTypes": ["domain-logic", "data-contract", "security-rule"],
    "requiredWhenEstimatedMinutesAtLeast": 30,
    "defaultTtlMinutes": 120
  },
  "memoryPolicy": "durable-decisions-only",
  "legacy": {
    "state": "legacy-active"
  },
  "outputBudget": {
    "contextBytes": 8192,
    "activeRecordLimit": 20,
    "activeSummaryCharacters": 120,
    "conditionalDocumentLimit": 3
  }
}
```

모든 프로젝트 경로는 저장소 상대 경로이며 사용자 PC의 설치 절대 경로를 Git 추적 설정에 저장하지 않는다. setup이 발견한 값은 후보일 뿐이고, adopt dry-run에서 사용자가 확인한 뒤에만 실제 설정이 된다.

## 7. 상태 모델

### 7.1 생명주기와 검증 결과 분리

Work-Key의 진행 상태와 검증 결과를 한 필드에 섞지 않는다.

```text
Lifecycle:
active → handoff-pending → archived
   ↘ paused
   ↘ blocked

Verification:
unverified → partial → complete
                      ↘ accepted-no-change
                      ↘ superseded
```

- `active`: 에이전트가 작업 중이다.
- `paused`: 이유와 만료 시각을 기록하고 잠시 멈췄다.
- `blocked`: 외부 조건 또는 사용자 결정이 필요하다.
- `handoff-pending`: 구현자가 Claude의 독립 검증을 요청했다.
- `archived`: 모든 필수 항목이 종료 조건을 만족해 일반 시작 조회에서 제외됐다.
- `unverified`: 아직 Claude의 독립 검증이 없다.
- `partial`: 일부 항목만 검증됐거나 handoff 이후 사실 스냅샷이 달라졌다.
- `complete`: 요구된 모든 항목이 현재 프로젝트 사실과 검증됐다.
- `accepted-no-change`: 사용자가 현행 유지로 결정했고 정본에 근거가 남았다.
- `superseded`: 더 최신 결정으로 대체됐으며 대체 Work-Key 또는 Entry-ID가 있다.

`reopened`은 별도 영구 상태가 아니라 사건이다. archive된 Work-Key에서 새 증거나 회귀가 확인되면 생명주기를 `active`, 검증 결과를 `unverified` 또는 `partial`로 되돌리고 재개 이유를 이력에 추가한다.

### 7.2 하위 항목

실질적인 handoff에는 최소 한 개의 번호가 붙은 항목이 있다. 각 항목은 식별자, 요약, 범위, 검증 결과, 증거, 남은 위험을 가진다. 여러 결함 중 일부만 완료됐을 때 전체 Work-Key를 닫지 않는다. 모든 필수 항목이 `complete`, `accepted-no-change`, `superseded` 중 하나일 때만 archive할 수 있다.

### 7.3 Active Index 레코드

각 활성 레코드에는 다음만 넣는다.

```json
{
  "workKey": "choice-count-adaptive-expansion",
  "lifecycleState": "active",
  "verificationResult": "unverified",
  "owner": "codex",
  "scope": ["lib/pages/example.dart", "test/example_test.dart"],
  "baseHead": "0123456789abcdef",
  "claimedAt": "2026-08-31T10:00:00Z",
  "expiresAt": "2026-08-31T12:00:00Z",
  "summary": "선택지 수 정책 확장",
  "itemCounts": {"total": 2, "terminal": 0}
}
```

Active Index는 최대 20건이고 summary는 최대 120자다. 테스트 로그 전문, 전체 diff, memory 본문, 완료 이력을 넣지 않는다. 21번째 활성 작업은 기존 항목을 자동 퇴출하지 않고 오류로 거부하며, 사용자가 pause·정리·archive할 대상을 선택하게 한다.

### 7.4 Claim 레코드와 적용 기준

claim은 저장소 상대 경로를 정규화한 뒤 경로마다 파일 하나로 저장한다. `workKey`, `owner`, 무작위 owner token, `baseHead`, 생성/만료 시각, 경로를 담는다. 일치하는 Active Index 레코드가 `active` 또는 `paused`일 때만 유효하다.

기본적으로 코드·테스트 파일 두 개 이상, 공유 계약·게임/도메인 로직·데이터/보안 규칙, 30분 이상 예상되는 작업 중 하나면 claim이 필수다. 작은 읽기 전용 조사, 문서 오탈자, 한 파일의 국소적이고 쉽게 되돌릴 수 있는 수정은 생략할 수 있다. 프로젝트는 `claimPolicy`로 기준을 더 엄격하게 만들 수 있다.

경로는 저장소 루트 밖의 `..`를 거부하고, 슬래시를 통일하며, Windows에서는 대소문자 차이를 같은 경로로 본다. 디렉터리 claim은 모든 하위 경로와 겹친다. rename 또는 move는 이전 경로와 새 경로를 함께 claim한다.

## 8. 명령 계약

### 8.1 `setup`

```text
p2s-coord setup --mode new|adopt|repair
p2s-coord setup --mode new|adopt|repair --apply <plan-id>
```

동작:

1. 플래그가 없는 setup은 항상 읽기 전용 계획 모드다.
2. 대상이 Git 저장소인지 확인하고, 아니라면 Git 초기화가 필요하다고 보고할 뿐 자동 초기화하지 않는다.
3. `AGENTS.md`, `CLAUDE.md`, README, 기존 handoff 로그, 문서 인덱스, 문서화된 검증 명령을 찾는다.
4. 생성·수정 파일, marker 위치, 라우팅 후보, verification profile, 레거시 전환 상태를 계획으로 출력한다.
5. 계획에는 대상 파일 해시를 포함한 `plan-id`를 부여한다.
6. 사용자가 검토한 `plan-id`와 함께 `--apply`했을 때만 `.agent-coordination` 구조, 필요한 `.gitignore` 행, marker를 쓴다.
7. 적용 직전 대상 해시가 계획과 다르면 중단하고 새 계획을 요구한다.
8. 확신할 수 없는 진입점은 추측해 쓰지 않고 계획에 `unresolved: true` 후보로 표시한다.
9. setup 과정에서는 레거시 handoff를 삭제·변환하지 않는다.
10. 적용 뒤 `doctor --setup`을 실행해 생성/수정 경로와 상태를 보고한다.

기존 프로젝트에 agent rule, handoff 파일, durable memory 흐름 중 하나라도 있으면 `adopt`가 필수다. `math_play`은 반드시 `adopt`를 사용한다.

### 8.2 `context`

```text
p2s-coord context [--path <repo-path>] [--work-key <key>]
```

현재 `HEAD`, 짧은 Git status, 최대 20개의 Active Index와 `config.json`의 `rootInstructionPaths`만 읽는다. 출력의 `READ ALWAYS`에는 압축 운영 지침의 경로를 항상 넣지만 내용을 복제하지 않는다. `math_play`에서는 `CLAUDE.md`가 여기에 해당한다. 경로가 주어지면 그 경로와 겹치는 claim만 보인다. 상세 handoff는 같은 Work-Key를 명시한 경우에만 열며, 사람이 읽는 텍스트 출력은 8KiB를 넘지 않는다.

### 8.3 `claim`, `renew`, `release`, `takeover`

```text
p2s-coord claim --work-key <key> --agent codex|claude --path <repo-path> [--path <repo-path> ...] --summary <text>
p2s-coord renew --work-key <key> --token <owner-token>
p2s-coord release --work-key <key> --token <owner-token>
p2s-coord takeover --work-key <key> --agent codex|claude --reason <text>
```

`claim`은 다른 Work-Key가 가진 겹치는 live claim을 거부한다. claim 파일은 배타 생성하고 Active Index는 짧은 lock 안에서 갱신한다. claim은 다른 claim을 조용히 덮어쓰지 않는다. 만료됐다고 자동 삭제하지 않고 `doctor`가 `stale`로 보고한다. `takeover`는 명시 이유가 필요하며 이전 소유자를 이력에 남긴다.

같은 checkout의 에이전트만 claim을 공유한다. 다른 worktree에 대한 강한 격리는 Git이 담당하며, CLI는 보이지 않는 worktree claim이 존재한다고 추측하지 않는다.

### 8.4 `docs-route`

```text
p2s-coord docs-route --change-type ui|architecture|domain-logic|data-contract|security-rule|documentation|bug-fix --intent <text> [--path <repo-path> ...]
```

명령은 `config.json`만 읽고 확인된 라우팅 맵을 결정론적으로 적용한다. 스킬/에이전트가 자연어 intent를 보고 change type을 선택하고, CLI는 change type과 경로 glob으로 `rootInstructionPaths` 및 조건부 하위 문서 최대 1~3개를 고른다. `--intent`는 선택 근거와 handoff 감사 정보에 사용하며 CLI가 모든 Markdown을 의미적으로 스캔하는 입력으로 사용하지 않는다.

```text
READ ALWAYS: 1 root instruction path
READ NOW: 1-3 conditional paths
UPDATE AFTER: 1 path, only when public pattern changes
EVIDENCE: repository policy required only if documentation changes
```

라우팅 규칙에는 변경 유형, 선택적 경로 glob, 읽을 문서, 우선순위, 갱신 조건, verification profile이 있다. setup은 기존 문서 인덱스에서 후보 진입점을 발견하지만, adopt 계획에서 사용자가 확인한 규칙만 실제 설정에 쓴다. 변경 유형을 정직하게 판정하는 책임은 에이전트에게 있다. 명령은 문서 내용을 복사·수정하지 않는다.

`math_play`에서는 기존 `CLAUDE.md`의 변경 유형 표와 `development_guidelines/developer_guidelines_index.md`를 참조하게 하며, 긴 가이드 목록을 다시 복사하지 않는다.

### 8.5 `handoff`

```text
p2s-coord handoff --work-key <key> --report <report.json> [--token <owner-token>] [--keep-claim]
```

report에는 생명주기, 행동 요약, 번호가 붙은 하위 항목, 실제 실행한 테스트 명령과 exit code, 남은 위험, 문서 영향, `memoryCandidate`를 넣는다. CLI는 schema를 검증한 뒤 `handoffs/<work-key>.md`를 원자적으로 갱신하고 다음 사실 스냅샷을 직접 수집한다.

- `baseHead`와 `handoffHead`
- 변경 파일 목록과 staged/unstaged/untracked 구분
- 변경 파일별 SHA-256
- claim 범위와 handoff 시각
- 이전 Entry 계보

전체 diff와 테스트 로그 전문은 저장하지 않는다. claim이 있는 일반 `handoff-pending` 인계는 일치하는 `--token`을 요구하고 인계 기록 후 claim을 해제한다. claim 없이 시작한 작은 작업은 token 없이 인계할 수 있다. blocked 또는 paused 작업은 `--keep-claim`을 명시했을 때만 claim을 유지한다. claim 해제 뒤 파일 해시나 Git 사실이 바뀌면 consume이 `partial` 또는 reopen을 요구한다.

### 8.6 `consume`, `finalize`

Claude Code 스킬만 독립 재검증 후 호출한다.

```text
p2s-coord consume --work-key <key>
p2s-coord finalize --work-key <key> --verification complete|partial|accepted-no-change|superseded --memory-disposition updated|not-required|failed --evidence-file <evidence.json> [--next-lifecycle active|blocked]
p2s-coord reopen --work-key <key> --reason <text>
```

`consume`은 읽기 전용이며 선택한 Work-Key 계보, handoff 스냅샷과 현재 Git·파일 해시의 차이, 하위 항목, 해당 verification profile만 보여 준다. 성공을 단정하거나 다른 Work-Key·archive를 열지 않는다.

Claude 스킬은 현재 소스, HEAD 포함 여부, 요구된 테스트를 독립 검증하고 memory 정책을 판단한다. `durable-decisions-only`에서는 아키텍처 결정, 데이터·보안 계약, 장기 사용자 선택, 반복 참조할 프로젝트 규칙, 지속되는 중요한 위험만 memory가 필수다. 작은 버그 수정, 오탈자, 국소 리팩터링, 코드·테스트·문서에 충분히 남은 구현 사실은 `not-required`다.

`finalize`는 evidence schema, 모든 필수 하위 항목의 종료 조건, 스냅샷 일치, memory disposition을 검사한다. memory가 필수인데 `failed`이면 완료를 거부한다. 성공한 종료만 ledger 한 행을 갱신하고 archive한다. `partial`에는 `--next-lifecycle`이 필수이며 handoff를 유지한 채 `active` 또는 `blocked`로 돌린다. `reopen`은 기존 기록을 삭제하지 않고 사건과 이유를 추가한다.

공용 CLI는 누가 실행했는지 운영체제 수준으로 알 수 없다. 이 제한은 스킬 노출 분리와 감사 이력으로 강화하는 작업 규약이며 OS 보안 경계는 아니다.

### 8.7 `doctor`

```text
p2s-coord doctor [--setup] [--json]
```

`doctor`의 기본 출력은 사람이 읽는 텍스트이며 `--json`은 에이전트가 안정적으로 소비할 구조화된 출력을 선택한다. `doctor --setup`은 runtime/plugin/skills/config-schema 호환성을 포함한다.

읽기 전용 검사:

- 잘못된 JSON 또는 Markdown frontmatter
- 대응 handoff/claim 상태가 없는 Active Index 레코드
- 만료된 live claim
- `baseHead`가 현재 `HEAD`의 조상이 아닌 claim
- 겹치는 claim 파일
- Windows 대소문자·슬래시·상하위 디렉터리 정규화 뒤 겹치는 claim
- ledger에 없는 종료 handoff
- handoff 스냅샷과 현재 파일 해시 불일치
- 실수로 Git 추적된 runtime 폴더
- 중복/형식 오류 marker 블록
- 존재하지 않는 문서 라우팅 진입점
- 같은 Work-Key가 레거시와 P2S 양쪽에 존재하는 전환 충돌
- 설치 runtime, plugin, skill, config schema의 버전 불일치
- root instruction과 context 출력의 설정 예산 초과

종료 코드는 정상 `0`, 불일치 발견 `1`, 잘못된 setup 또는 호출 `2`다.

### 8.8 설치 수명주기와 프로젝트 분리

```powershell
./install.ps1 -Scope CurrentUser
./install.ps1 -Scope CurrentUser -Update
p2s-coord version
p2s-coord detach
p2s-coord detach --apply <plan-id>
./uninstall.ps1 -Scope CurrentUser
```

설치와 업데이트는 사용자 범위가 기본이며 PATH 변경이 필요하면 계획에 별도 표시하고 승인을 받는다. `detach`는 기본적으로 읽기 전용 계획을 만들고 승인된 plan-id가 있을 때만 지정 프로젝트의 P2S marker를 제거한다. `.agent-coordination` 기록은 보존한다. 전역 uninstall은 runtime·Codex plugin·Claude skill만 제거하며 프로젝트를 찾아다니며 수정하지 않는다.

### 8.9 사용자 문서와 언어 정책

저장소는 동일한 제품 동작을 설명하는 두 개의 사용자 안내서를 제공한다. `README.md`는 영어 기본 안내서이고 문서 첫 부분에서 `README.ko.md`로 연결한다. `README.ko.md`는 요약본이 아니라 동일한 설치·운영 범위를 설명하는 완전한 한국어 안내서이며 영어 문서로 되돌아가는 링크를 제공한다.

두 안내서에는 지원 환경과 설치 전 확인, 설치와 PATH 설정 및 진단, new/adopt 설정과 plan-id 적용, 전체 일상 협업 흐름, claim·owner token 안전 수칙, 업데이트와 복구, detach와 uninstall의 차이, 레거시 전환과 기록 보존, 문제 해결, 전체 CLI 요약을 실제 명령 예제와 함께 포함한다.

문서 예제는 구현된 CLI와 설치 스크립트로 검증한다. 아직 구현되지 않은 옵션이나 보장되지 않는 복구 동작을 문서에 먼저 약속하지 않는다. 설치·업데이트·제거 동작이 바뀌면 두 언어 문서를 같은 변경에서 함께 갱신한다.

## 9. 에이전트 작업 흐름

### 9.1 작은 읽기 전용 조사

```text
Agent → context
      → 코드와 필요한 라우팅 문서만 읽기
      → 결과 보고
```

조사 결과가 지속되어야 할 협업 결정이 되지 않는 한 claim, handoff, ledger 갱신, 문서 증거 검증은 필요 없다.

### 9.2 실질적 구현

```text
Agent → context --path                 # rootInstructionPaths 확인
      → 문서화된 동작 변경이면 docs-route --intent --path
      → claimPolicy 기준에 해당하면 claim
      → 수정과 집중 테스트
      → 항목화된 report로 handoff
Claude → Work-Key 한 건 consume
       → Git/파일 해시/테스트 독립 재검증
       → memoryDisposition 결정과 필요한 memory 갱신
       → 종료 조건을 만족할 때만 finalize
```

### 9.3 작업 중 발견한 무관한 문서 노후화

에이전트는 조용히 범위를 넓히지 않는다. 발견한 불일치의 경로와 내용을 현재 handoff에 `document-drift` 후보로 기록한다. 안전, 데이터 계약, 현재 작업 정확성에 영향을 주지 않는다면 별도 Work-Key가 된다.

### 9.4 강한 격리

두 번째 에이전트가 첫 handoff 전 같은 코드를 수정해야 하면 claim이 겹침을 보고한다. 한 소유자를 정하거나 순차 작업으로 바꾸거나 별도 Git worktree를 쓴다. 플러그인은 동시 소스 편집을 자동 병합하지 않는다.

## 10. 문서 라우팅 정책

문서 라우팅은 반드시 고려하지만 문서 수정은 항상 의무가 아니다.

| 변경 유형 | 읽기 | 갱신 조건 |
|---|---|---|
| 기존 계약을 보존하는 버그 수정 | 관련 로컬 코드/테스트, 필요할 때만 프로젝트 규칙 | 기본적으로 갱신 안 함 |
| UI 변경 | 관련 UI guide와 컴포넌트 규칙 | 공용 UI 패턴이 바뀔 때만 |
| 도메인/게임 로직 | 도메인 guide와 현재 호출 경로 | 계약, 진도, 생성 동작이 바뀌면 |
| 아키텍처/서비스 소유권 | 아키텍처 guide | 아키텍처 문서 영향 항상 평가 |
| 데이터/보안 계약 | 데이터/규칙 guide와 배포 계약 | 계약이 바뀌면 갱신 필수 |
| 문서 작업 | 증거 프로토콜과 대상 current-state 문서 | 증거 검증 필수 |

라우팅 맵은 프로젝트 설정이다. 모든 guide 경로를 중복하지 않고 기존 프로젝트 인덱스를 참조할 수 있다.

### 10.1 위험 기반 검증 프로필

문서 라우팅 규칙은 하나의 verification profile을 선택한다.

- `read-only`: 파일을 쓰지 않은 조사. 테스트 명령은 기본적으로 없음.
- `targeted-change`: 변경 경로에 직접 대응하는 단위·위젯·정적 검증.
- `contract-change`: 공유 API, 게임/도메인, 데이터/보안 계약의 영향 테스트와 관련 문서 확인.
- `repository-policy`: 문서 완료·아카이브·삭제처럼 프로젝트 정책 검증기가 요구되는 작업.

profile은 프로젝트가 확인한 필수 명령, 허용되는 skip 사유, 문서 증거 요구사항을 가진다. setup은 기존 검증 명령을 후보로만 제안한다. finalize는 필수 명령의 실제 command, exit code, 실행 시각이 evidence에 없거나 실패했으면 `complete`을 거부한다. 환경 때문에 실행할 수 없는 명령은 사유와 남은 위험을 남기고 `partial` 또는 `blocked`로 처리한다.

## 11. Setup과 adopt의 안전성

### 11.1 Marker 형식

```markdown
<!-- P2S_AGENT_COORDINATION:START -->
- P2S 상태: legacy-active | transition | p2s-active
- 항상 읽을 프로젝트 운영 지침과 context 진입 명령
- 새 Work-Key의 기록 정본과 레거시 규칙보다 우선하는 전환 규칙
- Codex handoff / Claude consume·finalize 역할
<!-- P2S_AGENT_COORDINATION:END -->
```

setup은 정확히 이 marker 안의 내용만 교체할 수 있다. 대상 지침 파일에 marker가 없으면 계획에서 추가 위치와 우선순위를 보여 주고, 승인된 plan-id로만 쓴다.

### 11.2 레거시 전환 상태

adopt는 기존 자료를 보존하는 것과 기존 시작·쓰기 규칙을 동시에 실행하는 것을 구분한다.

- `legacy-active`: 기존 체계만 정본이다. P2S 계획과 진단은 가능하지만 새 handoff를 쓰지 않는다.
- `transition`: 기존 pending Work-Key는 기존 체계에서 종료하거나 명시적으로 migrate한다. 새 Work-Key는 P2S에만 기록한다.
- `p2s-active`: P2S가 새 작업의 정본이다. 레거시 로그·원장은 읽기 전용 역사 또는 migration 입력이다.

transition marker는 새 Work-Key에 대해 기존의 “AGENT_WORK_LOG/LEDGER 전체 조회”와 “AGENT_WORK_LOG append” 규칙을 명시적으로 대체한다. 같은 Work-Key를 두 저장소에 쓰지 않는다. `context`과 `doctor`는 양쪽에 같은 Work-Key가 있으면 충돌로 보고하고 자동 병합하지 않는다.

`math_play`은 최초 adopt 적용 시 `transition`으로 시작한다. 기존 pending이 모두 닫히거나 승인된 migration으로 분류된 뒤 사용자 승인으로 `p2s-active`가 된다. 따라서 기존 자료를 삭제하지 않으면서도 새 작업이 구 로그와 새 handoff에 이중 기록되지 않는다.

### 11.3 레거시 이전

이전은 일반 setup에 포함하지 않는다.

```text
p2s-coord migrate-legacy
p2s-coord migrate-legacy --apply <plan-id>
```

플래그 없는 명령은 레거시 항목을 Work-Key별로 묶고 현재 Git과 비교해 active 후보, 종료 archive 후보, 모호, 무시로 분류한 읽기 전용 계획과 plan-id를 만든다. `--apply <plan-id>`는 대상 해시가 계획과 같을 때만 허용하며, 버전 1에서는 기존 레거시 원본 파일을 삭제하지 않는다.

## 12. 오류 처리와 복구

| 상황 | 필수 동작 |
|---|---|
| 대상이 Git 저장소가 아님 | setup은 전제 조건을 보고한다. 사용자가 별도 요청하지 않으면 Git을 초기화하지 않는다 |
| 승인된 setup 계획 뒤 대상 파일 변경 | plan-id 적용을 거부하고 새 읽기 전용 계획을 만든다 |
| 다른 live claim과 겹침 | claim을 거부하고 기존 Work-Key, 소유자, 경로, 만료 시각을 출력 |
| claim이 stale | doctor가 보고하며 명시 release/takeover 외에는 변경하지 않음 |
| Active Index가 20건 | 기존 항목을 자동 퇴출하지 않고 새 claim을 거부 |
| 쓰기 중 프로세스 종료 | 임시 파일 뒤 원자적 rename. doctor가 미완성 산출물 탐지 |
| handoff 이후 Git·파일 해시가 다름 | consume은 불일치를 보고하고 `partial` 또는 reopen을 요구 |
| 설정 문서 경로 없음 | docs-route는 설정 오류를 보고하며 대체 경로를 추측하지 않음 |
| 같은 Work-Key가 레거시와 P2S에 존재 | doctor는 전환 충돌로 보고하며 자동 병합·삭제하지 않음 |
| Claude memory 갱신 실패 | memory가 필수인 작업은 `complete` finalize 금지. handoff 유지 |
| 설치 버전과 config schema 불일치 | 쓰기 명령을 중단하고 version/repair 안내. 읽기 진단은 가능 |

## 13. 보안과 개인정보

- 상태 파일에는 자격 증명, 개인정보, 전체 테스트 로그, 대화 전문을 넣지 않는다.
- handoff에는 경로, commit ID, 파일 해시, 짧은 테스트 결과, 동작 요약, 위험만 기록한다.
- 플러그인은 외부 서비스로 데이터를 보내지 않는다.
- setup은 대상 프로젝트 지침이나 `.gitignore`를 쓰기 전에 확인을 받는다.
- 도구 권한과 파일 시스템 접근 권한은 프로젝트 소유자가 관리한다.

## 14. 인수 기준

### 14.1 Setup

- 플래그 없는 `setup`은 파일을 바꾸지 않고 발견 결과, 변경 계획, plan-id만 보고한다.
- `setup --mode new --apply <plan-id>`는 계획 대상이 변하지 않았을 때만 협업 소유 파일과 marker 블록을 만든다.
- `setup --mode adopt`는 기존 `AGENTS.md`, `CLAUDE.md`, handoff, ledger, `.claude` 내용을 보존한다.
- setup을 두 번 실행해도 marker 블록은 하나이며 `.gitignore` 행이 중복되지 않는다.
- `math_play` adopt는 `transition`으로 시작하고 새 Work-Key의 이중 기록을 금지한다.

### 14.2 협업 상태

- `context`는 archive를 읽지 않고, `rootInstructionPaths`를 항상 안내하며, 최대 20 활성 레코드와 8 KiB(8,192바이트) 이하를 출력한다.
- 같은 checkout의 두 번째 Work-Key는 대소문자·슬래시·디렉터리 포함 관계를 정규화한 겹치는 live path를 claim할 수 없다.
- 다른 worktree의 claim은 공유하지 않으며 이 제한을 출력과 문서에 명시한다.
- release에는 일치하는 owner token이 필요하다.
- stale claim은 명시 release/takeover 전까지 보인다.
- index 갱신 중단 뒤에도 doctor가 복구 가능한 상태를 탐지한다.
- 21번째 활성 항목은 기존 항목을 자동 퇴출하지 않는다.

### 14.3 Handoff와 완료 처리

- handoff는 에이전트 서술이 부정확해도 HEAD, 변경 상태, 파일별 SHA-256을 캡처한다.
- handoff는 번호가 붙은 하위 항목을 보존하고 일부 완료를 전체 완료로 승격하지 않는다.
- consume은 과거 전체 handoff가 아니라 선택 Work-Key 계보만 읽는다.
- consume은 handoff 스냅샷과 현재 파일이 다르면 완료를 단정하지 않는다.
- 종료 finalize는 모든 필수 항목, verification profile, memory disposition이 유효할 때만 ledger 한 줄을 만들고 상세를 삭제하지 않고 archive한다.
- `partial` 또는 실패 검증은 handoff를 active 또는 blocked로 남긴다.
- `partial` finalize는 `--next-lifecycle` 없이 실행할 수 없다.

### 14.4 문서 라우팅

- `docs-route`는 intent/path와 확인된 라우팅 맵으로 root 지침과 하위 문서 최대 1~3개를 선택한다.
- `docs-route`는 모든 Markdown 파일을 스캔하거나 문서를 수정하지 않는다.
- 버그 수정 route는 기본적으로 문서 갱신을 요구하지 않는다.
- 데이터/보안 route는 필요한 문서 영향을 식별한다.
- 무관한 노후화는 자동 수정이 아니라 후보로 기록한다.

### 14.5 설치 수명주기

- `version`은 runtime 패키지 버전만 보고하고, `doctor --setup`은 runtime, Codex plugin, Claude skill, config schema의 호환성을 보고한다.
- 업데이트 실패 뒤 이전 버전이 계속 실행된다.
- 제거는 P2S 소유 설치물과 승인된 marker만 제거하고 프로젝트 기록과 레거시 자료를 보존한다.
- detach는 기본적으로 읽기 전용이며 승인된 plan-id 없이 marker를 제거하지 않는다.
- Git 추적 설정에는 사용자별 절대 설치 경로가 없다.

### 14.6 토큰·출력 예산

- context는 최대 8 KiB(8,192바이트), Active Index는 최대 20건, summary는 최대 120자다.
- docs-route는 조건부 문서를 최대 3개 선택하고 문서 본문을 출력하지 않는다.
- 일반 시작은 legacy log/ledger, archive, 무관한 memory를 전체 조회하지 않는다.
- consume은 선택한 Work-Key만 조회한다.
- 사용자가 명시적으로 실행한 doctor와 migration 진단만 긴 출력을 허용한다.

## 15. 테스트 전략

### 15.1 단위 테스트

- 설정 schema와 상대 경로 검증
- Windows 경로 대소문자, 슬래시, `..`, 디렉터리 포함 관계
- claim 생성·renew·release·takeover와 owner token
- Active Index 20건 제한과 summary 길이
- 상태 전이, 하위 항목 종료 조건, memory disposition
- 파일 해시 스냅샷과 원자적 임시 파일 rename
- marker·`.gitignore` 반복 실행의 멱등성
- install/update/detach/uninstall의 소유 경로와 plan-id 검증
- docs-route 우선순위와 조건부 문서 3개 제한

### 15.2 통합 테스트

- 두 프로세스가 같은 경로를 동시에 claim할 때 한쪽만 성공
- 상태 갱신 중 프로세스 종료 뒤 doctor가 불일치 탐지
- handoff 뒤 파일을 변경하면 consume이 partial을 요구
- 일부 하위 항목만 완료됐을 때 finalize와 archive 거부
- memory가 필수인데 failed이면 complete 거부
- legacy와 P2S에 같은 Work-Key가 있으면 doctor 오류
- setup 계획 뒤 대상 파일이 바뀌면 plan-id 적용 거부
- 업데이트 실패 뒤 이전 runtime 실행 유지

### 15.3 Fixture와 종단 간 테스트

- 신규 최소 Git 프로젝트의 new setup
- 기존 AGENTS/CLAUDE/handoff를 가진 adopt 프로젝트
- `math_play` 구조를 복제한 fixture의 transition 흐름
- context 8 KiB(8,192바이트), active 20건, summary 120자, docs 3개 출력 예산
- 일반 context/consume이 archive·전체 legacy log·무관한 memory를 열지 않는 파일 접근 검증
- Windows PowerShell에서 설치 → setup 계획 → apply → claim → handoff → consume → finalize → update → uninstall

실제 `math_play`에는 fixture 테스트가 통과한 뒤 읽기 전용 adopt 계획만 실행한다. 사용자가 그 계획을 승인하기 전에는 프로젝트 파일을 수정하지 않는다.

## 16. 배포 단계

1. 저장소·플러그인·설치 runtime 골격과 version/update/uninstall.
2. 안전한 setup 계획, plan-id 적용, marker 멱등성.
3. 협업 상태 모델: context, claim, release, doctor.
4. 항목화된 handoff, 스냅샷, consume/finalize, ledger/archive.
5. 문서 라우팅, verification profile, memory disposition.
6. 레거시 transition/migration과 `math_play` adopt fixture.
7. Windows 종단 간 검증과 실제 `math_play` 읽기 전용 adopt 계획.

각 단계는 다음 단계 전에 독립 테스트를 통과해야 한다. 실제 프로젝트 파일은 `setup --mode adopt` 계획을 사용자가 검토하고 해당 plan-id 적용을 명시 승인한 뒤에만 바꾼다.

## 17. 명시적으로 미루는 결정

- 후속 버전에 claim 경고용 Git hook을 추가할지 여부
- claim TTL 갱신 알림을 추가할지 여부
- worktree 간 메시지 교환 필요 여부. 버전 1은 같은 작업 폴더만 조율
- 실시간 알림이나 외부 협업 서버 필요 여부
- 문서 인덱스의 의미 자동 분석 여부. 버전 1은 사용자 확인 라우팅 맵만 사용
