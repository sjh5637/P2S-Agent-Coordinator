# JetBrains IDE용 P2S 설치 프롬프트

JetBrains IDE 안의 Claude Code와 Codex에 아래 프롬프트를 그대로 붙여넣어 사용할 수 있다. 두 에이전트가 같은 사용자 전체 설치 경로를 동시에 수정하면 안 되므로 **Claude Code 설치 → project setup 적용 → Codex 확인** 순서로 실행한다.

## 1. Claude Code: 사용자 전체 설치와 adopt plan 생성

```text
현재 JetBrains 프로젝트를 P2S Agent Coordinator 협업 체계에 연결해줘.

현재 IDE workspace/Git root를 대상 프로젝트로 확인해. Windows 사용자 전체에 P2S가 없으면 https://github.com/sjh5637/P2S-Agent-Coordinator.git 를 C:\work\P2S-Agent-Coordinator 로 clone하고, 있으면 origin/main을 안전하게 최신화해. PowerShell 7, Git, Python 3.11 이상과 현재 Git 상태를 먼저 읽기 전용으로 확인해.

다음 root로 scripts/install.ps1을 사용해 CurrentUser 설치를 수행해:
- InstallRoot: $env:USERPROFILE\.p2s-agent-coordinator
- ClaudeSkillsRoot: $env:USERPROFILE\.claude\skills
- CodexPluginRoot: $env:USERPROFILE\.codex\plugins\p2s-agent-coordination

이미 설치본이 있으면 ownership manifest와 version을 확인하고 필요한 경우에만 올바른 -Update 흐름을 사용해. foreign file, modified owned component, invalid marker, ownership mismatch가 있으면 삭제·덮어쓰기·force/bypass를 하지 말고 중단해.

설치 뒤 p2s-coord.cmd version과 --help를 실행해 확인해. 그 다음 현재 프로젝트에 setup --mode adopt를 실행하되 --apply는 사용하지 마. plan의 변경 파일, 기존 CLAUDE.md/AGENTS.md/legacy 영향, unresolved 항목, planId를 한국어로 요약하고 내 승인을 기다려.

owner token, credential, 전체 대화 로그를 Git-tracked 파일이나 report에 기록하지 마. git reset --hard, git clean, recursive delete, manifest/owner marker 수동 편집을 하지 마.
```

Claude Code가 plan을 보여준 뒤, 검토가 끝났을 때만 다음을 보낸다.

```text
방금 보여준 P2S setup adopt plan을 적용해줘. 현재 Git 상태와 planId가 아직 유효한지 다시 확인한 뒤에만 setup --mode adopt --apply를 실행해. 적용 뒤 doctor --setup과 doctor를 실행하고 변경 파일·검증 결과·남은 주의사항을 한국어로 요약해줘.
```

## 2. Codex: 설치·연결 상태의 읽기 전용 확인

```text
현재 JetBrains IDE workspace/Git root의 P2S Agent Coordinator 설치·연결 상태를 읽기 전용으로 확인해줘.

현재 Windows 사용자 홈에서 .p2s-agent-coordinator\bin\p2s-coord.cmd 위치를 계산해. launcher가 없으면 설치하지 말고 Claude Code 설치 프롬프트를 먼저 실행해야 한다고 알려줘.

launcher가 있으면 다음을 실행해:
- p2s-coord.cmd version
- p2s-coord.cmd --help
- p2s-coord.cmd --repo <현재 프로젝트 루트> doctor --setup
- p2s-coord.cmd --repo <현재 프로젝트 루트> doctor

프로젝트에 .agent-coordination/config.json이 없으면 setup --mode adopt로 plan만 만들고 --apply는 사용하지 마. 이미 적용돼 있으면 context를 실행해 현재 읽어야 할 지침과 active work를 확인해.

설치 version·launcher 위치·runtime/plugin/Claude skills 진단·프로젝트 setup 상태·planId·현재 읽어야 할 지침을 한국어로 요약해. 파일 수정, setup apply, claim 생성은 하지 마. owner token, credential, runtime state는 Git-tracked 파일이나 chat report에 기록하지 마.
```

로컬 skill/plugin 변경이 IDE에 바로 보이지 않으면 Claude Code 또는 Codex를 재시작한 뒤 Codex 확인 프롬프트를 실행한다.

설치 이후 project setup과 일상 skill 사용 순서는 [P2S 설치 직후 첫 사용 가이드](first-use-after-install.ko.md)를 참고한다.
