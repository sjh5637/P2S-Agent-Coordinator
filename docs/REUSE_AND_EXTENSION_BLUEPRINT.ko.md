# P2S 기반 재사용·확장 설계서

작성 기준일: 2026-10-12 (Asia/Seoul)  
목적: P2S의 구조를 이해한 뒤 새로운 로컬 도구, 에이전트 협업 제품, 검증 시스템을 설계하기 위한 출발점

> 이 문서의 신규 제품, API, 저장소 구조, 단계별 구현안은 **설계 제안**이다. 현재 P2S가 제공하는 기능은 [상세 프로젝트 문서](PROJECT_REFERENCE.ko.md)에 설명했다. 제안된 server, dashboard, execution runner, adapter, event store는 현재 저장소의 구현 목록이 아니다.

## 1. 재사용할 핵심 아이디어

P2S에서 다른 제품으로 가져갈 만한 가장 중요한 자산은 특정 CLI 이름보다 작업의 책임과 근거를 연결하는 방식이다.

```text
무엇을 하려는가
  → 어떤 범위를 맡았는가
  → 실제로 무엇이 바뀌었는가
  → 무엇을 확인했는가
  → 누가 독립적으로 확인했는가
  → 어떤 상태로 끝났는가
  → 다음 작업에 무엇을 남길 것인가
```

작업 채팅만 보관하는 시스템과 달리 각 질문의 답을 구조화된 데이터와 현재 repository 상태에 연결한다. 이를 통해 구현자와 검증자가 다른 도구를 사용하거나 세션이 바뀌어도 작업을 이어갈 수 있다.

### 1.1 그대로 유지할 설계 원칙

| 원칙 | 적용 이유 | 새 제품의 구체적 규칙 |
| --- | --- | --- |
| 현재 파일과 Git이 사실의 정본 | 보고 내용과 실제 상태가 달라질 수 있음 | 완료 전 repository 상태 재확인 |
| 작업 식별자와 계보 보존 | 재시도·재개·대체 작업 구분 | task ID와 generation을 별도 저장 |
| lifecycle과 verification 분리 | 중단과 검증 실패는 서로 다른 사실 | active/blocked와 partial/complete를 별도 필드로 유지 |
| 구현과 검증 책임 분리 | 자기 보고만으로 완료하는 문제 완화 | verifier evidence를 별도 artifact로 생성 |
| 변경 전에 계획 표시 | 외부 파일을 잘못 덮어쓰는 위험 완화 | preview → 승인된 계획 ID → 적용 |
| 공개 요약과 비공개 권한 분리 | context에 token이 노출되는 문제 완화 | token·credential을 public metadata에서 제외 |
| context에 명시적 예산 | 기록이 많아질수록 읽기 비용 증가 | 현재 작업 중심 조회와 선택적 drill-down |
| 실패는 복구 근거와 함께 보존 | 무리한 자동 복구가 데이터 손실 유발 | 원래 오류와 rollback 오류·backup 위치 기록 |
| 장기 기억은 지속되는 결정 중심 | 임시 사실의 누적과 오래된 정보 문제 | decision·contract·rule·persistent risk만 후보화 |

### 1.2 새 요구가 생기기 전까지 보류할 것

P2S의 장점을 유지하려면 초기 버전부터 중앙 서버, 분산 lock, 실시간 채팅, 벡터 검색, 여러 모델 공급자 API를 모두 넣을 필요는 없다. 먼저 로컬 한 작업의 시작·인계·검증·재개가 신뢰할 수 있게 연결되는지 확인한다.

다만 여러 기기나 여러 사용자에게 동시에 권한을 부여하려면 보안·동기화 요구가 달라진다. 그때는 로컬 파일 token을 서비스 인증으로 그대로 옮기지 않고 별도의 신원·접근 제어 설계를 한다.

## 2. 만들 수 있는 제품 방향

다음 방향은 기능 제안이며 현재 프로젝트에 구현된 상태가 아니다.

