# P2S Agent Coordinator

[English](README.md)

## Windows MCP

[개발 중인 MCP 소스와 검증 방법](windows/README.md) · 아래 설치 링크는 정식 배포판용입니다.

Windows 프로젝트에서 Codex, Claude Code, OpenCode로 협업하려면 [최신 Windows MCP 릴리스](https://github.com/sjh5637/P2S-Agent-Coordinator/releases/latest)의 설치 안내를 따른다. 설치 프로그램은 프로젝트 설정에 `p2s-agent-coordinator` 서버를 등록한다.

## Git 스킬

`p2s-agents-coordinator` 는 글로만 된 가벼운 에이전트 스킬이다. Claude Code, Codex, OpenCode 가 한 프로젝트에서 서로의 일을 되돌리지 않고 일하게 돕는다.

- **이어달리기.** 한도가 차서 다른 에이전트가 이어받을 때, 사용자나 앞사람이 일부러 고친 것을 그대로 둔다. 넘기는 글(`HANDOFF.md`)은 한 장이고 매번 덮어써서 커지지 않는다.
- **작업 중 표시.** 같은 폴더에서 에이전트 여럿이 동시에 일할 때, 고치는 파일에 표시를 하고 다른 쪽은 건너뛰거나 기다린다. 끝나면 표시를 지운다. 기록이 아니라 지금 상태만 담는 표다.

Git 스킬에는 서버와 데이터베이스가 필요 없다. `git` 이 필요하고, 설치 한 줄에만 Node.js 가 쓰인다.

## Git 스킬 설치

프로젝트 맨 위 폴더에서 실행한다.

```text
npx -y skills@1.9.0 add sjh5637/P2S-Agent-Coordinator -s p2s-agents-coordinator -a universal claude-code -y
```

쓰는 에이전트를 고르는 법은 [skill/INSTALL.ko.md](skill/INSTALL.ko.md), 쓰는 말과 동작은 [skill/README.md](skill/README.md) 에 있다. 설치한 뒤 에이전트를 껐다 켠다.

## 시험한 것

Windows 11 의 가짜 프로젝트에서 Claude Code, OpenCode(DeepSeek V4.1 Flash, GLM-5.3), Codex CLI 로 시험했다. 다른 에이전트는 설치돼도 잘 작동하지 않을 수 있다. 횟수와 결과는 `experiments/` 에 있다.

## 라이선스

[MIT](LICENSE)

## 폴더

| 경로 | 내용 |
|---|---|
| `skill/` | 스킬과 설치 안내 |
| `experiments/` | 시험 스크립트와 결과 |
| `docs/` | 설계 메모 |
| `research/` | 이전 연구 기록 |
