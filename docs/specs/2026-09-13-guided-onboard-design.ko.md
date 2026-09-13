# Guided Onboard 설계

## 배경

현재 프로젝트를 `ready` 상태로 만들려면 설치 진단, `setup` plan/apply,
문서·script 조사, selection JSON 작성, `configure` plan/apply를 따로 수행해야 한다.
각 단계는 안전하지만 최초 연결의 대화·토큰·사용자 판단 비용이 지나치게 높다.

## 목표

`p2s-coord onboard --mode new|adopt`는 파일을 수정하지 않고 다음을 한 번에 수행한다.

1. 현재 Git/프로젝트 지침/문서/package scripts/CI 후보를 읽는다.
2. setup이 만들 config와 같은 안전한 instruction marker·ledger·gitignore mutation을 구성한다.
3. 확인 가능한 후보만 사용해 기본 문서 route·verification profile을 구성한다.
4. setup과 config의 모든 mutation을 하나의 hash-protected `MutationPlan`으로 출력한다.

사용자는 하나의 planId와 모든 변경 파일을 검토한 뒤에만
`p2s-coord onboard --mode adopt --apply <planId>`를 실행한다. apply는 기존
`apply_plan`을 사용하므로 target의 before hash, 존재 여부, 경로 안전성이 모두
그대로 유지된다.

## 비목표

- 테스트·build·deploy·Firebase emulator 명령을 자동 실행하지 않는다.
- package script 이름만으로 배포 명령을 추측하거나 선택하지 않는다.
- dirty working tree, dirty `CLAUDE.md`, foreign marker, invalid ledger를 자동 정리하지 않는다.
- global P2S installation 또는 skill 배포를 수행하지 않는다.
- 임의 문서 전체를 config route에 넣지 않는다.

## CLI 계약

```text
p2s-coord --repo <root> onboard --mode new|adopt
p2s-coord --repo <root> onboard --mode new|adopt --apply <planId>
```

`repair`는 기존 config의 손상 원인을 사람이 검토해야 하므로 onboard mode에서 지원하지
않는다. mode는 새 저장소에는 `new`, 기존 저장소에는 `adopt`다.

plan metadata에는 기존 setup metadata와 더불어 다음을 포함한다.

- `mode: "onboard"`, `setupMode`
- 발견한 root instruction, 문서, package scripts, CI workflows
- 선택한 route/profile의 근거와 제외한 위험 command
- `readinessBefore`, `readinessAfter`
- unresolved 항목

## 안전한 기본 선택 규칙

- root instruction: 존재하는 `AGENTS.md`, `CLAUDE.md`만; 둘 다 없으면 plan은 만들되
  unresolved에 기록하고 apply 후 readiness는 baseline이다.
- documents: `docs/`, `development_guidelines/` 안의 Markdown 및 root instruction에서
  직접 언급된 상대 문서 후보만 사용한다.
- routes: 문서가 하나 이상일 때만 기본 change-type route를 만든다. 각 route는 `**`,
  선택 문서 1개, declared update reason, targeted-change profile을 사용한다.
- verification: `package.json`의 정확한 `test` script만 `npm test`로 선택한다.
  build, functions, emulator, deploy는 후보 metadata로만 보고하고 자동 선택하지 않는다.
- 기본 선택으로 `ready`가 되려면 root instruction, route, 최소 하나의 명시적
  verification profile이 있어야 한다. 그렇지 않으면 안전하게 baseline을 유지한다.

## 구현 구조

새 `onboard_service.py`가 setup mutation 생성과 config 후보 조립을 하나의 함수로
소유한다. `setup_service`의 marker/ledger/config helper는 중복하지 않고 재사용 또는
명시적으로 추출한다. selection JSON 파일은 생성하지 않는다.

CLI는 `onboard` parser와 handler만 추가하고, 기존 `_apply_or_print`를 그대로 사용한다.
따라서 apply 이전에는 어떤 프로젝트 파일도 쓰지 않으며, planId 불일치나 타깃 drift는
기존과 동일하게 거부된다.

## 검증 및 수용 기준

1. dirty `CLAUDE.md`가 있는 adopt repo에서 plan은 읽기 전용이고 apply는 marker를
   보존 삽입한다.
2. 새 onboard plan 하나가 config, ledger, gitignore, instruction marker를 포함하며
   apply 뒤 ready가 된다(충분한 root/doc/test script가 있는 fixture).
3. apply 전 root instruction/config/Git observation drift는 전체 apply를 거부한다.
4. test/build/deploy/emulator 명령은 onboard 중 실행되지 않는다.
5. package `test` script가 없거나 root instruction/doc 후보가 없으면 plan은 안전한
   baseline 또는 unresolved를 보고한다.
6. `setup`과 `configure` 명령의 현재 동작은 회귀하지 않는다.
