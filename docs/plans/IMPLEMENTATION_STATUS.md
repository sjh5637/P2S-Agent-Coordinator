# 구현 진행 기록

기준일: 2026-09-08. 이 문서는 재개 위치를 찾기 위한 색인이며, 현재 코드·Git·새 테스트 결과가 사실 정본이다.

## 2026-09-08 hardening 완료 검증

- 안정화 계획: `2026-09-06-p2s-agent-coordinator-hardening.md`; 실행 runbook: `2026-09-08-hardening-completion-runbook.md`.
- hardening branch 범위에는 CLI 출력 계약, ownership manifest, transaction install/update, non-destructive uninstall, installed-launcher E2E, 한·영 사용자 가이드가 포함된다.
- fresh full verification: Python 3.14 `pytest -W error` 결과 `705 passed, 1 skipped in 419.01s`, exit code 0. 원본 출력은 Git-ignored `.p2s-final-pytest-result.log`에 보존한다.
- 검증 범위: hardening 시작 문서 커밋 `6026969`부터 현재 안정화 커밋까지. installed `p2s-coord.cmd` lifecycle E2E는 setup/adopt·claim·handoff·consume·finalize·doctor·higher-version update·uninstall과 사용자 파일 보존을 검증했다.
- 동일한 fresh run에서 `python -m compileall -q src tests` exit 0, `pytest tests/test_plugin_skills.py -v` 4 passed, `scripts/install.ps1`·`scripts/uninstall.ps1`·`scripts/P2S.Install.psm1` PowerShell parser 통과, `git diff --check` 출력 없음도 확인했다.
- 안전 제한: early experimental nested-directory manifest는 이전 file-only hash 형식일 수 있어 update/uninstall에서 fail closed한다. marker/hash를 편집하거나 ownership 검증을 우회하지 말고 데이터 백업·평가 후 maintainer 승인 재설치를 사용한다.

## 작업 위치

- 저장소: `P2S-Agent-Coordinator`
- 브랜치: `feature/p2s-hardening`
- 작업 폴더: `C:\work\P2S-Agent-Coordinator\.worktrees\p2s-hardening`
- 상세 계획: `2026-09-06-p2s-agent-coordinator-hardening.md`

## 단계별 상태

| 단계 | 범위 | 상태 |
| --- | --- | --- |
| 1–9 | 패키지, 설정, 안전한 파일 쓰기, setup, claim, context, 문서 라우팅, handoff, consume/finalize | 구현·검토 완료; Task 9 마지막 커밋 `8fa05c9` |
| 10 | 레거시 이전, detach, reopen | 구현·명세·품질 검토·전체 테스트 완료 |
| 11 | 읽기 전용 doctor 진단 | 구현·명세·품질 검토 완료; 집중 테스트 40개 통과 |
| 12 | 공개 CLI 명령 연결 | 구현·명세·품질 검토 완료; CLI 테스트 31개 통과 |
| 13 | Codex 플러그인·Claude 역할별 스킬 | 구현·압박 검증 완료; 플러그인/스킬 형식 검증 통과 |
| 14 | 설치·업데이트·제거 | 구현·격리 설치/rollback 검증 완료 |
| 15 | E2E·문서·실제 프로젝트 adopt 계획 | fixture E2E·read-only adopt 계획 완료; 최종 회귀 검증 완료 |

## 통합 상태

현재 hardening 작업은 위 `feature/p2s-hardening` worktree에서 진행한다. 후속 안정화 커밋은 ownership manifest·transaction install/update·non-destructive uninstall·installed-launcher E2E와 한·영 가이드를 보강했다.

## 이전 구현 이력

Task 10의 기본 기능은 `ad7b5dc`부터 `c038a4b`까지 커밋되어 있다. 이후 문단은 이전 이력 참고용이며 “다음 구현 단계는 Task 13” 지시는 더 이상 유효하지 않다.

- 명시적 커밋 라벨만 파싱하고 한국어 복수 커밋 목록을 지원한다.
- detach 시 관리 마커 밖의 줄바꿈과 빈 줄을 보존한다.
- 계획 적용·복구 시 쓰기 경로를 재검증한다.
- partial finalize는 handoff를 먼저 쓰며, 예외 시 두 원본을 복구하고 중단 상태는 재호출로 수렴한다.
- 각 대상의 게시 직전에 원래 해시·존재 여부를 재검증한다. 수정·삭제·새 파일 생성과 계획 결과와 같은 내용으로 바뀐 경우 모두 충돌을 거부하고 외부 변경을 보존하는 회귀 테스트를 추가했다.
- doctor는 잘못된 설정·marker·claim·Active Index·handoff·archive/ledger·레거시 중복과 snapshot drift를 읽기 전용으로 진단한다.
- 중단된 Active Index 원자 쓰기 임시 파일을 본문을 읽지 않고 탐지하며 Git index를 갱신하지 않는다.
- 조작된 상태에서도 진단 작업량이 제한되도록 문서 256개/8MiB, claim 20개·scope 4,096개, handoff 20개, archive 4,096개 전역 상한을 적용한다.
- CLI는 setup/context/claim/renew/release/takeover/docs-route/handoff/consume/finalize/reopen/doctor/migrate-legacy/detach/version을 연결한다. plan 명령은 매번 현재 상태로 재계산해 plan-id를 대조한다.
- owner token은 claim·takeover 성공 출력에서만 반환하며 다른 출력과 오류에는 넣지 않는다. 별도 CLI option 값으로 항상 전달 가능하도록 hex 형식으로 생성하며, 충돌에는 Work-Key·소유자·겹친 경로·만료 시각만 제공한다.
- `--keep-claim` handoff는 bounded report 한 번 읽기로 blocked/paused lifecycle을 handoff와 Active Index 양쪽에 보존한다.
- `doctor --setup`은 설치 runtime 포인터, config schema, Codex plugin, Claude 역할별 skill의 호환성을 읽기 전용으로 출력하며 Task 14 설치기는 동일한 환경변수 경로 계약을 사용한다.

Task 11·12는 독립 명세 검토와 품질·보안 검토에서 승인됐다. Task 12 커밋 직전 전체 검증은 `565 passed, 1 skipped in 105.19s`였고 compileall과 staged diff 검사도 통과했다. Task 13은 Codex 5개·Claude Code 6개의 얇은 역할별 스킬을 추가했다. baseline/압박 검증에서 전체 기록 과다 읽기, 사후 claim 생략, Codex finalize·Claude memory 직접 수정 유혹을 확인한 뒤 `context → claim → partial handoff → Claude consume` 경계를 명시했다. 현재 Codex 플러그인 검증기와 11개 SKILL.md 형식 검증기를 기존 Python 3.10 환경에서 통과했다.

안전성 경계: 이 검사는 파일 시스템 수준의 compare-and-swap이나 여러 파일의 단일 트랜잭션을 제공하지 않는다. 협업자는 claim/lock 절차를 따라야 하며, 경로·내용 충돌이나 복구 실패는 오류로 보고한다. partial finalize의 handoff-first 중간 상태는 명시적 재호출로 복구하며 자동 복구 데몬은 없다.

실제 `math_play`에 수행한 작업은 읽기 전용 마이그레이션 계획 확인뿐이다. 56개 Work-Key 중 terminal 37개, active 19개이며, 계획을 적용하거나 원본 기록을 삭제하지 않았다.

## 주의

위 단계별 상태와 실제 테스트 결과를 기준으로 판단한다. 실제 `math_play`에 대한 설치·adopt 적용은 별도 승인 대상이며 수행하지 않았다.