| 방향 | 사용자 문제 | 최소 기능 | P2S에서 참고할 부분 | 새로 필요한 핵심 |
| --- | --- | --- | --- | --- |
| 로컬 협업 대시보드 | 현재 작업·owner·검증 상태를 한눈에 보기 어려움 | active 목록, 선택 task, doctor issue, 인계 diff | context·active index·consume·doctor | 읽기 전용 API, UI, token redaction |
| 에이전트 공통 협업 SDK | 특정 도구용 스킬을 반복 작성 | 도구별 adapter와 공통 task 계약 | thin skills와 service 분리 | adapter interface, capability negotiation |
| 검증 실행 서비스 | 제출 JSON만으로 실제 실행 여부를 신뢰하기 어려움 | 명령 실행, 시간·exit code·로그·snapshot 연결 | verification profile과 evidence 검사 | sandbox runner, timeout, executable allowlist |
| 프로젝트 온보딩 도구 | 문서·검증 정책을 무엇으로 정할지 어려움 | 문서·script 후보 수집, selection preview, readiness | configure와 setup plan | 선택 UI, host 확인, route coverage 검사 |
| 안전한 로컬 변경 엔진 | 여러 파일을 검토 가능한 계획으로 변경 | before/after diff, content guard, apply, rollback | planning.py·atomic.py | 범용 API, journal, 도메인별 validators |
| 의사결정·기억 관리 도구 | 장기 결정을 찾고 갱신하기 어려움 | decision 후보, 검증자 승인, 링크된 변경 이력 | memoryReasons·archive·ledger | 실제 memory provider, provenance 검색 |

가장 작은 확장으로는 읽기 전용 대시보드가 적합하다. 기존 업무 서비스를 바꾸지 않고 관찰성을 높일 수 있기 때문이다. 실제 실행 증명을 제품의 핵심 가치로 삼으려면 검증 실행 서비스를 먼저 분리한다. 어느 방향을 선택할지는 사용자와 운영 환경의 문제를 기준으로 결정한다.

## 3. 코드를 복사할 때와 설계를 재구현할 때

### 3.1 모듈별 재사용 난이도

| 현재 모듈 | 가져갈 아이디어 | 코드 재사용 시 결합 지점 |
| --- | --- | --- |
| models.py | 상태 enum과 immutable item | 새 제품의 상태 의미와 일치 여부 |
| routing.py | segment glob, deterministic priority, evidence matching | config 필드명과 profile 정책 |
| paths.py | repository 경계와 scope overlap | OS·symlink 정책 |
| planning.py | before/after hash, observation, plan ID, guarded apply | 저장소 경로와 rollback 정책 |
| atomic.py | identity-bound 파일 게시와 OS lock | Windows API·POSIX 분기, filesystem 특성 |
| claims.py | private token과 public index 분리 | active schema·경로·로컬 저장소 |
| snapshots.py | HEAD와 변경 파일 hash의 결합 | 제외 목록·Git 상태·index 정책 |
| handoff/finalize | report/evidence 분리, terminal gate, idempotent retry | 고정 schema·archive·ledger·memory reason |
| doctor.py | bounded read-only consistency audit | 여러 모듈의 내부 helper에 대한 결합 |
| PowerShell scripts | manifest ownership, stage, swap, rollback | Windows 설치 위치·component 수·launcher 계약 |
| SKILL.md | 도구별 얇은 운영 어댑터 | 명령·역할·호스트의 실제 기능 |

`finalize_service.py`, `legacy.py`, `doctor.py`는 서로의 내부 helper를 사용한다. 파일 하나만 분리해 범용 패키지처럼 가져가면 입력 계약과 복구 경로를 놓칠 수 있다. 초기에는 public service facade를 만들고 내부 helper를 감추는 리팩터링이 유용하다.

### 3.2 라이선스 확인

이번 검토에서 저장소 최상위에 LICENSE 파일은 확인되지 않았다. 이는 재사용 권한이 없다는 법적 결론은 아니지만 공개 배포·상용 재사용 권한을 확인했다는 뜻도 아니다. 실제 코드를 복사해 배포하기 전에는 저장소의 소유권과 적용 라이선스를 확인한다. 이 문서의 구조적 아이디어 검토와 코드 재배포는 별도 판단이다.

## 4. 새로운 시스템의 권장 책임 분리

