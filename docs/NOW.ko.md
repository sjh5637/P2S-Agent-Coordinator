# 지금 상태 (2026-11-23)

이 저장소에서 새로 일을 이어 갈 때 읽는 문서다. 사람이 읽어도 되고 에이전트가 읽어도 된다.

## 한 줄로

에이전트끼리 일을 넘기거나 동시에 시킬 때 서로의 일을 망가뜨리지 않게 하는 스킬 `p2s-coordinator` 를 만들고 있다. 글로만 된 가벼운 스킬이고, 결정은 전부 실제 에이전트 시험으로 내린다.

## 왜 시작했나 (사용자가 한 말)

- 에이전트 한도가 차서 다른 에이전트로 넘겼더니, 이어받은 쪽이 사용자가 고쳐 둔 것을 "아주 꼼꼼히" 전부 원래대로 되돌렸다. 버전도 어긋나고 토큰만 썼다.
- 가볍게 만든 p2s(`p2s-continue-work-in-other-agent` + HANDOFF.md)는 잘 써 왔다. 이제 동시에 쓰는 것까지 하고 싶다.
- 동시에 쓰는 방향은 둘이다. ① 한 팀: 같은 일을 둘이 나눠 하고 서로 검토해 최종본을 낸다. ② 따로 따로: 하나가 일하는 중에 다른 에이전트에게 다른 일을 시킨다(서로 피해 없이).
- 궁극 목표는 GitHub 에 올려 나누는 스킬이다. 아직은 비공개다.
- 설계 의도와 부딪치면 의도가 이긴다. 나머지는 다 갈아엎어도 된다. 토큰을 지나치게 쓰면 안 된다.

## 어디까지 했나

| 기능 | 상태 | 어디에 |
|---|---|---|
| relay(이어달리기) | 끝. main 에 있음 | `skill/p2s-coordinator/relay.md`, 결과 `experiments/handoff/relay/RESULTS.md` |
| "따로 따로" 방식 고르기 | 끝. main 에 있음 | `experiments/parallel/RESULTS.md` |
| apart(따로 따로) | 끝. main 에 있음(2026-11-23 병합) | `skill/p2s-coordinator/apart.md`, `docs/specs/2026-11-22-p2s-apart-design.ko.md` |
| 한 팀 | 시작 전 | |

### relay 에서 알아낸 것

- 받는 쪽이 되돌리는 것을 막는 것은 "건드리면 안 되는 파일"을 `protect:` 칸에 넣는 것과 받는 쪽 규칙 다섯 줄이다. "어긋난다, 확인하라"고 적으면 받는 쪽이 고쳐 버린다.
- 형식은 중요하지 않았다(글, JSON, 한 줄 꼬리표 모두 같은 효과). 그래서 가장 작은 한 줄 꼬리표를 쓴다.
- 받는 쪽이 돌리는 확인 스크립트는 효과가 없고 토큰만 더 썼다. 그래서 스크립트가 없다.
- 시험 약 300건에서 보호한 파일을 되돌린 경우 0건.

### apart 에서 알아낸 것

- 같은 폴더에 둘을 넣으면, 같은 파일을 고칠 때 18쌍 중 6쌍에서 한쪽 일이 사라졌다. 둘 다 "성공"이라고 보고했다. 규칙을 줘도 못 막았다(타이밍 문제).
- 에이전트마다 복사본 폴더(git worktree)를 주면 사라지지 않는다. 겹치면 합칠 때 충돌로 드러나고, 에이전트가 양쪽을 살려 풀었다(6/6).
- 스킬로 만든 뒤 "자리 만들기 → 그 자리에서 일하기 → 합치기"를 Claude 3번, DeepSeek 3번 돌려 18단계 모두 통과했다.
- 빠진 조건(커밋 안 된 변경, HANDOFF.md 의 protect, 복사본 둘, 커밋 허락 없음)과 새 검토자 지적(protect 파일을 고친 일, 복사본의 `.env`, 하위 폴더, 이미 있는 이름)을 시험해 글을 세 번 고쳤다. 마지막 글로 모든 조건 통과. 자세한 것은 `experiments/parallel/RESULTS.md` 의 2026-11-23 절.
- HANDOFF.md 는 "커밋 안 된 변경"으로 보면 안 된다(초판은 괜히 멈추거나 HANDOFF.md 를 커밋했다).
- 복사본의 protect 를 짐작으로 채우게 하면 새 세션은 거의 모든 파일을 넣는다(10개 중 9개). 원래 HANDOFF.md 의 줄과 대화에서 바로잡은 파일만 넣게 했다.
- 고친 글로 시험할 때는 저장소 밖에서 돌린다. 저장소 안에서는 opencode 가 `.claude/skills/` 에 깔린 사본을 읽는다. 스킬 글을 고치면 이 사본도 맞춘다(2026-11-23 에 맞춤).

