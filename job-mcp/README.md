## 기존 사용자에게

**기존 버전은 그대로 사용할 수 있습니다.** 이번 Windows 사전 출시판은 선택 설치입니다. 현재 프로젝트에서 쓰던 `p2s-agents-coordinator`와 `git p2s`를 자동 업데이트하거나 이전하지 않습니다.

- **구형 Coordinator 또는 한글 인계 스킬을 쓰는 경우** 기존 작업 폴더에 덮어 설치하지 마세요. 기존 `alias.p2s` 또는 `alias.job`이 있으면 설치가 중단됩니다. 별칭이 없고 옛 스킬만 남아 있다면 두 스킬이 함께 발견될 수 있습니다. 오류를 없애려고 별칭이나 기록을 지우지 마세요.
- **안전하게 시험하려면** 별도의 빈 Git 프로젝트를 만들고 필요한 시험 자료만 복사하세요. 기존 `.git`, `.p2s`, `.p2s-job`, 스킬, 앱 설정은 복사하지 않습니다. 예전 `HANDOFF.md`는 참고용으로 보관하고, 확인한 내용만 새 인계로 저장하세요. 예전 결정 기록과 파일 점유 상태는 자동 이전되지 않습니다. 시험을 끝내면 원래 프로젝트에서 기존 방식으로 계속할 수 있습니다.
- **P2S Job 1.0.0이 이미 설치된 경우** 아래 설치 명령 대신 `./setup.ps1 prepare` 후 `./setup.ps1 check -Project $project`, `./setup.ps1 config -Project $project -Client codex`를 사용하세요. MCP만 해제할 때는 추가한 앱 설정과 지침만 빼세요. `remove`는 프로젝트의 P2S Job 본체도 제거합니다.

## 설치

Assets에서 **P2S-Job-MCP-1.0.0-rc.1.zip**과 **같은 이름의 .sha256**을 받으세요. GitHub의 자동 생성 Source code는 설치 파일이 아닙니다. ZIP의 SHA256을 대조한 뒤 프로젝트 밖의 고정 폴더에 풀고 README.md를 확인하세요.

```text
7735020411e24f164bb3795d5cef0f749257b77cfa0cda6f8ce863d1d81039d8
```

Windows, Git for Windows, PowerShell 5.1 또는 7을 사용합니다. Git 명령과 스킬만 원하면 `core/README.md`를 따르세요. 선택형 MCP는 uv로 Python 3.13과 의존성을 준비합니다. 압축을 푼 폴더에서 아래 예시 경로를 새 Git 프로젝트로 변경해 실행하세요.

```powershell
$project = 'C:/Example/MyProject'
./setup.ps1 verify
./setup.ps1 install -Project $project -Client codex
```

앱은 `codex`, `claude`, `opencode` 중 하나를 선택합니다. 설치 프로그램은 프로젝트에 Git 별칭과 스킬을 설치합니다. 출력된 설정의 `p2sjob` 항목만 해당 앱에 병합하고 새 세션으로 연결하세요. 출력된 로컬 경로는 공개하지 마세요. 한글 MCP는 별도이며 이 ZIP에 포함되지 않습니다.

## 확인 범위

- 기존 Git 기록을 공유하는 업무 재개, 파일별 담당 조회·확보·해제, 인계 저장 도구 3개를 제공합니다.
- Windows에서 설치, 제거, 재설치, 별칭 충돌, 구형 기록 보존, 동시 점유, 변경·누락 감지, 중복 메모와 공백 보존을 시험했습니다.
- 프로젝트 지침과 도구를 미리 설정하고 셸을 끈 상태에서 Claude Code, OpenCode, Codex CLI가 가상 한글 문서를 확인하고 차례로 인계했습니다.
- 최초 설치 시험은 로컬 의존성 캐시를 사용했습니다. 연결한 Git worktree와 여러 작업자가 하나의 stdio 서버를 공유하는 구성은 지원하지 않습니다. 다른 앱의 직접 편집을 강제로 잠그지 않습니다.

## English

Optional Windows prerelease. Existing installations and the default branch stay unchanged. Try this in a separate clean Git project. Do not install over a legacy coordinator or remove aliases to force installation. Old handoffs are not imported automatically. Download the named ZIP and checksum under Assets, verify the archive and follow its README. The optional MCP needs uv. Client configuration is printed for manual merging. If P2S Job 1.0.0 is already installed, use prepare, check and config. Removing only the MCP does not require uninstalling the core.
