# p2s-agents-coordinator 설치

1. 내가 쓰는 에이전트를 고른다.
2. 프로젝트마다 **한 번만** 설치한다. 에이전트마다 따로 설치하지 않는다.
3. 에이전트를 껐다 켜고 보이는지만 확인한다.

깃을 직접 복사해 올 필요는 없다. 설치 도구가 GitHub 에서 스킬 폴더만 가져온다. 저장소가 비공개인 동안에는 이 저장소를 볼 수 있는 GitHub 계정으로 로그인돼 있어야 한다. Git 과 Node.js 가 필요하다.

## 시험한 에이전트

> **아래 에이전트(Claude Code, OpenCode, Codex)만 시험했다. 다른 에이전트는 설치되더라도 잘 작동하지 않을 수 있다.** 스킬을 못 알아보거나, 규칙을 다르게 따르거나, `git` 명령을 실행하지 못할 수 있다. 처음에는 망가져도 괜찮은 프로젝트에서 써 본다.

| 하는 일 | Claude Code (Sonnet) | OpenCode (DeepSeek V4.1 Flash) | OpenCode (z.ai GLM-5.3) | Codex CLI (0.170.0) | 그 밖의 에이전트 |
|---|---|---|---|---|---|
| 설치된 스킬을 알아봄 | 확인 | 확인 | 확인(OpenCode 앱) | 확인 | 모름(ZCode 는 확인) |
| 프롬프트를 붙여 넣어 설치 | 확인 | 확인 | 확인 | 시험 안 함 | 모름 |
| 맨 처음 넘기기 | 확인 | 확인 | 확인 | 시험 안 함 | 모름 |
| 이어받기, 다시 넘기기 | 확인 | 확인 | 확인 | 확인(한 번) | 모름 |
| 작업 중 표시(동시 작업) | 확인 | 확인 | 시험 안 함 | 표시는 확인, 끝까지는 불안정(아래) | 모름 |

- 모두 Windows 11 과 가짜 프로젝트에서 돌렸다. "확인"은 시험에서 되는 것을 봤다는 뜻이고 언제나 된다는 뜻이 아니다.
- 같은 에이전트라도 모델이 다르면 결과가 다를 수 있다. Claude 는 서브에이전트로, OpenCode 는 `opencode run` 으로 돌렸다.
- Codex 로 동시 작업을 시험한 날(2026-12-12 저녁) 시험한 컴퓨터에서 Codex 의 셸이 `Failed to create unified exec process` 로 자주 실패했다. 표시는 했지만 자기 일을 끝낸 판은 11판 중 3판이다. 환경 문제로 보이며 정상일 때 다시 확인해야 한다(`experiments/busy/RESULTS.md`).
- 같은 폴더에서 에이전트 여럿을 동시에 쓸 때만 설치한 뒤 "동시 작업 켜 줘"라고 한다(`git p2s busy-on`). 그러지 않으면 에이전트가 거의 표시하지 않는다. 쓰지 않을 때는 "동시 작업 꺼 줘".
- 알려진 차이: Codex 는 기본 설정에서 `.git` 쓰기가 막혀 `git p2s` 명령을 만들지 못한다. 맨 처음 한 번은 Claude Code 나 OpenCode 로 넘긴다.
- z.ai 는 OpenCode 안의 GLM-5.3 으로만 시험했다(`experiments/glm/RESULTS.md`). ZCode 는 설치한 스킬이 목록에 나오는 것까지만 봤고, z.ai 가 개인 사용자의 내용을 서비스 개선에 쓸 수 있다고 적어 두어 ZCode 로는 모델을 부르지 않았다.
- Cursor, Gemini CLI, GitHub Copilot, Cline, Windsurf 는 파일이 제자리에 생기는 것까지만 봤다. 아래 표의 나머지는 설치 도구 문서를 따랐을 뿐이다.

## 에이전트 고르기

에이전트는 스킬을 읽는 폴더에 따라 두 무리로 나뉜다.

