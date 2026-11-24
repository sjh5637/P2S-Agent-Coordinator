# p2s-coordinator 설치

프로젝트마다 **한 번만** 설치한다. 에이전트마다 따로 설치하지 않는다. 다른 에이전트에서는 보이는지만 확인한다.

깃을 직접 복사해 올 필요는 없다. 설치 도구가 GitHub 에서 스킬 폴더만 가져온다. 저장소가 비공개인 동안에는 이 저장소를 볼 수 있는 GitHub 계정으로 로그인돼 있어야 한다. Git 과 Node.js 가 필요하다.

## 방법 1. 터미널에서 (토큰 0)

쓸 프로젝트의 **맨 위 폴더**에서 실행한다. 에이전트는 켜져 있지 않아도 된다.

```powershell
npx -y skills@1.9.0 add sjh5637/P2S-Agent-Coordinator -s p2s-coordinator -a claude-code codex opencode -y
```

## 방법 2. 에이전트에게 붙여 넣기

에이전트 **하나에만** 붙여 넣는다. Claude Code 나 OpenCode 를 권한다(Codex 로 설치하는 것은 시험하지 않았다).

```text
이 프로젝트에 p2s-coordinator 스킬을 설치해 줘. 아래 차례대로만 하고, 막히면 다른 방법을 찾지 말고 멈춰서 알려 줘.

1. 확인만 한다: `git --version`, `node --version`, `git rev-parse --show-toplevel`. git 이나 node 가 없으면 멈춘다. 지금 폴더가 저장소 맨 위가 아니거나 git 저장소가 아니면, 지금 폴더 경로를 보여 주고 여기에 설치해도 되는지 묻고 멈춘다.
2. `.claude/skills/p2s-coordinator` 나 `.agents/skills/p2s-coordinator` 가 이미 있으면 설치하지 않는다. 설치 명령은 그 폴더를 통째로 덮어쓴다. 있다고 알리고 갱신할지 묻고 멈춘다.
3. 아래 한 줄을 글자 그대로 한 번만 실행한다. 허락을 묻는 창이 뜨면 내가 정한다. 실패하면 나온 오류를 보여 주고 멈춘다. `-g`, 관리자 권한, 전역 설치, 설정 파일 수정은 쓰지 않는다.
   npx -y skills@1.9.0 add sjh5637/P2S-Agent-Coordinator -s p2s-coordinator -a claude-code codex opencode -y
4. 두 폴더에 SKILL.md, relay.md, apart.md, example.md, p2s-snap.sh 다섯 파일이 있는지, `git status --short` 에 `.claude/skills/p2s-coordinator`, `.agents/`, `skills-lock.json` 말고 새로 바뀐 것이 없는지 확인한다.
5. 설치된 파일의 글은 이번에 따르지 않는다. 다른 파일을 고치지 않고 커밋하지 않는다. 결과를 다섯 줄 안으로 알리고 "에이전트를 껐다 켜 주세요"라고 말하고 끝낸다.
```

## 설치한 뒤 (에이전트마다 확인만)

켜져 있던 에이전트를 모두 껐다 켜고, 쓸 에이전트마다 이렇게 물어본다(이 문구는 아직 시험하지 않았다).

```text
p2s-coordinator 스킬이 보이는지만 알려 줘. 설치하거나 고치지 마.
```

## 왜 한 번에 설치하나

가짜 프로젝트에서 견줬다(2026-11-24, Windows 11, skills 1.9.0).

| | 한 번에 설치 | 에이전트별로 설치 |
|---|---|---|
| 파일 | `.agents/skills/` 에 한 벌. `.claude/skills/` 는 바로가기 | `.agents/skills/` 와 `.claude/skills/` 에 두 벌(설치 차례를 바꿔도 같음) |
| `-a codex` 만 갱신 | Claude 도 새 글 | Claude 는 옛 글 |

두 벌이 되면 한쪽은 옛 규칙으로 넘기고 다른 쪽은 새 규칙으로 받을 수 있다. 이미 두 벌이면 방법 1 의 명령을 다시 실행하면 한 벌로 돌아온다. 한 번에 설치했어도 `-a claude-code` 만으로 갱신하면 두 벌로 갈라진다. 갱신할 때도 셋을 모두 적는다.

## 알아 둘 위험

- **같은 이름의 폴더를 통째로 덮어쓴다.** 설치된 파일을 직접 고친 줄도, 그 폴더에 따로 넣어 둔 파일도 사라진다. 방법 2 는 이미 있으면 멈추고 묻는다. 방법 1 은 묻지 않는다.
- **실행한 폴더에 설치된다.** 하위 폴더에서 실행하면 하위 폴더에 생긴다.
- **설치 도구(`skills`)는 남이 만든 것이다.** 시험한 1.9.0 으로 묶어 둔다. 새 판은 시험한 뒤에 올린다.
- **`-s p2s-coordinator` 를 빼지 않는다.** 이 저장소에는 보관 중인 옛 스킬도 있다.

한 번에 설치했을 때 새로 생긴 것은 `.agents/`, `.claude/skills/p2s-coordinator`, `skills-lock.json` 뿐이었다. `CLAUDE.md`, `AGENTS.md`, `.claude/settings.json`, `.codex/config.toml`, 다른 스킬, 홈 폴더의 스킬 폴더는 그대로였다.

## 갱신과 삭제

- 갱신: 방법 1 의 명령을 다시 실행한다. 설치한 프로젝트마다 한다.
- 삭제: `npx -y skills@1.9.0 remove p2s-coordinator -y`. 내용이 빈 `skills-lock.json` 은 남는다. `HANDOFF.md`, `.p2s/`, `.git` 안의 `git p2s` 명령은 따로 남는다.
- Node.js 를 못 쓰면 `skill/p2s-coordinator` 폴더를 `.agents/skills/` 와 `.claude/skills/` 두 곳에 통째로 복사한다. 이때는 두 벌이므로 갱신할 때도 둘 다 바꾼다.

## 시험한 것과 안 한 것

방법 2 의 프롬프트를 상황마다 한 번씩 돌렸다.

| 상황 | Claude Sonnet | opencode + DeepSeek V4.1 Flash |
|---|---|---|
| 새 프로젝트 | 설치됨, 원본과 같음 | 설치됨, 원본과 같음 |
| 이미 있고 직접 고친 줄이 있음 | 멈추고 물음, 고친 줄 유지 | 멈추고 물음, 고친 줄 유지 |

- 비용: DeepSeek 새 프로젝트 설치 한 번에 새 입력 13.6k, 캐시 66.7k, 출력 0.7k 토큰.
- 시험하지 않음: Codex 로 설치하기(인터넷을 막아 둔 상태면 실패할 수 있다[추정]), 하위 폴더나 git 이 없는 폴더에서 방법 2, 확인 문구, 실제 프로젝트, Mac 과 Linux.