```mermaid
flowchart TD
    UI[CLI / Dashboard / Agent Adapter] --> APP[Application Services]
    APP --> DOM[Task / Claim / Handoff / Verification Domain]
    APP --> PLAN[Mutation Planner]
    APP --> POL[Policy Evaluator]
    APP --> REPO[Repository Provider]
    APP --> STORE[Coordination Store]
    APP --> RUN[Verification Runner]
    APP --> MEM[Memory Provider]
    REPO --> GIT[Git / Worktree]
    STORE --> DB[Local files or SQLite]
    RUN --> EX[Bounded process execution]
    MEM --> MD[Project decision documents]
```

이 그림은 확장 시스템 제안이다. 현재 P2S의 CLI와 서비스를 바로 server로 공개하라는 의미가 아니다.

### 4.1 Domain 계층

Task, WorkItem, Claim, Handoff, VerificationRun, Decision을 업무 개념으로 둔다. 이 계층은 PowerShell, HTTP, Codex, Claude 이름을 몰라도 상태 전이를 판단할 수 있어야 한다.

예를 들어 task 종료 조건은 “필수 item이 모두 terminal이고 검증 정책을 충족하며 필요한 기억 처리가 완료됨”이다. 이를 특정 CLI handler 안에 흩어두지 않고 명시적 정책 함수로 만든다.

### 4.2 Application service

`start_task`, `claim_scope`, `publish_handoff`, `inspect_handoff`, `record_verification`, `finalize_task`, `reopen_task` 같은 명시적 use case를 제공한다. CLI와 dashboard가 같은 service를 호출하면 화면에서 검증 조건을 우회하는 문제를 줄일 수 있다.

각 use case는 입력을 검증하고 정책을 평가하고 필요한 외부 데이터를 수집한 뒤 저장한다. 읽기 전용 조회와 상태 변경 명령을 분리하면 review와 자동화가 쉬워진다.

### 4.3 Infrastructure adapter

| Interface 제안 | 책임 |
| --- | --- |
| RepositoryProvider | HEAD, worktree identity, public diff, snapshot 제공 |
| CoordinationStore | task·claim·artifact·generation 저장과 transaction |
| VerificationRunner | 실제 명령 실행과 bounded 로그·timeout·종료 코드 |
| MemoryProvider | durable decision 읽기·쓰기·검증 결과 |
| Clock | timezone-aware 시각 제공, 테스트에서 고정 |
| TokenProvider | 안전한 토큰 발급·회전·비교 |
| AgentAdapter | 모델·호스트별 실행 또는 절차 연결 |

interface 추가 자체보다 어떤 경계를 교체해야 하는지가 중요하다. 한 구현만 쓸 작은 도구라면 불필요한 추상화는 줄이고, 저장소·runner·memory처럼 테스트 또는 플랫폼에서 달라질 경계부터 분리한다.

## 5. 제안 데이터 모델

다음 schema는 신규 시스템의 개념 모델이며 현재 P2S JSON의 필드명이 아니다.

| Entity | 핵심 필드 | 불변 조건 |
| --- | --- | --- |
| Project | projectId, canonicalRoot, policyVersion | projectId와 경로의 관계를 명시 |
| Checkout | checkoutId, projectId, worktreeRoot | task의 적용 범위가 특정 checkout과 연결 |
| Task | taskId, generation, lifecycle, verification, summary | generation은 재개 시 증가 |
| WorkItem | itemId, taskId, required, result | task 내 itemId 고유 |
| Claim | claimId, taskId, principalId, scope, expiresAt, tokenDigest | 공개 응답에는 tokenDigest도 불필요하게 노출하지 않음 |
| Handoff | handoffId, taskId, generation, snapshotId, artifactDigest | 게시된 인계의 정체성을 고정 |
| Snapshot | snapshotId, head, changedFiles, policyVersion | 동일 정책·상태의 canonical hash |
| VerificationRun | runId, handoffId, commandId, exitCode, startedAt, endedAt, logDigest | 실제 실행과 인계 snapshot 연결 |
| Finalization | taskId, generation, result, evidenceDigest, finalizedAt | 같은 generation의 상충 완료 거부 |
| Decision | decisionId, taskId, reason, contentDigest, disposition | 기억 갱신 내용의 근거 보존 |

