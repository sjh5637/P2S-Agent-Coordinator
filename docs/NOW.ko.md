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
| apart(따로 따로) | 스킬 글·설계·첫 시험까지. **가지 `p2s/apart`, main 에 합치기 전** | `skill/p2s-coordinator/apart.md`, `docs/specs/2026-11-22-p2s-apart-design.ko.md` |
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

## 다음에 할 일 (차례대로)

1. **apart 의 빠진 조건 시험.** `experiments/parallel/RESULTS.md` 의 "이 시험에서 보지 않은 것"에 목록이 있다. 특히 원래 폴더에 커밋 안 된 변경이 있을 때, `protect:` 줄이 복사본으로 따라가는지, 겹치지 않는 일, 복사본 둘.
2. **apart 를 새 검토자에게 검토받기.** relay 때는 검토에서 큰 구멍 하나(스킬 없는 받는 쪽이 검토 인계를 구현해 버림)와 중요한 것 여덟이 나왔다. apart 는 아직 검토를 받지 않았다.
3. 고친 뒤 `p2s/apart` 를 main 에 합친다(사용자 확인 필요).
4. **한 팀** 방식 실험. 같은 일을 둘이 나누고 서로 검토하는 방식들을 견준다.
5. 실제 프로젝트에 써 보기. 지금까지는 전부 가짜 프로젝트다.

## 사용자가 아직 정하지 않은 것

- 이미 p2s 를 쓰는 프로젝트 네 곳에 언제 적용할지.
- 언제, 어디에 공개할지.
- 옛 코드(`src/`, `skills/`, `templates/`, `tests/`, `scripts/`)를 지울지.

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

- DeepSeek: `experiments/handoff/run_agent.ps1`(한 번에 하나), `experiments/parallel/run_pair.ps1`(둘 동시), `experiments/parallel/run_apart.ps1`(apart 전체 흐름).
- Claude: 서브에이전트(sonnet)에게 "작업 폴더 + 지시문 파일"을 주고 지시문 파일을 읽게 한다. 지시문은 각 `prompts/` 에 있다.
- 시험 폴더(`runs/`)와 로그는 git 에 올리지 않는다. 숫자는 `results*.jsonl` 에 남긴다.
