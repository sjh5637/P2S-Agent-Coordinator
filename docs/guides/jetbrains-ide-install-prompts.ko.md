# JetBrains IDE용 P2S 설치·시작 프롬프트

Claude Code와 Codex는 같은 사용자 전체 P2S 설치 경로를 공유한다. 따라서 **Claude Code로 설치만 수행 → IDE 재시작 → Codex로 읽기 전용 확인 → 프로젝트 plan → 사용자 승인 apply** 순서를 지킨다. installer는 PATH를 수정하지 않는다. 모든 CLI 호출은 `$P2S` 절대 launcher를 사용한다.

## 1. Claude Code: 설치만 수행

아래를 Claude Code에 붙여 넣는다. 이 프롬프트는 현재 프로젝트를 수정하지 않는다.

```text
P2S Agent Coordinator의 사용자 전체 설치만 안전하게 수행해줘. 현재 JetBrains 프로젝트 파일, .agent-coordination, CLAUDE.md, AGENTS.md는 수정하지 말고 setup/claim/handoff도 실행하지 마.

C:\work\P2S-Agent-Coordinator 배포 저장소가 없으면 https://github.com/sjh5637/P2S-Agent-Coordinator.git 를 clone해. 있으면 git status를 먼저 확인하고 working tree가 깨끗할 때만 origin/main을 fast-forward 방식으로 최신화해. git reset --hard, git clean, force checkout은 사용하지 마.

PowerShell 7, Git, `py -3`이 Python 3.11 이상을 선택하는지 읽기 전용으로 확인해. npm 전역 설치와 PATH 수정은 하지 마.

InstallRoot=$env:USERPROFILE\.p2s-agent-coordinator, ClaudeSkillsRoot=$env:USERPROFILE\.claude\skills, CodexPluginRoot=$env:USERPROFILE\.codex\plugins\p2s-agent-coordination, CodexSkillsRoot=$env:USERPROFILE\.agents\skills 를 사용해 scripts/install.ps1 -Scope CurrentUser를 실행해. CodexSkillsRoot 전체가 아니라 P2S 이름의 다섯 하위 skill만 P2S가 관리한다.

설치 상태를 분류해:
- fresh면 일반 설치한다.
- complete면 아무 변경 없이 version을 보고하고, 새 버전이 필요할 때만 -Update가 필요하다고 설명한다.
- P2S owner marker가 남은 recoverable-partial이면 절대 자동 복구하지 말고, -Recover가 필요한 경로와 이유를 보고하고 내 별도 승인을 기다린다.
- foreign file, marker 불일치, ownership mismatch, unsafe 상태면 삭제·덮어쓰기·force/bypass 없이 중단한다.

설치가 끝난 경우에만 다음을 실행해: `$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'`; `& $P2S version`; `& $P2S --help`.

launcher 절대 경로, version/help exit code, Codex plugin, Codex 독립 skills 다섯 개, Claude skills 여섯 개 존재 여부만 한국어로 보고하고 멈춰. owner token, credential, 전체 대화는 Git이나 report에 쓰지 마.
```

부분 삭제 복구가 필요하다고 보고됐고 사용자가 검토·승인한 경우에만 다음을 보낸다.

```text
방금 보고한 P2S recoverable-partial 사용자 전체 설치를 복구해줘. 확인한 P2S owner marker 대상만 `scripts/install.ps1 -Scope CurrentUser -Recover`로 복구해. foreign 파일·marker 불일치·unsafe 상태면 변경하지 말고 중단해. 설치 뒤 `$P2S` 절대 launcher로 version과 --help를 확인하고 결과만 보고해. 프로젝트 파일은 수정하지 마.
```

## 2. Codex: 설치 상태 읽기 전용 확인

IDE를 재시작한 뒤 Codex에 붙여 넣는다.

```text
현재 Windows 사용자 계정의 P2S 설치를 읽기 전용으로 확인해줘. 먼저 `$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'`를 계산해. launcher가 없으면 설치하거나 PATH를 수정하지 말고 Claude Code 설치 프롬프트가 필요하다고 알려줘.

launcher가 있으면 `& $P2S version`, `& $P2S --help`, `& $P2S --repo <현재 Git root> doctor --setup`을 실행해. launcher 경로, 각 exit code, runtime/plugin/Codex 독립 skills/Claude skills 상태, 현재 프로젝트 config 유무만 한국어로 요약해. setup/apply/claim/handoff/configure는 실행하지 마. JetBrains Codex IDE는 plugin 내부 skill을 표시하지 않으므로, 1.0.2 이상 설치 뒤 IDE를 완전히 재시작하고 `$p2s-coordination-start` 또는 `/skills`로 `%USERPROFILE%\.agents\skills`의 P2S skill을 확인하라고 안내해.
```

## 3. 프로젝트 plan만 생성

기존 프로젝트에서는 아래를 Claude Code 또는 Codex에 붙여 넣는다.

```text
현재 Git root에 P2S 연결 plan만 만들어줘. `$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'`가 없으면 중단해. `& $P2S --repo <현재 Git root> setup --mode adopt`만 실행하고 --apply는 사용하지 마. Git status, planId, 변경 예정 파일, 기존 CLAUDE.md/AGENTS.md 영향, unresolved, baseline 상태가 될 수 있는 이유를 한국어로 보고하고 멈춰.
```

새 프로젝트는 `adopt` 대신 `new`를 쓴다.

## 4. plan 검토 뒤 apply

사용자가 정확한 planId와 현재 Git 변경을 검토한 뒤에만 사용한다.

```text
내가 승인한 P2S setup plan을 적용해줘. `$P2S` 절대 launcher와 현재 Git 상태를 다시 확인하고, planId가 아직 일치할 때만 `& $P2S --repo <현재 Git root> setup --mode adopt --apply <planId>`를 실행해. 적용 뒤 `& $P2S --repo <현재 Git root> doctor --setup --json`을 실행해. baseline/ready, warnings, 변경 파일을 보고하고 멈춰.
```

## 5. baseline을 ready로 설정하는 plan

`doctor --setup`이 `CONFIG_BASELINE` warning을 보이면 아직 문서 라우팅·검증 명령을 사용자 검토로 확정하지 않은 상태다. 에이전트는 후보를 보여 주고 caller-owned selection JSON을 만든 뒤 아래처럼 `configure` plan만 생성해야 한다.

```text
현재 P2S baseline 프로젝트의 문서 라우팅과 verification profile 후보를 읽기 전용으로 조사해줘. 임의의 테스트·배포 명령은 실행하지 마. 내가 선택할 root instruction, document route, verification command를 JSON selection 파일로 보여 주고, 승인 전에는 `& $P2S --repo <현재 Git root> configure --selection <selection.json>` plan만 실행해 planId와 readiness 변화를 보고해. --apply는 사용하지 마.
```

일상 skill 사용은 [P2S 설치 직후 첫 사용 가이드](first-use-after-install.ko.md)를 참고한다.
