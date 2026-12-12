# P2S Agent Coordinator 상세 프로젝트 문서

작성 기준일: 2026-10-12 (Asia/Seoul)  
대상: 프로젝트 사용자, 유지보수 개발자, 이 프로젝트를 참고해 새 시스템을 설계할 사람과 AI 에이전트  
분석 기준: Git HEAD `55075d9`와 문서 작성 시점의 현재 작업 파일

> 이 문서는 소스 코드와 테스트를 읽어 작성한 구현 설명이다. 패키지 버전은 `1.0.2`, 협업 계약 버전은 `1.0.0`, 설정 스키마 버전은 `1`이다. 현재 작업 파일에는 커밋되지 않은 변경이 있으며, 특히 `configure`, readiness 설정, `selftest`, 관련 온보딩 변경을 포함한다. 이 문서를 배포된 `1.0.2` 설치본의 기능 보증으로 사용하지 말고, 사용할 설치본의 `--help`와 소스를 확인한다. 과거 진행 기록의 테스트 통과 수는 현재 작업 파일의 검증 결과가 아니다.

새 제품을 만들기 위한 설계 제안은 [재사용·확장 설계서](REUSE_AND_EXTENSION_BLUEPRINT.ko.md)를 참고한다. 이 문서는 현재 구현을 중심으로 설명한다.

## 목차