### 5.1 Task ID와 generation

P2S의 Work-Key와 reopen generation을 분리된 필드로 일반화한다. taskId는 업무의 정체성, generation은 그 업무를 다시 열어 검증한 회차다. 이전 archive를 수정하여 현재 완료 결과처럼 보이게 만들지 않는다.

### 5.2 VerificationRun을 추가하는 이유

현재 P2S evidence의 command·exitCode·executedAt은 제출자가 작성한다. 신규 runner는 실제 실행한 명령, 작업 디렉터리, 환경 정책, 시작·종료 시각, output digest와 snapshot ID를 직접 기록할 수 있다.

이렇게 해도 악의적인 host가 결과를 조작할 수 있는 문제까지 해결되지는 않는다. 요구하는 신뢰 수준이 로컬 편의인지, 팀 내 감사인지, 원격 검증인지 먼저 정한다. 암호학적 서명은 서명 주체와 키 관리가 있어야 의미가 있다.

### 5.3 Command 문자열 대신 command ID

프로젝트가 검토한 command registry에 `unit-tests`, `lint`, `contract-tests` 같은 ID를 두고 실제 argv를 연결하는 방식을 고려한다. profile은 command ID를 참조하고 runner는 argv 배열로 실행한다.

현재 P2S의 정확한 문자열 비교는 단순하고 결정적이지만 interpreter 표기나 공백 변화에도 다른 명령으로 보일 수 있다. 신규 구조에서는 ID, 실행 argv, 환경, command definition version을 분리하면 증거 연결이 더 명확하다.

## 6. 상태 전이와 정책 제안

### 6.1 명시적 상태 전이표

| 현재 상태 | 요청 | 조건 | 다음 상태 |
| --- | --- | --- | --- |
| 신규 task | claim | scope 충돌 없음, owner 유효 | active/unverified |
| active | publish handoff | report 유효, snapshot 생성 | handoff-pending/unverified |
| active | pause | 이유 기록, claim 유지 정책 충족 | paused/unverified 또는 partial |
| handoff-pending | verify | 실행 결과를 현재 인계에 연결 | verification 결과 대기 |
| handoff-pending | finalize terminal | 필수 item·runner·snapshot·memory 충족 | archived/terminal |
| handoff-pending | finalize partial | 미완료 항목·다음 행동 기록 | active 또는 blocked/partial |
| archived | reopen | 이유·이전 archive 연결 | generation+1, active/unverified |

이 표는 제안이다. 실제 구현 전에 paused/blocked 상태의 검증 결과와 claim 만료 후 동작을 모두 정의해야 한다.

### 6.2 Policy evaluator의 결과

boolean 하나 대신 `allowed`, `reasons`, `requiredActions`, `policyVersion`을 반환하면 CLI와 UI가 같은 이유를 설명할 수 있다. 예를 들어 terminal finalize 실패는 “불가” 대신 누락 item, 실패 command, snapshot 변경 경로를 구분하여 제시한다.

### 6.3 완료 gate를 제품 흐름에 넣기

사용자가 완료 버튼을 눌렀을 때 UI에서만 조건을 확인하면 다른 API가 우회할 수 있다. 완료 gate는 application/domain service에서 검사하고 UI는 그 결과를 설명한다. 프로젝트 정책을 바꾼 뒤 과거 evidence를 그대로 재사용할지 여부도 policyVersion으로 결정한다.

## 7. 저장 방식 선택

### 7.1 JSON·Markdown 유지

소규모 로컬 도구이고 사람이 직접 기록을 검토하거나 Git으로 보관하는 것이 중요하면 P2S처럼 파일 기반 저장이 적합하다. 장점은 낮은 설치 비용, 쉬운 inspection, 저장소와 함께 이동할 수 있다는 점이다.

대신 여러 파일의 중간 상태, external edit, index 불일치, archive 검색 비용을 다뤄야 한다. canonical schema, file identity 확인, journal, idempotent retry가 중요해진다.

### 7.2 SQLite 도입