## 다음에 할 일 (차례대로)

0. (작음) `backup/` 으로 옮긴 옛 시험이 옮기기 전과 같은지 확인. 옮기기 전: `py -3.14 -m pytest` 729개 중 11개 실패, 1개 건너뜀. 실패는 모두 `tests/test_install_scripts.py` 의 설치·제거 시험.
1. **한 팀** 방식 실험. 같은 일을 둘이 나누고 서로 검토하는 방식들을 견준다.
2. 실제 프로젝트에 써 보기. 지금까지는 전부 가짜 프로젝트다.
3. (작음) apart 의 "그만둘게", "보여 줘"와 RESULTS.md 의 "이 시험에서 보지 않은 것" 시험.

## 사용자가 정한 것과 아직 정하지 않은 것

- 옛 코드는 지우지 않고 `backup/` 에 보관한다(2026-11-23). `backup/` 은 고치지 않는다.
- 이미 p2s 를 쓰는 프로젝트 네 곳: 아직 기다린다(2026-11-23). 언제 적용할지는 사용자가 정한다.
- 언제, 어디에 공개할지: 아직.
- 저장소의 `.claude/skills/p2s-coordinator/`(git 에서 빠진 폴더)를 `skill/p2s-coordinator/` 와 같은 새 글로 바꿨다(2026-11-23). 다 합친 가지 `p2s/apart` 는 지우지 않고 남긴다.

## 지켜야 할 것

- 시험에 Hermes 를 쓰지 않는다. opencode 에서도 contributor·free 모델을 쓰지 않는다. `opencode-go/deepseek-v4.1-flash` 와 Claude 서브에이전트만 쓴다. 시험 자료는 가짜만.
- 결정은 실험으로 내린다. 결과 문서에는 "시험하지 않은 것"을 꼭 적는다.
- 문서 수정은 바로 커밋·푸시해도 된다. 코드 병합·삭제·공개는 묻는다.
- Windows 경로나 백슬래시가 든 파일을 `sed -i` 나 파이썬 인라인으로 고치지 않는다.

## 시험 돌리는 법

```powershell
cd experiments\handoff\relay; python -X utf8 -m unittest     # 스킬 글과 relay 채점기
cd experiments\parallel;      python -X utf8 -m unittest     # 동시 작업 채점기
python experiments\handoff\relay\tally.py                    # relay 결과 다시 세기
```

실제 에이전트 시험:

- DeepSeek: `experiments/handoff/run_agent.ps1`(한 번에 하나), `experiments/parallel/run_pair.ps1`(둘 동시), `experiments/parallel/run_apart.ps1`(apart 전체 흐름), `experiments/parallel/run_more.ps1`(apart 조건별 시험. 먼저 `$env:P2S_RUNS` 를 저장소 밖 폴더로).
- Claude: 서브에이전트(sonnet)에게 "작업 폴더 + 지시문 파일"을 주고 지시문 파일을 읽게 한다. 지시문은 각 `prompts/` 에 있다.
- 시험 폴더(`runs/`)와 로그는 git 에 올리지 않는다. 숫자는 `results*.jsonl` 에 남긴다.
