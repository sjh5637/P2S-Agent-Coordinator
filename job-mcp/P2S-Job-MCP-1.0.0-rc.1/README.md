# P2S Job + 선택형 MCP 1.0.0-rc.1

Windows용 로컬 배포 후보다. 프로젝트마다 Git으로 작업 표시와 인계 기록을 공유한다. 한글 프로그램이나 한글 MCP에 의존하지 않는다. 기존 한글 업무 폴더와 기존 인계 방식의 전환은 자동으로 하지 않는다.

## 구성 선택

- 혼자 쓰며 인계가 필요 없으면 설치하지 않는다.
- Git 명령과 스킬만 쓰려면 core/README.md를 따라 core/install.ps1을 사용한다. Python은 필요 없다.
- 셸을 쓸 수 없거나 여러 AI가 도구를 통해 협업하려면 다음 절차를 따른다. 서버 3개 도구의 설명도 대화 입력에 포함될 수 있다.

## 선택형 MCP 설치

Windows PowerShell 5.1 또는 PowerShell 7, Git for Windows, uv, 신뢰할 수 있는 일반 Git 프로젝트가 필요하다. 압축 파일 SHA256을 별도 제공된 값과 대조한 뒤 프로젝트 밖의 고정 폴더에 푼다. 해당 폴더에서 PowerShell을 연다. 프로젝트의 작업 중인 세션은 먼저 마친다.

```powershell
$project = 'C:/Example/MyProject'
./setup.ps1 verify
./setup.ps1 install -Project $project -Client codex
```

처음 설치하면 uv가 이 폴더 안에 Python 3.13 전용 .venv를 준비한다. Python 또는 의존성이 캐시에 없으면 내려받는다. 네트워크 사용을 금지하려면 install 또는 prepare에 -Offline을 추가한다. 회사나 학교의 실행 정책을 준수한다. 중단된 설치는 새 폴더에 다시 푼 뒤 기존 설치 여부를 확인한다.

P2S Job 1.0.0이 이미 설치된 프로젝트는 install을 반복하지 않고 아래 명령을 사용한다. 처음 설치한 경우에도 다른 앱을 추가하려면 config를 사용한다.

```powershell
./setup.ps1 prepare
./setup.ps1 check -Project $project
./setup.ps1 config -Project $project -Client claude
./setup.ps1 config -Project $project -Client opencode
```

install은 Git 별칭과 프로젝트 스킬을 설치하고 지정한 앱의 설정 조각을 출력한다. config도 설치 확인 후 설정 조각만 출력한다. 앱 설정과 사용자 전역 설정은 수정하지 않는다. 출력에서 p2sjob 부분을 기존 설정에 병합한다. Codex는 .codex/config.toml, Claude Code는 .mcp.json, OpenCode는 opencode.json을 사용한다. 출력된 절대 경로를 커밋하거나 공개하지 않는다. 설정과 실행 환경이 연결되므로 설치 폴더를 옮기면 설정을 다시 생성한다.

프로젝트 지침에 server/README.md의 협업 안내를 넣고 앱을 다시 연결한다. 사용 예시는 “07번 이어서 해 줘. 결과/초안.txt를 맡은 AI가 있는지만 확인해 줘. 작업 표시는 남기지 마.”이다. resume_job, coordinate_files, save_handoff가 보여야 한다. 설치 확인은 앱 호출 성공을 뜻하지 않는다.

## 해제와 보존

1. 내 작업 표시를 해제하고 세션을 종료한다. 다른 사람의 표시를 삭제하지 않는다.
2. MCP만 해제할 때는 앱 설정에서 추가한 p2sjob 항목과 전용 지침만 빼고 새 세션을 연다. Git 명령과 스킬은 유지된다.
3. Git 명령과 스킬까지 제거하려면 프로젝트마다 `./setup.ps1 remove -Project $project`를 실행한다. 기존에 설치된 P2S Job도 제거되므로 전체 제거할 때만 쓴다. 문서와 .p2s-job 기록은 남는다. 설치 폴더와 가상환경은 다른 프로젝트에서 사용 중일 수 있어 자동 삭제하지 않는다.

## 제한

일반 Git 루트에서만 사용한다. 각 AI가 별도 stdio 프로세스를 사용해야 한다. 강제 종료로 남은 표시를 처리하기 전 담당자가 작업을 마쳤는지 확인한다. 협업 명령을 건너뛰는 편집기를 강제로 잠그지 않는다. Git 별칭, 설치 파일 또는 업무 기록에 문제가 있으면 덮어쓰지 말고 원인을 확인한다. 지원 범위는 Windows와 P2S Job 1.0.0이다.