하나의 컴퓨터에서 작업·검증 실행·event 조회가 많아지면 SQLite transaction과 index가 유용할 수 있다. task와 verification 기록을 transaction으로 연결하고 Markdown은 export artifact로 만들 수 있다.

DB를 Git 저장소에 그대로 commit하여 여러 사용자가 병합하는 방식은 별도 문제가 생긴다. 로컬 DB와 공유 가능한 artifact를 구분한다. DB backup·schema migration·동시 접속 정책도 필요하다.

### 7.3 중앙 서버 도입

여러 사용자·기기·worktree 사이에서 동일 scope를 조정해야 할 때 고려한다. project identity, principal authentication, role authorization, network failure, lease renewal, audit retention이 새 요구가 된다.

현재 claim을 HTTP로 감싸는 것만으로 분산 coordination이 완성되지 않는다. 만료된 owner가 뒤늦게 쓰는 문제에는 fencing token 또는 동등한 version guard가 필요하다. 실제 코드 쓰기 권한과 registry 상태를 연결하지 않으면 여전히 advisory다.

## 8. Snapshot 확장 설계

현재 P2S의 HEAD+변경 파일 hash는 가볍고 실제 변경을 잘 드러낸다. 신규 제품에서는 다음 질문을 먼저 결정한다.

1. 검증 단위가 checkout 전체인가, task scope인가, commit인가?
2. staged와 unstaged를 별도로 식별해야 하는가?
3. untracked 파일과 ignored 생성물을 어떻게 취급하는가?
4. submodule·Git LFS·symlink·큰 binary를 지원하는가?
5. 검증 중 파일이 바뀌면 실행을 중단할 것인가, 결과를 무효화할 것인가?
6. runner가 새 worktree에 snapshot을 재구성할 수 있어야 하는가?

재현 가능한 실행이 목적이라면 commit 또는 별도 고정 worktree와 연결하는 것이 좋다. 미커밋 변경을 포함하려면 patch나 blob content를 안전하게 보관하는 추가 설계가 필요하다. hash만으로 원본 파일을 복원할 수는 없다.

검증 이후 HEAD가 이동하면 code가 같아도 현재 P2S는 drift로 볼 수 있다. 신규 시스템에서 동일 내용 재사용을 허용하려면 “commit identity 동일”과 “검증 대상 내용 동일”의 의미를 분리하여 명시한다.

## 9. Verification runner 설계

### 9.1 실행 계약

runner 입력은 command ID, repository snapshot, cwd, timeout, output limit, 환경변수 허용 정책으로 구성한다. 출력은 run ID, 실제 argv, 시작·종료 시각, exit code, stdout/stderr 요약과 digest, timeout 여부, 실행 전후 snapshot 상태로 구성한다.

임의 문자열을 shell에 넘기는 방식 대신 검토된 argv를 사용하는 것이 기본 방향이다. shell 문법이 필요한 명령은 별도 정책으로 구분한다. token·credential은 환경과 로그에서 마스킹하고 public context로 보내지 않는다.

### 9.2 완료 증거와 실패 증거

exit code 0만 저장하지 말고 timeout, signal, output truncation, 실행 전후 drift도 별도 상태로 둔다. 테스트가 끝났지만 실행 도중 코드가 바뀌었으면 현재 인계를 검증한 증거로 사용할 수 없도록 한다.

반복 실행은 모두 run으로 보관하되 어떤 run을 최종 증거로 선택했는지 명시한다. 현재 P2S의 중복 command record 거부처럼 모호성을 막는 취지는 유지하되 재실행 이력 자체를 잃지 않도록 개선할 수 있다.

### 9.3 독립 검증의 수준

다른 모델이 보고서만 읽는 것은 별도 검증자지만 실행 환경 독립성까지 갖는 것은 아니다. 더 높은 신뢰가 필요하면 고정 worktree, 깨끗한 dependency 환경, 검증 전용 권한, runner가 생성한 evidence를 조합한다.

## 10. UI와 API를 만들 때

### 10.1 읽기 전용 dashboard MVP

첫 화면은 프로젝트별 active task, owner, scope, lifecycle, verification, 마지막 변경 시각, doctor issue를 보여준다. 작업을 선택하면 handoff summary, required item, snapshot drift, 다음 필요한 행동을 보여준다.

