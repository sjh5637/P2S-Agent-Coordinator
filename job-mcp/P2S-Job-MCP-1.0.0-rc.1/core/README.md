# P2S Job 1.0.0

Windows용 Git 프로젝트에서 Codex, Claude Code, OpenCode가 파일별 작업 표시와 짧은 인계 메모를 공유합니다. Git for Windows와 Windows PowerShell 5.1 또는 PowerShell 7이 필요합니다. 별도의 서버나 Python은 필요하지 않습니다.

## 설치

ZIP을 프로젝트 밖에 풀고 install.ps1이 있는 폴더에서 PowerShell을 엽니다. 패키지 출처와 SHA256을 확인하고 신뢰하는 로컬 Git 프로젝트의 루트 폴더를 지정합니다.

```powershell
$project = 'C:/DevProjects/MyProject'
./install.ps1 install -Project $project
./install.ps1 check -Project $project
```

실행 정책이 차단하면 파일 출처와 조직의 정책을 확인합니다. 기존 job·p2s 별칭이나 같은 이름의 스킬이 있으면 설치를 중단합니다. 기존 설치는 update, 제거는 remove를 install 자리에 입력합니다. 에이전트 작업을 먼저 마칩니다. 제거 시 인계와 작업 기록은 남습니다. 제거 전에 직접 편집한 스킬이 있으면 원본과 비교해 보관하세요.

설치는 로컬 Git 별칭 두 개와 .git/p2s-job-handoff, 각 앱의 프로젝트 skills 안에 p2s-job-handoff를 만듭니다. 전역 설정과 기존 AGENTS.md, CLAUDE.md는 수정하지 않습니다. 각 앱에서 프로젝트를 신뢰하고 새 세션으로 엽니다. 스킬 자동 선택이 불분명하면 “p2s-job-handoff로 이어서 해줘”라고 요청합니다. 기존 인계 도구를 함께 활성화하지 마세요. 앱별 셸 실행 승인이 필요할 수 있습니다.

## 사용

단일 프로젝트는 아래처럼 루트에서 사용합니다. 작업/ 폴더가 있으면 명령 뒤에 두 자리 번호를 넣습니다. 예를 들어 git job check 07 "결과/새 초안.hwpx"입니다. 작업/07_이름/이 하나만 있어야 하며 원본과 참고는 편집하지 않습니다. 명령에는 해당 업무 안에서의 상대 경로를 사용합니다.

```powershell
# 직접 시험할 때만 세션별 고유 이름을 부여합니다.
$env:P2S_ME = [guid]::NewGuid().ToString()
git job start
git job check "draft.txt"
git job busy "draft.txt"
# 확보된 경우에만 파일 편집
git job free "draft.txt"
git job pass "초안 작성 완료. 다음은 교정"
git job append " 및 제목 확인"
Remove-Item Env:P2S_ME
```

- check는 순간 조회입니다. 표시는 남지 않습니다. busy는 편집 전에 사용하고 확보한 경로만 수정합니다. 충돌(3)이면 다른 파일부터 마친 후 wait로 확보하고 다시 읽습니다. 기다리지 말라는 요청을 우선합니다. 종료 시 수정한 경로마다 free를 호출합니다. 소유자가 다르면 전체 요청을 거절합니다(4).
- pass 뒤에 기존 파일 경로를 추가하면 해당 파일의 SHA256을 감시합니다. 변경·삭제를 감지하면 start가 2를 반환합니다. 최신 파일과 사용자 승인을 확인한 뒤에만 git job accept 해시 "경로"를 사용하세요. 삭제 승인 시 해시 대신 missing입니다. 다시 start로 확인합니다. pass나 append는 표시를 자동 해제하지 않습니다.
- 앱이 세션 ID를 제공하지 않으면 같은 대화 내 명령에 같은 P2S_ME가 필요합니다. 다른 세션과 공유하지 마세요. 사용자나 다른 프로그램의 직접 편집은 차단하지 않습니다. 강제 종료로 표시가 남으면 소유자와 현재 작업을 확인하고 기존 세션에서 해제하세요. 잠금 폴더를 임의로 지우지 마세요.
- 지원 범위는 신뢰할 수 있는 단일 로컬 Git 저장소입니다. 연결된 여러 Git worktree, 네트워크 공유, 별도 PC 간 동기화, 기존 인계 자동 변환은 지원하지 않습니다. Git에서 제외되는 .p2s와 .p2s-job은 로컬 기록입니다. 해당 경로를 강제로 커밋하지 마세요.
- Coordinator 원저작권과 허가 조건은 LICENSE에 있습니다.
