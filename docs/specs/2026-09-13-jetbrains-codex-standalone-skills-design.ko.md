# JetBrains Codex 독립 스킬 설치 설계

## 배경

P2S 1.0.1의 사용자 전체 설치는 Codex plugin과 Claude Code skill 여섯 개를
정상 설치한다. 하지만 JetBrains의 Codex IDE 확장은 plugin을 로드하지 않고
`%USERPROFILE%\\.agents\\skills`의 독립 skill만 읽는다. 따라서 plugin 내부의
P2S Codex skills는 설치되어 있어도 IDE 채팅의 `$` skill 목록에 나타나지 않는다.

이는 설치 성공 여부의 문제가 아니라 **배포 대상의 차이**다. 기존 설치기는
Codex desktop/CLI plugin과 Claude Code만 대상으로 삼았고, JetBrains IDE의
standalone skill root를 누락했다.

## 목표

- 일반 설치·업데이트·명시적 복구가 P2S Codex skills 다섯 개를
  `%USERPROFILE%\\.agents\\skills`에도 설치한다.
- JetBrains IDE에서 재시작 후 `$p2s` 또는 `/skills`로 해당 skills를 발견할 수 있다.
- Claude Code의 여섯 skills, Codex plugin, 새 standalone skills 모두 manifest에
  개별 소유권과 payload hash를 기록한다.
- uninstall은 manifest 전체를 먼저 검증한 뒤 P2S 소유 standalone skill만 제거한다.
  같은 `.agents\\skills` root의 다른 사용자 skill은 절대 읽기·변경·삭제하지 않는다.
- partial/foreign/marker mismatch 상태는 기존 계약대로 자동 복구·덮어쓰기·삭제하지
  않고 명시적 `-Recover` 또는 중단으로 처리한다.

## 비목표

- IDE extension에 plugin 지원을 강제하거나 JetBrains 설정을 변경하지 않는다.
- PATH, npm 전역 설치, 프로젝트 파일, `CLAUDE.md`, `.agent-coordination`을 변경하지 않는다.
- P2S Codex skill의 동작 의미를 바꾸지 않는다. 이번 변경은 같은 source skill의
  안전한 별도 배포다.

## 설치 inventory 계약

`scripts/install.ps1`과 `scripts/uninstall.ps1`에 다음 root parameter를 추가한다.

```powershell
[string]$CodexSkillsRoot = "$env:USERPROFILE\.agents\skills"
```

source `skills/`의 정확히 다섯 디렉터리를 이름순으로 설치한다.

```text
p2s-coordination-setup
p2s-coordination-start
p2s-coordination-docs-route
p2s-coordination-handoff
p2s-coordination-doctor
```

이 root는 공유 부모일 뿐이다. installer가 쓰거나 검사하는 대상은 위 다섯 child
directory뿐이며, root 전체를 component로 취급하지 않는다.

manifest `components`는 기존 `launcher`, `runtime`, `codexPlugin`,
`claudeSkills`에 `codexSkills` 배열을 추가한다. 각 배열 항목은 현재와 동일하게
`path`, `installationId`, `payloadHash`, owner marker를 갖는다.

## 상태와 안전 규칙

설치 상태 산정, update, recover, rollback, uninstall validation에는 Codex standalone
skills가 네 번째 distributable component set으로 포함된다.

| 상황 | 동작 |
| --- | --- |
| 모든 P2S component 없음 | fresh install 허용 |
| manifest와 모든 inventory 일치 | complete; 더 높은 version의 `-Update`만 허용 |
| 일부 P2S marker 소유 component만 남음 | recoverable-partial; 명시적 `-Recover`만 허용 |
| P2S 대상 경로에 marker 없는 파일, hash/ID 불일치, manifest 경로 불일치 | unsafe; 쓰기 없이 중단 |

`CodexSkillsRoot`는 다른 설치 root와 같거나 그 하위/상위가 될 수 없다. 각 target은
safe root 및 child-path 검증을 통과해야 한다. transaction stage/swap 중 실패하면
plugin·Claude·standalone skills를 포함한 모든 기존 component를 rollback한다.

uninstall은 manifest의 모든 component와 metadata를 검증한 뒤에만 삭제한다. 특정
standalone skill 하나라도 foreign이거나 수정되면 아무 component도 삭제하지 않는다.

## 진단과 문서

`doctor`의 사용자 설치 진단 JSON에는 `codexSkills`를 추가한다. 이 결과는
plugin 상태와 별개로, 다섯 독립 skill의 present/missing/compatible을 보고한다.

README, 한국어 README, 설치 prompt, 첫 사용 가이드는 아래를 분명히 한다.

- Codex desktop/CLI는 plugin을 사용할 수 있다.
- JetBrains Codex IDE는 standalone skill root를 사용한다.
- installer 1.0.2 이상은 두 배포 위치를 함께 설치한다.
- 설치 후 IDE를 완전히 다시 시작하고 `$p2s` 또는 `/skills`로 확인한다.

## 검증

자동화 테스트는 다음을 증명한다.

1. fresh install manifest에 5 `codexSkills`와 6 `claudeSkills`가 정확히 기록된다.
2. 다섯 standalone skills가 source payload와 owner marker를 갖고 설치된다.
3. unrelated `.agents\\skills\\my-skill`은 install, update, recover, uninstall 동안 보존된다.
4. standalone skill 누락은 complete가 아닌 recoverable-partial이며 `-Recover` 없이 변경되지 않는다.
5. standalone skill의 foreign marker/hash는 install/recover/uninstall 모두 중단시키고 bytes를 보존한다.
6. swap failure가 standalone deployment 뒤에 발생해도 기존 inventory 전체가 복원된다.
7. doctor JSON이 plugin과 standalone skill 상태를 독립적으로 보고한다.
8. Python tests와 installer PowerShell integration suite가 통과한다.

## 수용 기준

- 새 설치 후 `%USERPROFILE%\\.agents\\skills\\p2s-coordination-start\\SKILL.md`를
  포함한 다섯 P2S directory가 존재한다.
- JetBrains IDE restart 뒤 P2S skills가 명시적 skill 목록에서 발견된다.
- uninstall 뒤 P2S 다섯 directory만 제거되고 다른 standalone skills는 남는다.
- 기존 1.0.1 complete installation은 1.0.2 `-Update`로 안전하게 새 inventory로
  전환된다.
