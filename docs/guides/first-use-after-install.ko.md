# P2S 설치 직후 첫 사용 가이드

## 먼저 알아둘 점

설치가 끝나면 Codex plugin·skills와 Claude Code skills는 **현재 Windows 사용자 계정**에서 사용할 수 있게 된다. 그러나 어느 프로젝트도 자동으로 P2S에 가입되거나 파일이 자동 수정되지는 않는다. 프로젝트마다 한 번 `setup`을 적용해야 한다.

IDE가 새 skill을 바로 보이지 않으면 Codex와 Claude Code를 재시작한다.

## 첫 프로젝트 연결 순서

### 1. 설치 상태 확인

현재 프로젝트를 열고 Codex 또는 Claude Code에 다음처럼 요청한다.

```text
P2S 설치와 현재 프로젝트 연결 상태를 읽기 전용으로 진단해줘.
doctor --setup, doctor를 실행하고 결과를 요약해줘. 파일은 수정하지 마.
```

Codex에서는 `p2s-coordination-doctor` skill이 이 요청에 맞는다. 명시적으로 호출 가능한 UI에서는 `$p2s-coordination-doctor`를 선택해도 된다.

### 2. 프로젝트 setup plan 생성

기존 프로젝트는 다음 요청을 사용한다.

```text
현재 프로젝트에 P2S 협업 구조를 준비해줘. p2s-coordination-setup을 사용해 setup --mode adopt plan만 만들고, 변경 파일·unresolved 항목·planId를 보여줘. 아직 적용하지 마.
```

새 Git 프로젝트라면 `adopt` 대신 `new`를 요청한다.

```text
현재 새 프로젝트에 P2S를 준비해줘. setup --mode new plan만 만들고 적용 전 변경사항과 planId를 보여줘.
```

이 단계에는 `p2s-coordination-setup` skill이 맞는다. plan은 읽기 전용이며, 프로젝트 파일을 변경하지 않는다.

### 3. plan 검토 후 적용

plan을 보고 괜찮을 때만 다음 요청을 보낸다.

```text
방금 생성한 P2S setup plan을 적용해줘. 현재 Git 상태와 planId가 유효한지 재확인하고, 유효할 때만 apply한 뒤 doctor --setup을 실행해줘.
```

이때 처음으로 프로젝트의 `.agent-coordination/` 및 managed `CLAUDE.md`/`AGENTS.md` block이 추가될 수 있다.

## 이후 일상 사용

프로젝트 연결 뒤에는 매 작업마다 모든 skill을 수동 실행할 필요가 없다. 작업 의도를 자연어로 말하면 skill의 description이 맞을 때 Codex/Claude Code가 선택한다. 확실히 적용하고 싶으면 skill 이름을 요청에 함께 적는다.

| 상황 | 권장 skill | 예시 요청 |
| --- | --- | --- |
| 작업 시작·현재 규칙 확인 | `p2s-coordination-start` | `p2s-coordination-start을 사용해 lib/a.dart 수정 작업을 시작해줘.` |
| 읽을 문서 최소화 | `p2s-coordination-docs-route` | `이 data-contract 변경에 필요한 문서만 docs-route로 골라줘.` |
| 큰 작업 예약 | start 흐름의 claim | `두 파일과 데이터 규칙을 수정하니 claim을 만들고 시작해줘.` |
| Codex 작업 인계 | `p2s-coordination-handoff` | `이 Work-Key 작업을 Claude 검증용으로 handoff해줘.` |
| 문제 진단 | `p2s-coordination-doctor` | `P2S 상태를 doctor로 읽기 전용 진단해줘.` |

Claude Code는 handoff를 받은 뒤 `consume`으로 현재 Git·코드·테스트를 독립 확인하고, evidence를 갖춘 `finalize`로 마무리한다. Codex가 handoff했다고 해서 자동 완료되는 것은 아니다.

## 자동인 것과 아닌 것

| 항목 | 자동 여부 |
| --- | --- |
| 설치 뒤 skill을 IDE가 발견 | 보통 자동, 보이지 않으면 IDE 재시작 |
| 현재 프로젝트에 P2S 적용 | 자동 아님: setup plan과 사용자 승인 필요 |
| 작업에 맞는 skill 선택 | description에 따라 에이전트가 선택할 수 있음; 확실히 하려면 이름을 명시 |
| claim 생성 | 큰 작업에서는 권장하지만 자동 lock 아님 |
| Codex handoff 후 Claude 검증/finalize | 자동 아님: Claude Code가 독립 검증 후 수행 |

## 가장 간단한 첫날 흐름

```text
설치 확인
→ adopt/new plan 생성
→ 사용자 검토·apply
→ doctor --setup
→ 실제 작업에서 start/context
→ 큰 작업이면 claim
→ Codex handoff
→ Claude consume·검증·finalize
```

owner token은 Git, report, evidence, 채팅 전문에 기록하지 않는다. Git과 현재 작업 트리가 언제나 최종 사실이다.