1. [프로젝트 목적과 범위](#1-프로젝트-목적과-범위)
2. [핵심 개념과 역할](#2-핵심-개념과-역할)
3. [시스템 아키텍처](#3-시스템-아키텍처)
4. [저장소와 대상 프로젝트 구조](#4-저장소와-대상-프로젝트-구조)
5. [데이터 계약과 상태 모델](#5-데이터-계약과-상태-모델)
6. [설치와 최초 설정](#6-설치와-최초-설정)
7. [일상 협업 절차](#7-일상-협업-절차)
8. [CLI 전체 참조](#8-cli-전체-참조)
9. [설정과 문서 라우팅](#9-설정과-문서-라우팅)
10. [안전한 변경과 저장 방식](#10-안전한-변경과-저장-방식)
11. [인계·검증·기억·보관](#11-인계검증기억보관)
12. [레거시 이전과 재개](#12-레거시-이전과-재개)
13. [설치기와 스킬 배포](#13-설치기와-스킬-배포)
14. [진단과 문제 해결](#14-진단과-문제-해결)
15. [테스트와 개발 절차](#15-테스트와-개발-절차)
16. [현재 구현의 경계와 개선 지점](#16-현재-구현의-경계와-개선-지점)
17. [소스 탐색 안내](#17-소스-탐색-안내)

## 1. 프로젝트 목적과 범위

### 1.1 해결하려는 문제

여러 코딩 에이전트가 같은 프로젝트에서 일할 때에는 코드 생성 능력 외에도 작업의 연속성과 책임 구분이 필요하다. 앞선 에이전트가 무엇을 했는지, 아직 확인하지 않은 항목이 무엇인지, 어떤 파일을 다른 에이전트가 다루는지 알 수 있어야 한다.

P2S는 다음 문제를 로컬 파일과 Git 기반 절차로 다룬다.

| 문제 | P2S의 대응 |
| --- | --- |
| 같은 파일을 동시에 변경 | 경로 범위를 가진 advisory claim과 겹침 검사 |
| 구현자가 완료라고 했지만 검증 근거가 부족 | item별 결과, report, 독립 evidence와 finalize 조건 |
| 인계 후 코드가 바뀌었는데 이전 검증을 재사용 | HEAD와 변경 파일 해시 snapshot 비교 |
| 매 작업마다 방대한 기록을 읽음 | 8 KiB context, 최대 20 active record, 최대 3 조건부 문서 |
| 이전 작업 방식의 기록과 새 기록이 충돌 | legacy 상태와 Work-Key 중복 검사, 검토 가능한 migration |
| 설치·업데이트가 사용자 파일을 덮어씀 | manifest, owner marker, payload hash, staging과 rollback |
| 작업마다 임시 사실을 장기 기억에 누적 | durable decision 중심의 memory disposition |

### 1.2 제품의 실제 형태

P2S는 Python CLI 패키지, Windows PowerShell 설치기, Codex 및 Claude Code용 스킬 문서로 구성된 로컬 협업 도구다. 패키지명은 `p2s-agent-coordinator`, 명령명은 `p2s-coord`, import 이름은 `p2s_coord`이다.

현재 런타임의 외부 Python 의존성은 없다. 표준 라이브러리로 JSON, 파일, 경로, 프로세스, 암호학적 해시, 잠금 등을 처리한다. 테스트 의존성으로 `pytest>=8.3,<9`를 선언한다. Python 요구 버전은 3.11 이상이다.

Windows 사용자 설치 흐름은 PowerShell 7, Git, 적절한 Python launcher를 전제로 한다. Python 파일 처리 코드에는 POSIX 분기도 있지만, 이것만으로 Linux/macOS 설치·배포까지 지원한다고 볼 수 없다.

### 1.3 도구가 수행하는 일과 에이전트가 수행하는 일

CLI는 협업 상태를 읽고 쓰고, 구조와 증거를 검사한다. 모델 API를 호출하거나 다른 에이전트를 실행하지 않는다. 코드 구현, 실제 테스트 실행, 장기 기억 파일의 내용 작성은 사용자 또는 에이전트가 수행한다.

예를 들어 `finalize`는 evidence에 기록된 명령이 설정의 필수 명령과 일치하고 성공했는지 검사한다. 그 명령을 직접 실행하지는 않는다. 따라서 P2S의 검증 계약은 제출된 증거의 일관성을 높이지만, 실제 실행 사실을 독립적으로 증명하는 실행 서비스는 아니다.

## 2. 핵심 개념과 역할

### 2.1 용어

| 용어 | 의미 |
| --- | --- |
| Coordinator repository | 지금 문서화하는 도구 자체의 저장소 |
| Target project | P2S를 적용하여 Codex와 Claude Code가 협업할 별도 프로젝트 |
| Work-Key | 하나의 작업 계보를 식별하는 문자열, 예: `DOC-001` |
| Work item | 작업 안의 검증 가능한 단위. 고유한 `id`, 요약, 필수 여부, 검증 결과를 가짐 |
| Claim | 한 checkout 안에서 특정 에이전트가 맡은 경로 범위에 대한 협업 신호 |
| Owner token | claim 소유 작업을 renew/release/handoff할 때 쓰는 비공개 토큰 |
| Active index | 현재 활동 중인 작업을 제한된 크기로 요약한 공개 메타데이터 |
| Report | 구현자가 handoff 명령에 제출하는 JSON |
| Handoff artifact | report에 Git provenance와 snapshot을 결합한 Markdown 파일 |
| Evidence | 검증자가 finalize 명령에 제출하는 item 결과와 명령 실행 기록 |
| Verification profile | 완료 전에 필요한 명령 문자열 목록 |
| Snapshot drift | 인계 시점의 HEAD 또는 공개 변경 파일 상태와 현재 상태의 불일치 |
| Archive | terminal finalize 결과를 남기는 장기 기록 |
| Ledger | archive를 찾아갈 수 있는 작업별 요약 색인 |
| Readiness | 문서와 검증 정책 검토 여부를 나타내는 `baseline`/`ready` 판단 |

handoff와 context에서 사용하는 Work-Key는 `[A-Za-z0-9][A-Za-z0-9._-]{0,127}` 형태다. 영문 또는 숫자로 시작하고 최대 128자이며 파일 경로처럼 사용할 수 없다. 일관성을 위해 claim 단계에서도 이 형식의 키를 사용한다. 모든 내부 서비스가 정확히 같은 시점에 동일한 키 검사를 수행하는 것은 아니다.

### 2.2 역할 분담

| 참여자 | 기본 책임 |
| --- | --- |
| 사용자·프로젝트 소유자 | 적용 범위, 중요 정책, 검증 명령, 레거시 충돌 해결 결정 |
| Codex | 필요한 문서 확인, 구현·조사, 작업 범위 claim, 검증 결과를 포함한 handoff |
| Claude Code | handoff consume, 현재 코드와 Git 독립 확인, 필수 명령 재실행, memory 판단, finalize |
| Python runtime | 입력 검증, 경로 검사, 상태 전이, 증거 계약 검사, 기록 생성 |
| PowerShell installer | 사용자 계정별 runtime·plugin·skills 설치, 업데이트, 복구, 제거 |

이 역할 분리는 스킬과 운영 절차에 의한 규칙이다. `finalize` CLI는 호출자의 실제 신원이 Claude인지 인증하지 않는다. `--agent`도 `codex` 또는 `claude`라는 표기를 받는 것이며 신원 인증 체계가 아니다.

### 2.3 사실의 우선순위

현재 코드, 현재 파일, Git 상태가 사실의 정본이다. report와 archive는 특정 시점의 기록이다. 과거 문서가 현재 구현과 다르면 코드를 확인하고 새 검증 결과로 판단한다.

이 원칙 때문에 P2S는 단순한 작업 메모보다 Git HEAD, 변경 경로, 파일 해시, 인계 provenance를 함께 다룬다.

## 3. 시스템 아키텍처

```mermaid
flowchart TD
    U[사용자 / Codex / Claude Code] --> S[역할별 SKILL.md]
    U --> C[p2s-coord CLI]
    S --> C
    C --> SET[setup / configure / mutation planning]
    C --> CTX[context / document routing]
    C --> CL[claim service]
    C --> HO[handoff service]
    C --> FI[consume / finalize]
    C --> LG[legacy / detach / reopen]
    C --> D[doctor / selftest]
    SET --> FS[대상 프로젝트의 .agent-coordination]
    CL --> FS
    HO --> FS
    FI --> FS
    LG --> FS
    CTX --> FS
    D --> FS
    CTX --> G[Git와 현재 작업 파일]
    HO --> G
    FI --> G
    D --> G
    P[PowerShell installer] --> I[사용자 계정 runtime / plugin / skills]
    I --> C
```

### 3.1 계층별 책임

1. **배포 계층**: 설치 경로와 설치물의 소유권을 관리한다. 대상 프로젝트에 setup을 대신 적용하지 않는다.
2. **에이전트 절차 계층**: SKILL.md가 에이전트에게 필요한 명령 순서와 역할 경계를 알려준다.
3. **CLI 계층**: argparse로 옵션을 해석하고 서비스에 전달하며 JSON 또는 텍스트를 출력한다.
4. **업무 서비스 계층**: claim, routing, handoff, finalize, migration 등의 규칙을 구현한다.
5. **파일·Git 기반 계층**: 원자적 파일 게시, 잠금, 제한된 프로세스 출력, snapshot을 제공한다.

### 3.2 CLI의 설계 특징

`cli.py`의 `build_parser()`가 공개 명령을 정의하고 `dispatch()`가 handler로 연결한다. handler는 대체로 얇으며 실제 규칙은 서비스 모듈에 있다. 성공 JSON은 `ensure_ascii=False`, `sort_keys=True`로 출력된다.

`version`은 설정을 읽기 전에 버전 문자열을 출력하고 종료한다. 설치 확인에 유용하다. 반면 대부분의 업무 명령은 대상 프로젝트의 `.agent-coordination/config.json`이 필요하다.

### 3.3 네트워크와 실행 환경

협업 runtime은 중앙 서버, 데이터베이스, 메시지 큐, OAuth 연결을 요구하지 않는다. 대상 프로젝트 내부 파일과 로컬 Git 명령을 사용한다. 이 구조는 오프라인 검토와 저장소 이동을 단순하게 하지만 여러 기기 사이의 상태 동기화는 제공하지 않는다.

## 4. 저장소와 대상 프로젝트 구조

### 4.1 도구 저장소

```text
P2S-Agent-Coordinator/
├─ pyproject.toml                  패키지·Python·CLI·pytest 설정
├─ README.md / README.ko.md        영문·한글 사용자 가이드
├─ .codex-plugin/plugin.json      Codex plugin 메타데이터
├─ src/p2s_coord/                 Python 구현
├─ scripts/
│  ├─ install.ps1                 설치·업데이트·명시적 복구
│  ├─ uninstall.ps1               소유권 확인 후 제거
│  └─ P2S.Install.psm1            해시·manifest·stage·swap 공통 로직
├─ skills/                        Codex 스킬 5개
├─ templates/claude/skills/        Claude 스킬 6개
├─ tests/                         단위·CLI·설치·E2E 테스트
└─ docs/
   ├─ guides/                    운영 가이드
   ├─ specs/                     시점별 설계 명세
   ├─ plans/                     구현 계획과 과거 진행 기록
   ├─ PROJECT_REFERENCE.ko.md     이 문서
   └─ REUSE_AND_EXTENSION_BLUEPRINT.ko.md
```

`.worktrees/`, `.venv/`, `__pycache__/`, `.pytest_cache/`, build 산출물은 `.gitignore`로 제외한다. `.worktrees/`는 개발 환경이며 제품 데이터 저장소가 아니다.

### 4.2 대상 프로젝트

```text
MyProject/
├─ AGENTS.md                      P2S managed block + 기존 지침
├─ CLAUDE.md                      모드에 따라 managed block 추가
└─ .agent-coordination/
   ├─ config.json                 협업 계약·경로·검증 정책
   ├─ .gitignore                  runtime/ 제외
   ├─ ledger.md                   완료·이전 기록 색인
   ├─ runtime/
   │  ├─ active.json              제한된 active index
   │  ├─ claims/<sha256>.json      비공개 owner token 포함
   │  └─ locks/                   active·handoff·finalize 잠금
   ├─ handoffs/<Work-Key>.md       현재 인계 기록
   └─ archive/
      ├─ <YYYY-MM>/<Work-Key>.md   완료 기록
      ├─ <YYYY-MM>/<Work-Key>.r1.md
      └─ legacy/                  레거시 이전 기록
```

setup은 설정, 지침 block, ignore, ledger의 초기 변경을 계획한다. runtime, handoffs, archive의 하위 경로는 관련 명령이 필요할 때 생성하므로 setup 직후 위 디렉터리가 모두 존재해야 하는 것은 아니다.

### 4.3 Git에 남길 정보

`runtime/`은 로컬 실행 상태이며 Git에 올리지 않는다. owner token이 들어 있기 때문이다. config, managed instruction, handoff, archive, ledger는 검토 가능한 기록이지만 실제 추적 여부는 프로젝트 정책에 따라 결정한다. 생성되었다고 자동 commit되는 것은 아니다.

doctor는 Git에 추적된 runtime을 `TRACKED_RUNTIME`으로 진단한다. `.gitignore`만 추가해도 이미 추적 중인 파일이 자동 제거되는 것은 아니므로 진단 결과를 별도로 처리해야 한다.

## 5. 데이터 계약과 상태 모델

### 5.1 버전 세 가지

| 이름 | 현재 값 | 쓰임 |
| --- | --- | --- |
| Package version | `1.0.2` | Python 패키지·plugin·설치본 호환성 |
| Coordination version | `1.0.0` | config가 선언하는 협업 계약 |
| Schema version | `1` | JSON 구조 버전 |

패키지가 변경될 때 협업 계약이 반드시 같은 값으로 바뀌는 것은 아니다. 현재 config validator는 지원 coordinationVersion과 schemaVersion의 정확한 일치를 요구한다.

### 5.2 lifecycle과 verification은 별도 축

| Lifecycle | 의미 |
| --- | --- |
| `active` | 구현 또는 추가 검증 진행 |
| `paused` | 일시 정지 |
| `blocked` | 외부 조건이나 결정이 없어 진행 불가 |
| `handoff-pending` | 검증자에게 인계되어 판단 대기 |
| `archived` | terminal 결과로 보관 |

| Verification | 의미 |
| --- | --- |
| `unverified` | 독립 검증 전 |
| `partial` | 일부만 확인되었거나 추가 작업 필요 |
| `complete` | 완료 판정 |
| `accepted-no-change` | 검토 후 변경 불필요 판정 |
| `superseded` | 다른 작업이나 결정으로 대체 |

예를 들어 구현자가 항목을 완료했다고 보고해도 handoff의 최상위 `verificationResult`는 처음에 `unverified`로 생성된다. 구현자의 보고와 검증자의 최종 판정을 분리하기 위한 구조다.

다음 그림은 정상 업무 흐름의 개요다. 모든 API 호출의 원자적 전이를 정의하는 형식 명세는 아니다.

```mermaid
flowchart LR
    A[active / unverified] --> H[handoff-pending / unverified]
    A --> P[paused 또는 blocked / claim 유지]
    P --> H
    H --> V[독립 검증]
    V --> T[archived / terminal]
    V --> R[active 또는 blocked / partial]
    R --> H
    T --> O[reopen / active]
    O --> H
```

Active index validator는 archived에는 terminal verification만 허용한다. 비보관 record에는 `unverified`, `partial`, `complete`를 허용한다. 이 데이터 유효성 범위와 일반 운영 흐름은 구분한다.

### 5.3 Claim 데이터

claim 파일에는 `workKey`, `owner`, `ownerToken`, `paths`, `summary`, `baseHead`, `claimedAt`, `updatedAt`, `expiresAt`가 저장된다. takeover 후에는 `previousOwner`, `reason`도 포함된다.

토큰은 `secrets.token_hex(24)`로 생성한 48자리 hex 문자열이다. 비교에는 `hmac.compare_digest`를 사용한다. 파일명은 Work-Key 문자열의 SHA-256이므로 Work-Key 자체를 경로에 직접 넣지 않는다.

토큰은 claim·takeover 성공 응답에만 반환하는 운영 계약을 갖는다. report, evidence, 공개 active index, 로그나 대화에 복사하지 않는다. 토큰 저장소는 암호화 금고가 아니며 같은 사용자 권한으로 로컬 파일에 접근할 수 있는 프로세스까지 차단하는 인증 경계도 아니다.

### 5.4 Active index의 canonical schema

```json
{
  "records": [
    {
      "workKey": "DOC-001",
      "lifecycleState": "active",
      "verificationResult": "unverified",
      "owner": "codex",
      "scope": ["docs/guide.md"],
      "baseHead": "<실제 Git commit ID>",
      "claimedAt": "2026-10-12T09:00:00Z",
      "updatedAt": "2026-10-12T09:00:00Z",
      "expiresAt": "2026-10-12T11:00:00Z",
      "summary": "사용 가이드 보완",
      "itemCounts": {"total": 0, "terminal": 0}
    }
  ]
}
```

위 JSON은 구조 설명이며 직접 상태 파일에 입력하는 템플릿이 아니다. 최상위 키는 정확히 `records`이고 record 키도 고정이다. record는 최대 20개, summary는 1~120자이다. scope는 정규화된 비어 있지 않은 상대 경로 목록이고 중복을 허용하지 않는다. 시간은 timezone을 포함한 ISO datetime이어야 한다.

`itemCounts.terminal`은 `total`보다 클 수 없고 두 값은 boolean이 아닌 0 이상의 정수여야 한다. 같은 Work-Key가 두 record에 들어갈 수 없다.

### 5.5 Memory disposition

| 값 | 의미와 제약 |
| --- | --- |
| `updated` | 검증자가 필요한 장기 기억 갱신을 수행했다고 선언 |
| `not-required` | 지속적으로 기억할 변경이 없다고 판단 |
| `failed` | 필요한 기억 처리가 실패. partial finalize에서만 허용 |

CLI는 실제 memory 파일을 갱신하거나 그 내용의 정확성을 확인하지 않는다. disposition은 절차 결과를 기록한다.

## 6. 설치와 최초 설정

### 6.1 사용자 설치와 프로젝트 설정의 구분

사용자 설치는 한 Windows 계정에 runtime과 skills를 배치하는 일이다. setup은 선택한 프로젝트에 협업 설정과 지침을 추가하는 일이다. 설치만으로 모든 프로젝트에 P2S가 적용되지 않는다.

기본 경로는 다음과 같다.

| 구성요소 | 기본 위치 |
| --- | --- |
| Runtime·launcher | `%USERPROFILE%\.p2s-agent-coordinator` |
| Codex plugin | `%USERPROFILE%\.codex\plugins\p2s-agent-coordination` |
| Codex 독립 skills | `%USERPROFILE%\.agents\skills` |
| Claude skills | `%USERPROFILE%\.claude\skills` |
| 프로젝트별 상태 | `<프로젝트>\.agent-coordination` |

설치기는 PATH를 자동 변경하지 않는다. 이후 예제는 다음 변수를 가정한다.

```powershell
$CoordinatorRoot = 'C:\Dev\P2S-Agent-Coordinator'
$ProjectRoot = 'C:\Dev\MyProject'
$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'
```

### 6.2 설치

```powershell
Set-Location -LiteralPath $CoordinatorRoot
& .\scripts\install.ps1 -Scope CurrentUser -PythonLauncher 'py'
& $P2S version
& $P2S --help
```

`-PythonLauncher`는 임의의 Python 실행 파일 경로를 의미하지 않는다. 설치기의 `-3 -c` 호출 계약을 만족하는 launcher여야 한다. launcher가 없거나 지원 Python을 찾지 못하면 설치 요구사항부터 해결한다.

custom root를 사용하면 설치·업데이트·제거 시 같은 root 집합을 전달한다. 설치 component root는 서로 같거나 포함 관계여서는 안 되며 로컬 drive-letter 경로를 사용한다. UNC와 링크된 root는 설치 안전 검사의 대상이 된다.

### 6.3 새 프로젝트

P2S는 Git 저장소를 초기화하거나 initial commit을 만들지 않는다. claim과 snapshot은 유효한 HEAD를 요구한다.

```powershell
# 새 디렉터리에만 실행한다.
New-Item -ItemType Directory -Path $ProjectRoot -ErrorAction Stop | Out-Null
git -C $ProjectRoot init
git -C $ProjectRoot commit --allow-empty -m 'Initialize project'

$plan = & $P2S --repo $ProjectRoot setup --mode new | ConvertFrom-Json
$plan | ConvertTo-Json -Depth 30
# 변경 경로와 unresolved를 검토한 다음 적용한다.
& $P2S --repo $ProjectRoot setup --mode new --apply $plan.planId
```

`new`는 AGENTS.md와 CLAUDE.md를 관리 대상으로 삼고 `p2s-active`를 설정한다. 기존 협업 기록이 있는 프로젝트를 강제로 활성화하는 용도로 사용하지 않는다.

### 6.4 기존 프로젝트 연결과 repair

```powershell
$plan = & $P2S --repo $ProjectRoot setup --mode adopt | ConvertFrom-Json
$plan | ConvertTo-Json -Depth 30
& $P2S --repo $ProjectRoot setup --mode adopt --apply $plan.planId
& $P2S --repo $ProjectRoot doctor --setup --json
```

`adopt`는 기존 root instruction을 찾아 block을 추가하고 `transition`으로 설정한다. AGENTS.md와 CLAUDE.md가 모두 없으면 CLAUDE.md를 대상으로 계획한다. 기존 ledger가 잘못된 구조이면 자동 덮어쓰지 않고 unresolved로 알린다.

`repair`는 이미 유효한 config의 legacy 상태를 보존한다. config를 읽을 수 없으면 기본 설정으로 대체하는 계획을 만들 수 있으므로 `configReplacementReason`을 확인해야 한다. repair가 사용자 정책을 자동 복원하는 것은 아니다.

### 6.5 Baseline을 ready로 만드는 configure

현재 작업 파일의 `configure`는 프로젝트 소유자가 선택한 지침·문서 라우팅·검증 명령을 plan/apply로 반영한다. selection JSON에는 정확히 다음 네 필드가 필요하다.

```json
{
  "rootInstructionPaths": ["AGENTS.md", "CLAUDE.md"],
  "documentRoutes": [
    {
      "changeType": "domain-logic",
      "pathGlobs": ["src/**"],
      "read": ["docs/domain-rules.md"],
      "verificationProfile": "contract-change",
      "priority": 100,
      "updateWhen": "도메인 규칙이나 외부 동작이 바뀌면 갱신"
    }
  ],
  "verificationProfiles": {
    "targeted-change": {"requiredCommands": ["python -m pytest tests/test_feature.py"]},
    "contract-change": {"requiredCommands": ["python -m pytest"]},
    "repository-policy": {"requiredCommands": ["git diff --check"]}
  },
  "documentRoutesReviewed": true
}
```

명령과 문서는 대상 프로젝트에 실제 존재하는 것으로 바꾼다. 위 예시의 `tests/test_feature.py`, `docs/domain-rules.md`는 이 저장소의 실제 파일을 가리키는 것이 아니다. JSON을 UTF-8 BOM 없이 별도 파일로 저장한다.

```powershell
$SelectionPath = 'C:\Temp\p2s-selection.json'
$plan = & $P2S --repo $ProjectRoot configure --selection $SelectionPath | ConvertFrom-Json
$plan | ConvertTo-Json -Depth 30
& $P2S --repo $ProjectRoot configure --selection $SelectionPath --apply $plan.planId
& $P2S --repo $ProjectRoot selftest --json
```

configure는 root 목록과 route 목록을 선택값으로 교체하고, 제출한 built-in profile의 명령을 갱신한다. 제출하지 않은 profile은 기존 값을 유지한다. 선택한 root instruction 파일의 존재를 확인한다. document 후보는 docs와 development_guidelines의 Markdown, package.json script 이름, CI workflow 경로에서 수집하지만, 그 후보가 정답임을 자동 판정하지 않는다.

readiness가 `ready`가 되는 조건은 root 목록이 비어 있지 않고, route 검토가 true이고, 검토 profile 목록이 하나 이상인 것이다. 모든 built-in profile에 실제 명령이 있어야 한다는 조건은 없다. 따라서 ready는 정책 검토 표시이며 충분한 테스트 보장과 다르다.

## 7. 일상 협업 절차

### 7.1 시작: context와 routing

```powershell
$workKey = 'DOC-001'
& $P2S --repo $ProjectRoot context --path 'README.md' --work-key $workKey
& $P2S --repo $ProjectRoot docs-route --change-type documentation --intent '첫 사용 가이드 보완' --path 'README.md'
```

context는 필수 지침 경로, HEAD, 제한된 Git status, 관련 active 작업과 선택한 handoff 일부를 보여준다. 지침 문서 전체를 대신 읽는 기능이 아니므로 에이전트는 출력된 필요한 파일을 실제로 읽는다.

### 7.2 Claim

기본 운영 임계값은 파일 수 2개 이상, `domain-logic`/`data-contract`/`security-rule` 변경, 예상 30분 이상 중 하나다. 기본 TTL은 120분이다.

이 임계값은 config와 스킬이 제공하는 절차다. claim CLI는 change type이나 예상 시간을 받지 않으므로 모든 변경을 감시하여 claim을 강제하지 않는다. 에이전트가 절차를 따라야 한다.

```powershell
$claim = & $P2S --repo $ProjectRoot claim --work-key $workKey --agent codex --path 'README.md' --summary '첫 사용 가이드 보완' | ConvertFrom-Json
$ownerToken = $claim.ownerToken
Remove-Variable claim
```

JSON을 그대로 출력하여 토큰을 대화나 로그에 남기지 않는다. 경로는 여러 `--path`로 전달할 수 있다. 현재 구현은 동일 경로와 상하위 디렉터리 범위가 겹치면 거부한다. `src`와 `src/a.py`는 겹치지만 `src/a`와 `src/ab`는 겹치지 않는다. Windows에서는 대소문자를 정규화하여 비교한다.

TTL이 지났다고 claim을 자동 삭제하거나 그 범위를 자유롭게 쓰는 것은 아니다. doctor가 stale을 알리고 명시적 조정을 요구한다. takeover는 사유와 새 owner를 기록하고 토큰을 교체한다. 자동 만료만으로 독점권을 빼앗는 분산 lease는 아니다.

### 7.3 작업·검증·인계

코드를 변경한 뒤 프로젝트가 선택한 명령을 실제 실행한다. report에 성공 여부와 미확인 항목, 위험, 문서 영향을 적는다. report 작성법은 11절을 참고한다.

```powershell
$ReportPath = 'C:\Temp\p2s-report.json'
& $P2S --repo $ProjectRoot handoff --work-key $workKey --report $ReportPath --token $ownerToken
if ($LASTEXITCODE -ne 0) { throw 'Handoff failed; preserve the token and error.' }
Remove-Variable ownerToken
```

일반 handoff는 claim을 해제하고 검증 대기 상태로 넘긴다. paused/blocked 상태로 claim을 유지할 때는 해당 lifecycle의 report와 `--keep-claim`을 사용한다. 현재 CLI는 keep-claim이 없을 때 `handoff-pending`만 허용한다.

### 7.4 독립 검증과 완료

```powershell
& $P2S --repo $ProjectRoot consume --work-key $workKey
# Claude가 현재 코드와 Git을 확인하고 필수 명령을 재실행하여 evidence를 저장한다.
$EvidencePath = 'C:\Temp\p2s-evidence.json'
& $P2S --repo $ProjectRoot finalize --work-key $workKey --verification complete --memory-disposition not-required --evidence-file $EvidencePath
```

snapshot이 일치하지 않거나 필수 항목을 확인하지 못했다면 terminal 결과를 선언하지 않는다. partial로 `active` 또는 `blocked`에 되돌리고 필요한 작업과 새 handoff를 준비한다.

### 7.5 긴 작업과 ownership 변경

```powershell
# 아래 명령들은 상황별 선택지이며 한 번에 이어서 실행할 명령이 아니다.
& $P2S --repo $ProjectRoot renew --work-key $workKey --token $ownerToken
& $P2S --repo $ProjectRoot release --work-key $workKey --token $ownerToken
$transfer = & $P2S --repo $ProjectRoot takeover --work-key $workKey --agent claude --reason '기존 담당자와 작업 이전 합의' | ConvertFrom-Json
$ownerToken = $transfer.ownerToken
Remove-Variable transfer
```

takeover는 기존 token 없이 사유를 받아 수행되므로 실제 합의와 운영 규칙이 중요하다. CLI 자체가 합의의 진위를 인증하지 않는다.

## 8. CLI 전체 참조

모든 업무 명령은 `p2s-coord --repo <Git worktree root> COMMAND` 형태다. `--repo`는 하위 명령 앞에 둔다. 생략하면 현재 디렉터리를 사용한다. snapshot 관련 명령에는 저장소 하위 디렉터리 대신 Git worktree root를 전달한다.

| 명령 | 주요 옵션 | 결과와 변경 범위 |
| --- | --- | --- |
| `version` | 없음 | package version 텍스트, project config 불필요 |
| `setup` | `--mode new/adopt/repair`, `--apply PLAN_ID` | plan JSON 또는 일치한 plan 적용 |
| `configure` | `--selection FILE`, `--apply PLAN_ID` | 현재 작업 파일의 기능. 정책 선택 반영 계획 또는 적용 |
| `context` | 반복 `--path`, `--work-key` | 제한된 UTF-8 텍스트, 읽기 전용 |
| `docs-route` | `--change-type`, `--intent`, 반복 `--path` | route JSON, 읽기 전용 |
| `claim` | `--work-key`, `--agent codex/claude`, 반복 `--path`, `--summary` | private claim과 active record 생성, 토큰 반환 |
| `renew` | `--work-key`, `--token` | claim·active 만료 시각 갱신 |
| `release` | `--work-key`, `--token` | claim과 대응 active record 제거 |
| `takeover` | `--work-key`, `--agent`, `--reason` | owner 변경, 새 token 반환 |
| `handoff` | `--work-key`, `--report`, 선택 `--token`, `--keep-claim` | handoff 게시와 claim lifecycle 처리 |
| `consume` | `--work-key` | metadata·snapshot 비교 JSON, 읽기 전용 |
| `finalize` | `--work-key`, `--verification`, `--memory-disposition`, `--evidence-file`, 선택 `--next-lifecycle` | partial 기록 또는 archive·ledger 갱신 |
| `reopen` | `--work-key`, `--reason` | archive 계보를 새 작업 handoff로 재개 |
| `doctor` | `--setup`, `--json` | 상태·설치 진단, 읽기 전용 |
| `selftest` | `--json` | 현재 작업 파일의 기능. 설치·프로젝트 준비 검사 |
| `migrate-legacy` | `--apply PLAN_ID` | 검토 가능한 migration plan 또는 적용 |
| `detach` | `--apply PLAN_ID` | managed instruction block 제거 계획 또는 적용 |

`docs-route --change-type` 선택지는 `ui`, `architecture`, `domain-logic`, `data-contract`, `security-rule`, `documentation`, `bug-fix`이다. `finalize --verification`은 `complete`, `accepted-no-change`, `superseded`, `partial`을 받는다. partial에는 `--next-lifecycle active/blocked`가 필수이며 terminal 결과에는 이를 넣을 수 없다.

### 8.1 출력과 exit code

| 상황 | 코드·출력 |
| --- | --- |
| 정상 성공 | `0` |
| ConflictError·PlanChangedError·StateConsistencyError | `1`, stderr 오류 |
| ConfigError·GitError 등 P2SError 기본값 | `2`, stderr 오류 |
| argparse 옵션 오류 | 일반적으로 `2` |
| doctor | issue 없음 `0`, 일반 상태 문제 `1`, 설정·설치 관련 지정 문제 `2` |
| selftest | 모든 check PASS `0`, 아니면 `2` |

context와 version은 텍스트다. doctor와 selftest는 옵션에 따라 텍스트 또는 JSON이다. 나머지 정상 구조화 명령은 JSON이다. 모든 오류가 구조화 JSON은 아니며 예상 밖의 예외까지 항상 P2SError로 정규화되는 것도 아니다. 자동화 코드는 먼저 프로세스 종료 코드를 확인한 뒤 stdout을 파싱한다.

## 9. 설정과 문서 라우팅

### 9.1 config.json 주요 필드

| 필드 | 기본값 또는 역할 |
| --- | --- |
| `schemaVersion` | `1` |
| `coordinationVersion` | `1.0.0` |
| `rootInstructionPaths` | 기본 `[]`, setup에서 managed root 추가 |
| `documentRoutes` | 기본 `[]`, 변경 종류·경로별 문서 선택 |
| `verificationProfiles` | built-in 4개, 기본 requiredCommands는 빈 배열 |
| `readiness` | route 검토 false, profile 검토 목록 빈 배열 |
| `claimPolicy` | 파일 수·변경 종류·예상 시간·TTL |
| `memoryPolicy` | `durable-decisions-only` |
| `legacy.state` | default_config에서는 `legacy-active`, setup 모드에서 조정 |
| `outputBudget.contextBytes` | `8192` |
| `outputBudget.activeRecordLimit` | `20` |
| `outputBudget.activeSummaryCharacters` | `120` |
| `outputBudget.conditionalDocumentLimit` | `3` |

outputBudget 네 값은 현재 config validator에서 고정값이다. 원하는 숫자로 바꾸어 자원 제한을 해제하는 설정이 아니다. readiness 필드가 없는 과거 config는 load validation 중 baseline 기본값을 메모리에 추가한다.

### 9.2 built-in verification profile

| Profile | 의도 |
| --- | --- |
| `read-only` | 읽기 중심 작업 |
| `targeted-change` | 국소 구현 변경 |
| `contract-change` | 데이터·도메인·보안 계약 변경 |
| `repository-policy` | 문서·저장소 운영 규칙 변경 |

이 이름만으로 실제 검증이 실행되는 것은 아니다. 기본 명령이 비어 있으므로 프로젝트가 정해야 한다. config validator는 추가 profile을 허용하지만 현재 configure selection은 built-in 이름만 받는다. CLI 옵션의 change type 집합과 config가 받아들이는 문자열 범위도 동일한 범용 확장 API로 간주하지 않는다.

### 9.3 라우팅 알고리즘

1. 요청 change type과 같은 route를 찾는다.
2. 요청 경로와 route의 `pathGlobs`를 비교한다.
3. priority가 높은 route부터 정렬하고 동률에는 canonical tie-break를 적용한다.
4. 선택한 문서를 중복 제거하여 최대 3개를 `readNow`로 반환한다.
5. 최상위 일치 route 하나의 profile을 선택한다. 여러 profile을 합성하지 않는다.
6. `updateWhen` 문자열들을 중복 제거하여 `updateAfter`에 반환한다.
7. 일치 route가 없으면 profile은 `read-only`, 조건부 문서 목록은 비어 있다.

glob의 `*`는 경로 segment 하나에서 매칭하고 `**`는 여러 디렉터리 깊이를 포함한다. Windows에서는 경로 비교를 casefold한다. `intent`는 rationale 작성에 사용되며 의미를 추론해 route를 선택하는 AI 검색 입력이 아니다.

`readAlways`는 root instruction 목록이다. routing 함수는 문서 내용을 열지 않는다. `updateAfter`는 문서 자동 수정 목록이 아니라 갱신 조건 문자열이다. route가 있는데 `--path`를 생략하면 해당 route를 기대대로 선택하지 못할 수 있으므로 변경 경로를 명시한다.

### 9.4 Context 제한의 의미

context는 최대 8192 UTF-8 byte이므로 한국어 글자 수와 byte 수가 다르다. active summary 저장 제한 120자와 화면의 byte 제한도 서로 다르다. 출력은 필요할 때 축약 marker와 해시 지문을 사용한다.

선택된 Work-Key handoff에는 별도 약 2 KiB excerpt 제한이 있다. context는 전체 archive와 legacy 기록을 매번 읽는 기능을 피한다. 더 자세한 검토가 필요하면 선택한 작업 기록만 별도로 읽는다.

## 10. 안전한 변경과 저장 방식

### 10.1 Plan/apply

setup, configure, migrate-legacy, detach는 먼저 현재 파일을 읽어 MutationPlan을 만든다. plan에는 변경 경로, 원래 존재 여부, before/after 해시와 metadata가 반영된다. migration 등은 read-only 파일 observation과 Git 상태 observation도 함께 사용할 수 있다.

CLI의 기본 plan 출력은 `planId`, metadata, mutations의 경로·beforeHash·afterHash다. 전체 변경 내용의 unified diff를 자동 출력하는 계약은 아니다. 자세한 검토에는 해당 서비스의 preview와 대상 파일을 함께 본다.

`--apply` 호출은 저장된 계획을 무조건 실행하는 방식이 아니다. 현재 상태에서 계획을 다시 만들어 사용자에게 제시했던 planId와 비교한다. 동일하지 않으면 변경하지 않는다. apply 중에도 각 파일의 존재 여부·내용·canonical 경로를 다시 확인한다.

`존재하지 않는 파일`과 `존재하는 빈 파일`은 내용 해시가 같을 수 있어도 존재 여부가 다르므로 다른 plan 상태다. 이 구분은 외부 파일 생성과 계획 사이의 충돌을 발견하는 데 필요하다.

### 10.2 Rollback

apply 중 실패하면 이미 쓴 파일을 앞선 상태로 복구하려고 한다. 복구 시에도 자신이 쓴 결과인지와 경로가 바뀌지 않았는지 확인하여 다른 프로세스의 후속 변경을 덮어쓰는 것을 피한다. 새로 만든 부모 디렉터리는 자신이 만들었고 비어 있는 경우에만 정리한다.

이 방식은 여러 파일의 데이터베이스 트랜잭션과 같지 않다. 프로세스 강제 종료, 외부 편집, 파일시스템 오류에서는 중간 상태가 남을 수 있다. 원래 오류와 rollback 오류를 함께 보존해야 하는 이유다.

### 10.3 Atomic 파일 게시와 잠금

`atomic.py`는 임시 파일 작성, 원자적 교체 또는 exclusive creation, 정체성 확인 후 삭제를 제공한다. POSIX의 directory descriptor와 Windows handle 기반 코드를 각각 갖는다.

claim과 index 수정, handoff와 finalize 등에서는 OS-backed `recoverable_lock`을 사용한다. 함수 import 별칭이 `exclusive_lock`이어도 실제 구현은 recoverable_lock일 수 있으므로 호출 이름만 보고 판단하지 않는다. 프로세스가 종료되면 OS 잠금은 풀릴 수 있고 lock 파일 자체는 남을 수 있다. 따라서 `.lock` 파일 존재만으로 작업 중이거나 stale이라고 판정하지 않는다.

### 10.4 Path와 입력 안전성

중요한 입출력에는 상대 경로 검증, 저장소 탈출 차단, symlink/reparse point 검사, 일반 파일 검사, 읽기 전후 identity 검사, 입력 크기 제한을 조합한다. report와 evidence는 한정된 파일 descriptor로 읽고, 읽는 동안 경로나 내용이 교체되는 경우를 탐지하려고 한다.

각 모듈이 정확히 같은 안전 검사를 동일한 깊이로 공유하는 것은 아니다. 이 구현을 외부 공격자가 자유롭게 파일을 바꾸는 환경의 완전한 샌드박스로 해석해서는 안 된다.

### 10.5 Advisory claim과 내부 lock의 차이

claim은 사람이 따라야 할 업무 범위를 나타낸다. claim이 있어도 운영체제가 다른 편집기의 코드 쓰기를 금지하지 않는다. 내부 lock은 P2S 프로세스끼리 상태 파일을 동시에 갱신하지 않도록 한다. 둘은 보호 대상이 다르다.

별도 Git worktree는 코드 파일을 분리하지만 claim registry를 공유하지 않는다. 따라서 여러 worktree의 충돌과 최종 통합은 별도 조정이 필요하다.

## 11. 인계·검증·기억·보관

### 11.1 Report 계약

report는 최대 256 KiB인 일반 UTF-8 JSON 파일이다. 필수 필드는 다음과 같다.

```json
{
  "lifecycleState": "handoff-pending",
  "summary": "첫 사용 가이드의 설치 순서와 확인 절차를 보완했다.",
  "items": [
    {
      "id": "DOC-1",
      "summary": "설치 후 프로젝트 연결 절차 확인",
      "required": true,
      "verification": "unverified",
      "evidence": ["README.md 변경 내용을 독립 검토해야 함"],
      "risks": []
    }
  ],
  "tests": [
    {"command": "git diff --check", "exitCode": 0}
  ],
  "risks": [],
  "documentImpact": ["README.md 사용 순서 수정"],
  "memoryCandidate": false,
  "memoryReasons": [],
  "verificationProfile": "repository-policy",
  "updates": []
}
```

이 JSON의 test 결과는 구조를 보여주는 예시다. 실제 실행 결과로 바꾸어 제출해야 한다. report의 tests에는 정확히 `command`, integer `exitCode`만 넣는다. 검증 evidence의 test와 달리 `executedAt`을 넣지 않는다.

item에는 정확히 필수 `id`, `summary`, `required`, `verification`과 선택 `evidence`, `risks`를 사용한다. item ID는 고유해야 하며 items는 비어 있을 수 없다. collection 제한은 256개, 개별 문자열 제한은 UTF-8 16 KiB, JSON depth 제한은 64다. `required`와 `memoryCandidate`는 boolean이다. 최상위 선택 필드는 `updates`이며 임의 필드 추가는 거부된다.

PowerShell 7에서는 다음 형태로 저장할 수 있다.

```powershell
$report | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath $ReportPath -Encoding utf8NoBOM
```

### 11.2 Handoff artifact

handoff는 `.agent-coordination/handoffs/<Work-Key>.md`에 생성된다. `---` 구분자 안에 JSON metadata를 넣고 뒤에 Markdown 요약을 둔다. 일반 YAML front matter처럼 보이지만 CLI가 사용하는 구조는 JSON 계약이다.

metadata에는 report 내용 외에도 schemaVersion, workKey, recordedAt, lifecycle, verificationResult, profile, claimScope, claimOwner, baseHead, handoffHead, snapshot이 포함된다. ownerToken은 공개 metadata에 넣지 않는다.

claim이 있으면 시작 시점 baseHead와 owner·scope를 유지한다. handoffHead는 인계 시점 HEAD다. claim이 없는 인계에서는 baseHead가 인계 HEAD에 대응한다. baseHead는 Git object format에 맞는 실제 commit ID인지 검사한다.

최대 handoff 파일 크기는 1 MiB다. 같은 증거로 재호출하는 경우와 현재 계보를 갱신하는 경우를 구분한다. 상충하는 provenance를 다른 작업의 인계인 것처럼 덮어쓰는 것은 거부한다.

### 11.3 Snapshot

snapshot은 다음 정보를 갖는다.

```json
{
  "head": "<실제 HEAD>",
  "files": {
    "src/example.py": {
      "classification": " M",
      "sha256": "<64자리 SHA-256 또는 missing>"
    }
  }
}
```

Git porcelain status의 변경·untracked 경로를 정렬하고 실제 파일 hash를 계산한다. rename/copy는 관련 경로를 다룬다. 읽을 수 없거나 일반 파일의 정체성을 안전하게 확인할 수 없으면 `missing` marker를 사용한다.

다음 정보는 snapshot의 공개 변경 경로 집합에서 제외된다.

- `.agent-coordination/runtime`
- `.agent-coordination/handoffs`
- `.agent-coordination/archive`
- `.agent-coordination/ledger.md`
- `AGENT_WORK_LOG.md`

협업 기록을 쓴 행위 자체가 인계 후 코드 drift처럼 보이지 않도록 하기 위한 제외다. Git ignore 파일은 기본 status 경로 집합에 나타나지 않으며, snapshot은 모든 파일의 백업이 아니다. HEAD가 clean tracked 파일의 기준을 나타내고, 변경 파일의 현재 내용을 hash로 보강하는 구조다. staged 파일의 index blob 전체를 별도 저장하는 구조도 아니다.

snapshot은 claim scope 안의 파일만 보는 것이 아니라 제외 목록을 뺀 공개 변경 상태를 본다. 따라서 다른 작업의 변경이나 HEAD 이동도 terminal finalize를 막을 수 있다. 최대 경로 관련 상한은 4096이다.

### 11.4 Consume

consume은 handoff schema를 검증하고 현재 snapshot과 비교한다. 결과의 `snapshotMatches`는 파일 집합·분류·hash와 HEAD가 모두 일치하는지 나타낸다. `changedPaths`는 불일치 경로이고 `headMatches`는 HEAD 일치를 별도로 보여준다.

consume은 기록을 소비하여 삭제하거나 lifecycle을 변경하지 않는다. 동일 Work-Key를 다시 읽을 수 있다. 또한 snapshot 일치는 코드가 올바르다는 뜻이 아니므로 실제 요구와 테스트를 독립적으로 확인해야 한다.

### 11.5 Evidence 계약

evidence는 최대 1 MiB인 일반 UTF-8 JSON 파일이며 최상위에는 정확히 `items`, `tests`가 필요하다.

```json
{
  "items": {
    "DOC-1": "complete"
  },
  "tests": [
    {
      "command": "git diff --check",
      "exitCode": 0,
      "executedAt": "2026-10-12T09:30:00Z"
    }
  ]
}
```

위 timestamp와 결과 역시 예시다. 실제 검증 시각과 결과로 바꾼다. item 결과는 `complete`, `accepted-no-change`, `superseded` 중 하나여야 한다. 알 수 없는 item ID는 거부한다. terminal finalize에는 모든 required item에 명시적인 evidence가 필요하다.

profile의 requiredCommands는 문자열을 정확히 비교한다. 예를 들어 `python -m pytest`와 `py -3.12 -m pytest`는 같은 것으로 자동 해석하지 않는다. 각 필수 명령은 한 번의 evidence record를 가져야 한다. 누락·중복·실패·불완전 기록은 profile 검사를 통과하지 못한다.

현재 profile 검사는 `executedAt`의 비어 있지 않은 문자열 여부를 확인하지만 신뢰된 시계나 실제 프로세스 실행 로그로 검증하지 않는다. exitCode도 helper에서 범위 내 정수 또는 정수 문자열을 처리하므로 예제처럼 정수로 통일하는 것이 좋다.

### 11.6 Durable memory 판단

현재 terminal finalize에서 기억 갱신을 필수로 만드는 reason은 다음 문자열이다.

`architecture`, `data-contract`, `security-rule`, `durable-user-decision`, `project-rule`, `persistent-risk`

이 reason 중 하나가 있으면 `memory-disposition updated`가 필요하다. `memoryCandidate=true`만으로 필수 갱신이 되는 것은 아니다. 구현의 실제 조건은 memoryReasons와 위 집합의 교집합이다.

일시적인 테스트 실행 결과, 임시 파일 위치, 단발성 진행 상황은 장기 기억보다 handoff와 archive에 남기는 것이 기본 취지다. 반면 설계 선택, 데이터 계약, 지속되는 사용자 결정, 반복되는 위험은 장기 기억 후보가 된다.

### 11.7 Terminal finalize와 partial finalize

terminal finalize는 다음 조건을 확인한다.

1. handoff와 evidence 구조가 유효하다.
2. required item별 terminal evidence가 있다.
3. 선택한 profile이 존재하고 필수 명령 evidence가 통과한다.
4. durable memory가 필요하면 disposition이 updated이다.
5. 현재 snapshot이 인계 snapshot과 일치한다.

이후 월별 archive를 게시하고 ledger 행을 반영하고 active 상태를 정리한 뒤 현재 handoff를 제거한다. archive 이름은 최초 `<key>.md`, 재개 후 `<key>.rN.md` 형태다. fingerprint가 기록과 증거의 일관성을 확인하는 데 사용된다.

여러 파일이 한 번에 원자적으로 변경되는 것은 아니다. 중간 실패 후 같은 증거로 재호출하면 기존 archive, ledger, generation을 검사하여 수렴하도록 경로를 제공한다. 다른 증거로 바꾸어 재시도하면 기존 기록과 충돌할 수 있다.

partial finalize는 handoff에 결과를 남기고 `active` 또는 `blocked`로 유지한다. snapshot drift 상태에서도 추가 작업을 위한 partial은 가능하다. 일반 변경 실패에는 원본 복구를 시도하며, 프로세스 중단 뒤 자동 복구 데몬이 실행되는 구조는 아니다.

## 12. 레거시 이전과 재개

### 12.1 Legacy 상태

| 상태 | 의미 |
| --- | --- |
| `legacy-active` | 기존 협업 흐름이 주도. 새 P2S claim/handoff를 차단 |
| `transition` | 기존 기록을 보존하며 새 Work-Key로 P2S 사용 |
| `p2s-active` | P2S를 주 협업 흐름으로 사용 |

adopt는 transition을 선택한다. migration이 모든 active 작업을 자동 완료 처리하거나 상태를 p2s-active로 자동 전환하지 않는다. 기존 key를 새 key와 중복 사용하지 않는다.

### 12.2 Migration

`legacy.py`는 `AGENT_WORK_LOG.md`, `AGENT_WORK_LEDGER.md` 같은 기존 자료에서 Work-Key와 상태·commit 근거를 읽는다. 명시적 label과 도달 가능한 commit 등을 확인하여 archive 후보와 미해결 항목을 분류한다.

```powershell
$plan = & $P2S --repo $ProjectRoot migrate-legacy | ConvertFrom-Json
$plan | ConvertTo-Json -Depth 40
& $P2S --repo $ProjectRoot migrate-legacy --apply $plan.planId
```

source와 Git 상태 observation이 바뀌면 기존 plan을 적용하지 않는다. 원본 legacy 파일은 삭제하지 않는다. active·ambiguous work는 사람이 검토해야 하고 legacy/P2S 중복 key를 자동 병합하지 않는다.

### 12.3 Reopen

```powershell
& $P2S --repo $ProjectRoot reopen --work-key 'DOC-001' --reason '추가 요구사항이 발견됨'
```

reopen은 기존 archive를 보존하면서 재개 이유와 계보를 남긴다. 이후 새 인계와 검증을 거쳐 `.r1.md`, `.r2.md` 등 새 generation의 archive를 만들 수 있다. reopenHistory와 ledger generation은 재검증 이력을 구분하는 데 사용된다.

### 12.4 Detach와 uninstall

detach는 프로젝트 root instruction의 P2S managed block을 제거한다. `.agent-coordination` 기록을 자동 삭제하지 않는다. uninstall은 사용자 계정 설치물을 제거한다. 프로젝트 detach를 대신 수행하지 않는다.

```powershell
$plan = & $P2S --repo $ProjectRoot detach | ConvertFrom-Json
$plan | ConvertTo-Json -Depth 30
& $P2S --repo $ProjectRoot detach --apply $plan.planId
```

둘 다 필요하면 launcher를 사용할 수 있을 때 detach를 먼저 진행한다.

## 13. 설치기와 스킬 배포

### 13.1 설치 상태와 소유권

설치기는 install-manifest.json, current.json, component별 `.p2s-owner.json`, payload SHA-256을 사용한다. manifest는 packageVersion, installationId, component path·hash를 연결한다.

| 상태 | 처리 |
| --- | --- |
| `fresh` | 새 설치 가능 |
| `complete` | 일반 재설치를 거부하고 높은 버전의 `-Update` 요구 |
| `recoverable-partial` | 검토·명시적 복구 선택 후 `-Recover` 사용 |
| unsafe·foreign·modified | 파일과 오류를 보존하고 중단 |

component 내용이 달라졌거나 marker가 맞지 않으면 덮어쓰기 또는 제거하지 않는다. hash와 marker를 직접 고쳐 검사를 통과시키면 소유권 검사의 취지가 사라진다.

### 13.2 Install/update transaction

설치기는 transaction 디렉터리에 runtime, launcher, plugin, skills를 stage하고 검증한 뒤 대상 경로에 swap한다. operation 상태를 transaction.json에 기록하며 실패하면 반대 순서 복구를 시도한다. rollback까지 실패하면 transaction과 backup 위치를 유지하여 알린다.

업데이트할 package version은 기존보다 엄격히 높아야 한다. `-Update`와 `-Recover`는 동시에 사용할 수 없다. 같은 버전 덮어쓰기나 임의 downgrade 경로는 제공하지 않는다.

directory payload hash는 파일만이 아니라 디렉터리 항목도 포함한다. 과거 실험 설치본의 file-only hash와 현재 hash 계산이 다르면 내용이 같아 보여도 안전하게 거부될 수 있다.

### 13.3 Uninstall

uninstall은 먼저 manifest와 component 전체를 검증하고 소유한 것만 제거한다. unrelated 사용자 파일과 대상 프로젝트 기록은 제거 범위가 아니다. 제거 전체가 atomic transaction은 아니므로 파일시스템 오류가 발생하면 partial removal과 metadata 복구 오류를 보존해야 한다.

### 13.4 Codex와 Claude 스킬

| 스킬 | Codex | Claude | 책임 |
| --- | --- | --- | --- |
| `p2s-coordination-setup` | 있음 | 있음 | 프로젝트 연결·repair plan/apply |
| `p2s-coordination-start` | 있음 | 있음 | context·routing·claim 절차 |
| `p2s-coordination-docs-route` | 있음 | 있음 | 문서 경로 선택 |
| `p2s-coordination-handoff` | 있음 | 있음 | itemized report와 인계 |
| `p2s-coordination-consume` | 없음 | 있음 | 독립 검증·memory·finalize |
| `p2s-coordination-doctor` | 있음 | 있음 | 읽기 전용 진단 |

Codex plugin은 `.codex-plugin/plugin.json`과 `skills/`를 포함한다. 같은 Codex 스킬 5개를 사용자 `.agents/skills`에도 독립 배포하는 이유는 저장소 가이드상 JetBrains Codex IDE의 스킬 탐색 경로와 plugin 표시 차이를 보완하기 위해서다. 설치 뒤 실제 호스트에서 `/skills` 등으로 발견 여부를 확인한다.

스킬은 명령 실행 절차를 가르치는 얇은 어댑터다. 스킬 파일이 존재한다고 자동으로 모든 코드 변경에 P2S가 개입하는 것은 아니다. 브라우저의 Claude/ChatGPT가 로컬 스킬 폴더를 자동으로 읽는 것도 아니다.

## 14. 진단과 문제 해결

### 14.1 Doctor

doctor는 읽기 전용으로 config, Git HEAD, root instruction, marker, tracked runtime, claim/index 일관성, legacy 중복, handoff drift, archive/ledger를 검사한다. 손상 파일을 자동으로 고치거나 claim을 삭제하지 않는다.

| 코드 | 의미·다음 확인 |
| --- | --- |
| `INVALID_CONFIG` | config 구조·경로·Git root·HEAD 확인 |
| `VERSION_MISMATCH` | 협업 계약 버전 확인 |
| `TRACKED_RUNTIME` | private runtime이 Git 추적되는지 확인 |
| `MALFORMED_MARKER` | 중복·깨진 managed marker 확인 |
| `STALE_CLAIM` | owner·만료·작업 의도를 확인하고 조정 |
| `BASE_HEAD_DIVERGED` | claim 시작 commit과 현재 HEAD 계보 확인 |
| `OVERLAPPING_CLAIM` | 겹친 scope의 담당자 조정 |
| `ORPHAN_ACTIVE_RECORD` | claim/handoff 없는 active record의 원인 확인 |
| `ACTIVE_HANDOFF_MISMATCH` | partial lifecycle과 active 상태 비교 |
| `DUPLICATE_WORK_KEY` | legacy와 P2S 중복 작업을 소유자와 해결 |
| `SNAPSHOT_DRIFT` | 현재 diff 검토 후 partial·새 handoff·reopen 검토 |
| `MALFORMED_HANDOFF` | schema와 안전한 파일 읽기 조건 확인 |
| `ARCHIVE_LEDGER_MISMATCH` | generation·fingerprint·archive 경로 확인 |
| `MISSING_LEDGER_ROW` | archive와 ledger 계보 복구 경로 확인 |
| `INTERRUPTED_WRITE` | 중단된 임시 파일과 원본 보존 |
| `DIAGNOSTIC_LIMIT` | 진단 상한을 넘는 데이터 규모 확인 |

doctor는 bounded 진단을 지향한다. 문서 256개/8 MiB, claim 20개, scope 4096개, handoff 20개, archive 4096개 등 검사 상한이 있다. 이 값들은 전체 업무 용량의 단일 설정이 아니라 각 진단 경로의 작업량 제한이다.

### 14.2 Doctor --setup과 custom root

`doctor --setup`은 runtime current pointer, package version, plugin manifest, Codex·Claude 스킬 존재 여부와 project config를 함께 보고한다. 설치기와 동일한 전체 ownership/hash audit를 수행하는 명령은 아니다.

진단 root는 다음 환경변수로 지정할 수 있다.

```powershell
$env:P2S_INSTALL_ROOT = 'C:\Tools\P2S'
$env:P2S_CODEX_PLUGIN_ROOT = 'C:\Tools\P2S-CodexPlugin'
$env:P2S_CODEX_SKILLS_ROOT = 'C:\Tools\CodexSkills'
$env:P2S_CLAUDE_SKILLS_ROOT = 'C:\Tools\ClaudeSkills'
& $P2S --repo $ProjectRoot doctor --setup --json
```

기본값과 다른 설치를 진단할 때 실제 root를 맞춘다. 스킬 파일의 존재·읽기 가능성은 에이전트 호스트에서 실제 사용 가능하다는 완전한 검증이 아니다.

### 14.3 Selftest

현재 selftest는 installation, codex-plugin, codex-skills, claude-skills, project-doctor, readiness, managed-instructions를 check 목록으로 보고한다. config를 읽지 못하면 project-config 실패를 추가한다. 결과에는 `ready`, `checks`, `issues`, `mutated:false`, `claimCreated:false`가 있다.

이 명령은 claim이나 handoff를 만들어보는 E2E 테스트가 아니다. 테스트 명령을 실행하지 않고 준비 상태를 검사한다. rootInstructionPaths의 모든 파일에 managed marker가 있는지도 확인하므로 임의 README를 root로 선택하면 configure는 통과해도 selftest의 managed-instructions는 실패할 수 있다.

### 14.4 운영 시 복구 원칙

plan mismatch이면 새 plan을 만들고 현재 경로·변경 내용을 검토한다. overlap이면 owner와 scope를 조정한다. snapshot drift이면 먼저 실제 변경을 확인한다. modified install이면 원본과 오류를 남기고 소유권 우회 없이 처리한다.

상태 파일을 임의로 편집하여 오류를 숨기거나 `.lock`이 있다는 이유만으로 삭제하지 않는다. 복구 실패에서는 마지막 알려진 정상 상태와 실패한 operation을 구분하여 보존한다.

## 15. 테스트와 개발 절차

### 15.1 환경

```powershell
Set-Location -LiteralPath $CoordinatorRoot
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -e '.[test]'
& .\.venv\Scripts\python.exe -m p2s_coord --help
& .\.venv\Scripts\python.exe -m pytest
```

위 Python 버전은 지원 범위 안의 예시다. 실제 설치된 3.11 이상 interpreter를 사용한다. `python`이라는 명령이 존재해도 지원 버전인지 별도로 확인한다. 테스트 설정은 `pythonpath=["src"]`, `testpaths=["tests"]`, 기본 `-q`이다.

### 15.2 테스트 영역

| 파일군 | 검증 영역 |
| --- | --- |
| test_models/config/paths/markers | 상태 값, config 계약, 경로·marker 처리 |
| test_planning/atomic/final_quality | plan drift, rollback, 안전한 쓰기, 경로 교체 |
| test_claims/state_store | 겹침, owner token, index schema, 복구 |
| test_context_service/git_facts/routing | bounded context, Git 조회, glob·priority·명령 evidence |
| test_handoff/finalize | report·snapshot·provenance·terminal/partial·재시도 |
| test_legacy/doctor | 이전 기록 분류, 중복·진단·읽기 전용 동작 |
| test_configuration_service/setup_service | setup 계획, readiness 선택 반영 |
| test_cli | 옵션, 출력, exit code, CLI 업무 흐름, selftest |
| test_plugin_skills | plugin과 스킬의 배포 계약 |
| test_install_module/install_scripts | 소유권, manifest, stage·rollback·제거 |
| test_e2e | 통합 업무와 설치된 launcher 흐름 |
| test_version | package와 plugin 버전 일치 |

과거 진행 문서는 특정 날짜의 검증 결과를 담는다. 현재 환경·작업 파일에서 직접 실행하지 않은 테스트까지 통과했다고 보고해서는 안 된다. 설치 E2E는 파일시스템과 Windows 도구를 사용하므로 단위 테스트와 구분하여 결과를 기록한다.

### 15.3 변경 시 확인할 계약

CLI 옵션을 바꾸면 parser·handler·CLI tests·한영 가이드·스킬 예제를 함께 본다. 데이터 필드를 바꾸면 producer뿐 아니라 consumer, validator, doctor, migration, 재시도·reopen 경로까지 확인한다. 설치 component를 바꾸면 stage, manifest, hash, recovery, uninstall의 대칭성을 검토한다.

## 16. 현재 구현의 경계와 개선 지점

| 영역 | 현재 구현의 경계 | 확장할 때 필요한 결정 |
| --- | --- | --- |
| Agent orchestration | 모델 호출·task dispatch 없음 | 실행 어댑터와 권한 모델 |
| Identity | agent 문자열과 로컬 token | 인증된 실행 주체·역할 권한 |
| Claim | 같은 checkout의 협업 신호 | cross-worktree registry, TTL fencing |
| Test evidence | 제출 JSON의 일관성 검사 | 신뢰된 실행 runner와 실행 로그 |
| Memory | disposition·reason 검사 | memory provider, 실제 update 근거 |
| Storage | JSON·Markdown·여러 파일 | 중단 복구 journal 또는 transactional DB |
| Snapshot | HEAD + 공개 변경 경로 상태·hash | index blob·submodule·ignored 파일 정책 |
| Routing | 정적 change type·glob·priority | profile 합성·누락 경고·정책 검토 UX |
| Readiness | 최소 검토 표시 | 실제 테스트 coverage와 host 실행 검증 |
| Deployment | Windows 사용자 설치 중심 | OS별 배포와 지원 범위 검증 |
| Capacity | context·diagnostic 상한 | paging·archive index·대규모 조회 |

특히 현재 setup root block은 readiness/selftest를 안내하지만 배포 스킬과 README의 설명이 같은 시점의 완성도를 갖는다고 가정할 수 없다. 이번 문서는 현재 작업 파일의 구현 차이를 명시하고, 기존 코드나 지침을 수정하지 않는다.

## 17. 소스 탐색 안내

아래 링크는 이 문서 파일 기준의 상대 링크다. 새 문서를 저장소와 함께 옮겨도 탐색하기 쉽도록 구성했다.

| 질문 | 먼저 읽을 파일 |
| --- | --- |
| 어떤 명령이 있는가 | [cli.py](../src/p2s_coord/cli.py) |
| 초기 config와 검증 조건은 | [config.py](../src/p2s_coord/config.py) |
| 상태 이름은 | [models.py](../src/p2s_coord/models.py) |
| setup에서 무엇을 바꾸나 | [setup_service.py](../src/p2s_coord/setup_service.py) |
| ready는 어떻게 결정하나 | [configuration_service.py](../src/p2s_coord/configuration_service.py), [selftest.py](../src/p2s_coord/selftest.py) |
| plan-id와 rollback은 | [planning.py](../src/p2s_coord/planning.py) |
| 경로와 내부 lock은 | [paths.py](../src/p2s_coord/paths.py), [atomic.py](../src/p2s_coord/atomic.py) |
| claim과 active index는 | [claims.py](../src/p2s_coord/claims.py), [state_store.py](../src/p2s_coord/state_store.py) |
| 짧은 context와 문서 선택은 | [context_service.py](../src/p2s_coord/context_service.py), [routing.py](../src/p2s_coord/routing.py) |
| Git와 변경 파일 근거는 | [git_facts.py](../src/p2s_coord/git_facts.py), [snapshots.py](../src/p2s_coord/snapshots.py), [bounded_subprocess.py](../src/p2s_coord/bounded_subprocess.py) |
| report와 handoff는 | [handoff_service.py](../src/p2s_coord/handoff_service.py) |
| consume·memory·finalize는 | [finalize_service.py](../src/p2s_coord/finalize_service.py) |
| migration·reopen·detach는 | [legacy.py](../src/p2s_coord/legacy.py) |
| 진단 코드와 상한은 | [doctor.py](../src/p2s_coord/doctor.py) |
| 오류별 exit code는 | [errors.py](../src/p2s_coord/errors.py) |
| 설치 안전성과 배포는 | [install.ps1](../scripts/install.ps1), [P2S.Install.psm1](../scripts/P2S.Install.psm1), [uninstall.ps1](../scripts/uninstall.ps1) |

사용 순서는 [한글 README](../README.ko.md), [설치 직후 첫 사용 가이드](guides/first-use-after-install.ko.md), [JetBrains 설치 프롬프트](guides/jetbrains-ide-install-prompts.ko.md)를 함께 참고한다. 시점별 설계는 [최초 한글 설계](specs/2026-08-31-p2s-agent-coordination-design.ko.md), [안전한 온보딩·selftest 설계](../archive/old-design-docs/specs/2026-09-16-safe-onboarding-and-selftest-design.ko.md)에 남아 있다.