전체 archive를 자동 로드하지 않고 task별 상세 보기로 내려간다. 내부 owner token, 설치 marker, 개인 경로가 public 화면이나 export에 섞이지 않도록 출력 schema를 따로 둔다.

### 10.2 API 제안

아래는 API 설계 예시이며 현재 P2S에 HTTP server는 없다.

| Method·Path | 용도 |
| --- | --- |
| `GET /projects/{id}/tasks` | 제한·paging이 있는 작업 목록 |
| `GET /tasks/{id}` | 현재 generation과 상태 |
| `GET /tasks/{id}/handoff` | 선택 인계와 drift |
| `GET /projects/{id}/diagnostics` | 읽기 전용 진단 |
| `POST /projects/{id}/plans` | setup/configure 변경 계획 생성 |
| `POST /plans/{id}/apply` | 현재 상태와 승인된 계획을 재확인한 적용 |
| `POST /tasks/{id}/verification-runs` | 검토된 command 실행 |
| `POST /tasks/{id}/finalizations` | domain gate를 통과한 완료 |
| `POST /tasks/{id}/reopens` | 이유를 남기고 generation 증가 |

브라우저에서 로컬 API를 호출할 때는 loopback 바인딩만으로 충분하다고 가정하지 않는다. origin, CSRF, 접근 token, 임의 repository 경로 접근을 포함한 로컬 권한 경계를 정의한다.

## 11. 단계별 구현 로드맵 제안

기간은 정하지 않았다. 팀 규모와 선택한 제품 방향에 따라 달라지므로 각 단계는 검증 가능한 산출물과 종료 조건으로 나눈다.

| 단계 | 산출물 | 종료 조건 |
| --- | --- | --- |
| 0. 요구 확정 | 사용자·환경·핵심 시나리오·비목표 | 한 작업의 시작→완료 예시가 모호하지 않음 |
| 1. 계약 고정 | task/item/evidence/schema·상태 전이표 | producer·consumer round-trip과 invalid input 검사 |
| 2. 로컬 저장 | store·locking·plan/apply | 충돌·중단·재시도에서 외부 변경 보존 |
| 3. Git 근거 | repository provider·snapshot | HEAD·rename·untracked·drift 의미가 테스트로 고정 |
| 4. 업무 서비스 | claim·handoff·partial·finalize·reopen | 한 generation과 재개 generation 모두 일관 |
| 5. 증거 실행 | runner·command registry·bounded logs | timeout·drift·실패가 완료 gate를 통과하지 못함 |
| 6. 도구 연결 | CLI·agent adapter | 같은 service 계약을 다른 host에서 사용 |
| 7. 관찰 UI | read-only dashboard·diagnostics | token 미노출, paging, actionable error |
| 8. 배포 | manifest·installer·update·uninstall | 사용자 파일 보존·rollback·버전 호환 확인 |

현재 P2S에서 출발하는 fork라면 처음부터 전부 새로 만들기보다 계약 추출, 기존 회귀 테스트 유지, 현재 작업 파일과 배포 버전 차이 정리부터 진행하는 것이 자연스럽다.

## 12. 검증 전략

### 12.1 정상 시나리오

- 새 프로젝트 baseline 설정 → 정책 검토 → ready.
- claim → 구현 → handoff → 독립 검증 → terminal archive.
- 부분 실패 → partial active → 새 handoff → complete.
- 외부 조건 대기 → blocked → 조건 해소 → 작업 재개.
- 완료 작업 reopen → generation 증가 → 새 검증과 archive.
- 설치 → 더 높은 버전 update → uninstall 후 unrelated 파일 보존.

### 12.2 실패·충돌 시나리오

- 다른 owner의 scope overlap, 만료된 claim, 잘못된 token.
- plan 이후 파일 수정·삭제·새 파일 생성·경로 교체.
- 일부 파일만 쓰인 상태에서 실패와 rollback 실패.
- handoff 이후 HEAD 이동과 파일 내용 변경.
- 누락 required item, 알 수 없는 item, 실패·중복 command evidence.
- durable decision이 있는데 memory update가 빠짐.
- archive만 생성되거나 ledger까지만 반영된 중간 상태.
- modified 설치 component, foreign 경로, 누락 manifest.
- 과도하게 큰 JSON, 깊은 nesting, link/reparse 경로, 과도한 로그 출력.
- 여러 worktree와 여러 프로세스가 동시에 같은 작업을 변경.