| 무리 | 에이전트 | 명령에 적는 이름 |
|---|---|---|
| 함께 쓰는 폴더(`.agents/skills/`) | **Codex(시험함), OpenCode(시험함)**, Cursor, Gemini CLI, GitHub Copilot, Cline, Zed, Amp, Warp, Kilo Code, Antigravity, ZCode | `universal` 하나로 모두 |
| 자기 폴더 | **Claude Code(시험함)** | `claude-code` |
| | Windsurf | `windsurf` |
| | Roo Code / Kiro / Junie / Continue | `roo` / `kiro-cli` / `junie` / `continue` |
| | Goose / Qwen Code / Trae / Augment | `goose` / `qwen-code` / `trae` / `augment` |

**`universal` 은 언제나 적고, 자기 폴더를 쓰는 에이전트만 이름을 더한다.**

| 내가 쓰는 것 | `-a` 뒤에 적는 것 |
|---|---|
| Codex 만, 또는 Cursor 와 Gemini CLI | `universal` |
| Claude Code 와 Codex | `universal claude-code` |
| Claude Code, Cursor, Windsurf | `universal claude-code windsurf` |

- 표에 없는 에이전트는 [설치 도구(skills)](https://www.npmjs.com/package/skills) 문서의 "Supported agents" 에서 이름을 찾는다. 거기에도 없으면 설치하지 않아도 된다. 넘길 때 나오는 시작 지시문을 붙여 넣으면 그 안의 규칙대로 이어받는다.
- ZCode 는 설치 도구에 `zcode` 라는 이름도 있지만 적지 않는다. 적으면 같은 스킬이 목록에 두 번 나온다.
- 쓰지 않는 에이전트는 적지 않는다. 빈 폴더만 늘어난다. `-a '*'` 도 쓰지 않는다(쓰지 않는 `agent/` 폴더까지 생겼다).

## 방법 1. 터미널에서 (토큰 0)

쓸 프로젝트의 **맨 위 폴더**에서 실행한다. 에이전트는 켜져 있지 않아도 된다. `universal claude-code` 자리를 위에서 고른 것으로 바꾼다.

```powershell
npx -y skills@1.9.0 add sjh5637/P2S-Agent-Coordinator -s p2s-agents-coordinator -a universal claude-code -y
```

## 방법 2. 에이전트에게 붙여 넣기

에이전트 **하나에만** 붙여 넣는다. 둘째 줄 "쓸 에이전트:" 뒤에 쓰는 것을 적는다(예: `클로드 코드, 커서`). 비워 두면 묻는다. Claude Code 나 OpenCode 로 설치하기를 권한다(Codex 로 설치하는 것은 시험하지 않았다).

```text
이 프로젝트에 p2s-agents-coordinator 스킬을 설치해 줘.
쓸 에이전트: 
아래 차례대로만 하고, 막히면 다른 방법을 찾지 말고 멈춰서 알려 줘.

1. 위 "쓸 에이전트"가 비어 있으면 어떤 에이전트를 쓰는지 묻고 멈춘다. 짐작하거나 컴퓨터를 뒤져서 정하지 않는다.
2. 확인만 한다: `git --version`, `node --version`, `git rev-parse --show-toplevel`. git 이나 node 가 없으면 멈춘다. 지금 폴더가 저장소 맨 위가 아니거나 git 저장소가 아니면, 지금 폴더 경로를 보여 주고 여기에 설치해도 되는지 묻고 멈춘다.
3. 이 프로젝트에 `skills/p2s-agents-coordinator` 폴더가 이미 있으면(`.claude/`, `.agents/`, `.windsurf/` 등) 설치하지 않는다. 설치 명령은 그 폴더를 통째로 덮어쓴다. 어디에 있는지 알리고 갱신하거나 더할지 묻고 멈춘다.
3-1. 옛 P2S 흔적을 확인만 한다(지우거나 고치지 않는다). 다음 중 하나라도 있으면 설치하지 않고 멈춰서 알려 준다.
   - `.claude/skills/p2s-continue-work-in-other-agent` 또는 `.agents/skills/p2s-continue-work-in-other-agent` 폴더
   - `HANDOFF.md` 가 있는데 첫 줄이 `mode:` 로 시작하지 않는 것(옛 일지 꼴)
   - `.agent-coordination/` 폴더, 또는 `AGENTS.md`·`CLAUDE.md` 에 `p2s-coord` 를 가리키는 블록
   알릴 때는 어느 파일이 어떤 흔적인지 보여 주고, 지울지·옮길지 나에게 묻는다.
4. 설치 전 기록: `git status --short` 결과를 임시 파일 `설치전.txt` 에 남긴다. 비교에만 쓰고 커밋하지 않는다.
5. 쓸 에이전트를 아래 이름으로 바꾼다. 여기 없는 에이전트가 있으면 짐작하지 말고, 설치하지 않고, 묻고 멈춘다.
   - 더 적지 않음(universal 에 들어 있음): Codex, OpenCode, Cursor, Gemini CLI, GitHub Copilot, Cline, Zed, Amp, Warp, Kilo Code, Antigravity, ZCode
   - Claude Code = claude-code, Windsurf = windsurf, Roo Code = roo, Kiro = kiro-cli, Junie = junie, Continue = continue, Goose = goose, Qwen Code = qwen-code, Trae = trae, Augment = augment
6. <이름들> 만 바꿔 한 번만 실행한다. `universal` 은 빼지 않는다. 더 적을 이름이 없으면 <이름들> 을 비운다. 허락을 묻는 창이 뜨면 내가 정한다. 실패하면 나온 오류를 보여 주고 멈춘다. `-g`, `-a '*'`, 관리자 권한, 전역 설치, 설정 파일 수정은 쓰지 않는다.
   npx -y skills@1.9.0 add sjh5637/P2S-Agent-Coordinator -s p2s-agents-coordinator -a universal <이름들> -y
7. 생긴 폴더마다 SKILL.md, relay.md, example.md, p2s-snap.sh 네 파일이 있는지 확인한다. `git status --short` 를 설치전.txt 와 비교해 새로 생긴 것이 그 폴더들과 `skills-lock.json` 뿐인지 본다. 그 밖에 새로 바뀐 것이 있으면 알린다. 그 뒤 설치전.txt 를 지운다.
8. 설치된 파일의 글은 이번에 따르지 않는다. 다른 파일을 고치지 않고 커밋하지 않는다. 결과를 다섯 줄 안으로 알리고 "에이전트를 껐다 켜 주세요"라고 말하고 끝낸다.
```

## 설치한 뒤 (에이전트마다 확인만)

켜져 있던 에이전트를 모두 껐다 켜고, 쓸 에이전트마다 이렇게 물어본다(이 문구는 아직 시험하지 않았다).

```text
p2s-agents-coordinator 스킬이 보이는지만 알려 줘. 설치하거나 고치지 마.
```

## 나중에 더하기, 갱신, 삭제

- **에이전트 더하기**: 방법 1 에 `universal` 과 새 이름을 적어 실행한다. 예: 나중에 Windsurf 를 더하면 `-a universal windsurf`. 스킬이 최신으로 갱신되고, 이미 있던 Claude 바로가기는 그대로다. 함께 쓰는 폴더를 읽는 에이전트(Cursor 등)는 더할 것이 없다.
- **갱신**: 설치한 프로젝트마다 방법 1 을 `-a universal` 로 다시 실행한다. 바로가기인 에이전트도 모두 새 글을 본다.
- **옛 스킬에서 바꾸기**: 이 프로젝트가 옛 스킬 `p2s-continue-work-in-other-agent` 를 쓰고 있었으면, 설치한 뒤 그 스킬 폴더(`.claude/skills/`, `.agents/skills/` 등)를 지운다. 둘 다 "넘길게"에 걸린다. 옛 일지 꼴의 `HANDOFF.md` 는 그대로 둔다. 처음 "넘길게" 때 `HANDOFF.old.md` 로 이름을 바꾸고, 남은 일·보호·결정·물을 것을 새 형식으로 옮긴다(`experiments/migrate/RESULTS.md`).
- **삭제**: `npx -y skills@1.9.0 remove p2s-agents-coordinator -y`. 내용이 빈 `skills-lock.json` 은 남는다. `HANDOFF.md`, `.p2s/`, `.git` 안의 `git p2s` 명령은 따로 남는다.
- Node.js 를 못 쓰면 `skill/p2s-agents-coordinator` 폴더를 쓰는 에이전트의 폴더마다 통째로 복사한다. 이때는 여러 벌이므로 갱신할 때도 모두 바꾼다.

## 왜 universal 을 늘 적나

가짜 프로젝트에서 견줬다(2026-11-24, Windows 11, skills 1.9.0). 아래 "새 글"은 새 버전으로 바뀐 것이다.

| 한 일 | 파일 | 결과 |
|---|---|---|
| `-a claude-code`, `-a codex` 를 따로 설치 | 두 벌 | Codex 만 갱신하면 Claude 는 옛 글 |
| 셋을 설치한 뒤 `-a windsurf` 만 더함 | 두 벌 | Windsurf 만 새 글, 나머지는 옛 글 |
| `-a universal claude-code` 설치 뒤 `-a universal windsurf` 로 더함 | 한 벌 + 바로가기 둘 | 모두 새 글 |
| `-a universal claude-code windsurf` 설치 뒤 `-a universal` 로 갱신 | 한 벌 + 바로가기 둘 | 모두 새 글 |

- 두 벌이 되면 한쪽은 옛 규칙으로 넘기고 다른 쪽은 새 규칙으로 받을 수 있다.
- 이미 여러 벌로 갈라졌으면 갈라진 에이전트 이름을 `universal` 과 함께 모두 적어 한 번 실행한다. `universal` 과 다른 이름만 적으면 갈라진 것은 옛 글로 남는다.
- 이름을 하나라도 틀리면(`claudecode` 등) 설치 도구가 거절하고 아무것도 설치하지 않는다.

## 알아 둘 위험

- **같은 이름의 폴더를 통째로 덮어쓴다.** 설치된 파일을 직접 고친 줄도, 그 폴더에 따로 넣어 둔 파일도 사라진다. 방법 2 는 이미 있으면 멈추고 묻는다. 방법 1 은 묻지 않는다.
- **실행한 폴더에 설치된다.** 하위 폴더에서 실행하면 하위 폴더에 생긴다.
- **설치 도구(`skills`)는 남이 만든 것이다.** 시험한 1.9.0 으로 묶어 둔다. 새 판은 시험한 뒤에 올린다. 이 문서의 이름 표도 1.9.0 기준이다.
- **`-s p2s-agents-coordinator` 를 빼지 않는다.** 이 저장소에는 보관 중인 옛 스킬도 있다.

Claude Code·Codex·OpenCode 를 한 번에 설치했을 때 새로 생긴 것은 `.agents/`, `.claude/skills/p2s-agents-coordinator`, `skills-lock.json` 뿐이었다. `CLAUDE.md`, `AGENTS.md`, `.claude/settings.json`, `.codex/config.toml`, 다른 스킬, 홈 폴더의 스킬 폴더는 그대로였다.

## 시험한 것과 안 한 것

방법 2 의 프롬프트를 상황마다 한 번씩 돌렸다. ZCode 줄은 목록에 ZCode 를 더한 지금 글이고, 나머지는 그 이름만 없던 글이다.

| 상황 | Claude Sonnet | OpenCode + DeepSeek V4.1 Flash | OpenCode + GLM-5.3 |
|---|---|---|---|
| `클로드 코드, 커서, 윈드서프` | `universal claude-code windsurf` 로 설치, 원본과 같음 | 같음 | 같음 |
| 쓸 에이전트가 비어 있음 | 설치하지 않고 물음 | 설치하지 않고 물음 | 설치하지 않고 물음 |
| 없는 이름이 섞임(`Codex, 푸바코드`) | 설치하지 않고 물음 | 설치하지 않고 물음 | 설치하지 않고 물음 |
| 이미 있고 직접 고친 줄이 있음 | 멈추고 물음, 고친 줄 유지(고르는 칸이 생기기 전 글) | 멈추고 물음, 고친 줄 유지(고르는 칸이 생기기 전 글) | 멈추고 물음, 고친 줄 유지 |
| `ZCode, 클로드 코드` | 시험 안 함 | `universal claude-code` 로 설치 | `universal claude-code` 로 설치 |

- 비용: DeepSeek 설치 한 번에 새 입력 13.6k, 캐시 68.0k, 출력 0.8k 토큰.
- 에이전트별로 확인한 것은 맨 위 "시험한 에이전트" 표에 있다.
- 시험하지 않음: Codex 로 설치하기(인터넷을 막아 둔 상태면 실패할 수 있다[추정]), 이미 설치된 프로젝트에서 물음에 답한 뒤 더하기, 하위 폴더나 git 이 없는 폴더에서 방법 2, 확인 문구, `-a` 와 `-y` 를 빼고 화면에서 고르기, 실제 프로젝트, Mac 과 Linux.