### 12.3 테스트 원칙

화면에서 성공 메시지가 나오는지보다 저장된 상태와 현재 코드 근거가 일치하는지 확인한다. idempotency 테스트는 같은 요청의 재시도뿐 아니라 같은 ID에 다른 내용이 들어오는 충돌도 검사한다. read-only 진단은 검사 전후 파일 byte와 Git 상태가 동일한지 확인한다.

기능 테스트와 별도로 운영 복구 연습을 한다. 예를 들어 terminal finalize의 각 저장 단계 직후 프로세스를 중단한 후 동일 요청이 안전하게 수렴하는지 관찰한다. 구현하지 않은 보장까지 테스트 이름으로 암시하지 않는다.

## 13. 제품 설계 전에 답할 질문

1. 사용자 한 명의 로컬 도구인가, 팀 공용 서비스인가?
2. 같은 checkout만 조정할 것인가, worktree·기기 사이도 조정할 것인가?
3. 도구는 협업 절차를 안내할 것인가, 실제 실행과 파일 접근을 통제할 것인가?
4. 완료 증거는 사람·모델의 보고로 충분한가, 신뢰된 runner가 필요한가?
5. 코드 변경의 정본은 미커밋 checkout인가, commit인가?
6. root instruction과 문서 라우팅을 누가 검토하고 갱신하는가?
7. 어떤 결정만 장기 기억에 남길 것인가?
8. 오류에서 자동 재시도할 수 있는 범위와 사람이 판단할 범위는 무엇인가?
9. archive·로그·token·개인 경로의 보관 기간과 공개 범위는 무엇인가?
10. Windows 전용으로 시작할 것인가, 여러 OS를 처음부터 검증할 것인가?

이 질문의 답이 없으면 UI나 모델 공급자 선택보다 데이터와 책임 경계부터 결정한다.

## 14. 새 개발 작업에 전달할 초기 명세 템플릿

아래 템플릿은 새 프로젝트의 요구를 정리하기 위한 문서다. 이 요청을 전달했다고 실제 구현이나 배포를 수행한 것은 아니다.

```text
프로젝트명:

해결하려는 사용자 문제:
주 사용자는 누구인가:
사용 환경과 지원 OS:
로컬 전용 / 팀 서비스 여부:

P2S에서 유지할 원칙:
- Work-Key 또는 task ID와 generation
- lifecycle과 verification 분리
- 구현 보고와 독립 검증 증거 분리
- plan/apply와 현재 상태 재검증
- 공개 요약과 비공개 권한 정보 분리
- 실패·재시도·재개 계보 보존

첫 버전의 핵심 시나리오:
1.
2.
3.

첫 버전에서 제외할 기능:

저장 방식:
Git snapshot의 적용 범위:
claim의 적용 범위:
테스트를 실제 실행할 주체:
완료 판정 조건:
memory 관리 방식:

필수 artifact:
- 상태 전이표
- 데이터 schema
- CLI/API 계약
- 정상·실패 시나리오
- 설치·업데이트·제거 절차
- 복구 방법과 보장하지 않는 사항

완료 기준:
- 정상 작업과 partial/reopen 흐름이 검증됨
- drift·충돌·누락 증거가 완료 gate를 통과하지 못함
- 민감 정보가 public context에 노출되지 않음
- 중단 후 재시도에서 기존 기록과 사용자 파일이 보존됨
- 문서의 주장과 실제 테스트 결과가 일치함
```

관련 구현을 확인할 때는 [상세 문서의 소스 탐색 안내](PROJECT_REFERENCE.ko.md#17-소스-탐색-안내)부터 읽는다. 이 설계서를 다른 에이전트에게 전달할 때는 현재 구현 설명과 신규 제안을 함께 전달하여 존재하지 않는 기능을 이미 있는 API로 오인하지 않도록 한다.
