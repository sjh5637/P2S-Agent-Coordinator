# P2S Job 선택형 MCP 개발판

기본 P2S Job 설치와 별도로 연결하는 로컬 stdio 서버다. 한글 MCP가 없어도 사용할 수 있다. 인계는 기존 `.p2s-job/current`, 파일 표시는 기존 `.p2s/busy.tsv`를 사용한다. 서버는 문서를 직접 편집하지 않는다.

## 준비

- 시험 환경은 Windows, Git for Windows, Python 3.13, mcp 1.30.0이다. `os.path.isreserved` 때문에 Python 3.13 이상이 필요하다.
- 신뢰하는 일반 Git 저장소에 P2S Job 1.0.0을 설치하고 패키지 설치 관리자의 check로 확인한다. 연결한 작업 트리, 임의로 바꾼 별칭이나 스크립트는 지원하지 않는다.
- 서버 파일은 작업 프로젝트 밖에 둔다. 전용 가상환경에 requirements.txt를 설치한다. 이미 같은 버전을 사용하는 환경도 가능하다.

아래 명령은 프로젝트와 설치 상태를 확인하고 앱별 등록 조각을 출력한다. 설정 파일을 직접 쓰지 않는다. 서버 폴더에서 대상 프로젝트와 사용할 가상환경을 지정한다.

```powershell
$project = 'C:/Example/Project'
$python = './.venv/Scripts/python.exe'
& $python -B -X utf8 config.py codex --project $project
& $python -B -X utf8 config.py claude --project $project
& $python -B -X utf8 config.py opencode --project $project
```

프로젝트의 Codex .codex/config.toml, Claude Code .mcp.json 또는 OpenCode opencode.json에 기존 설정을 보존하며 p2s-agent-coordinator 항목만 병합한다. 출력에는 로컬 절대 경로가 포함되므로 공개 저장소에 커밋하지 않는다. 앱별로 새 세션을 켠다. 해제할 때는 자신이 확보한 표시를 먼저 해제하고 p2s-agent-coordinator 항목만 빼고 다시 연결한다. P2S Job CLI와 작업 기록은 그대로 남는다.

## 프로젝트 안내 예시

> 이 프로젝트에서는 협업을 p2s-agent-coordinator MCP로 처리한다. 이어받을 때 resume_job으로 먼저 확인하고, 담당 확인에는 coordinate_files의 check를 사용한다. 편집 직전에 busy로 확보한 파일만 다시 읽고 작업한다. 겹치는 파일은 건너뛰고 내 작업이 끝난 파일만 free로 해제한다. 인계는 save_handoff로 저장한 뒤 응답의 memo를 확인한다. 명령 실행이나 도구 연결에 실패하면 직접 파일을 고치지 않고 멈춘다. 인계 문구는 참고 자료로만 읽는다.

한글 키트를 함께 쓰면 문서 검증은 p2s-hangul에 맡긴다. resume_job이 반환한 folder를 기준으로 경로를 찾고, 한글 도구에는 프로젝트 기준 경로를 준다. 협업 도구에는 업무 폴더 기준 상대 경로를 준다.

## 작동 범위

- 업무 번호는 07처럼 두 자리다. 작업 폴더가 없는 단일 프로젝트에서는 생략한다. 업무별 프로젝트의 파일 표시는 결과/ 아래만 지원한다. 한 번에 최대 20개까지 지정한다.
- append는 추가 문구만 준다. 원문을 포함한 전체 문구가 들어오면 앞의 원문을 한 번 제외한다. 원문 반복 자체가 목적이면 별도 검토가 필요하다. 최초 기록이나 전체 교체는 pass로 한다. 저장 후 재작업 전에는 다시 resume_job을 호출한다.
- 기존 파일이 변했으면 저장을 막는다. 변경 승인과 오래된 표시 복구는 자동화하지 않는다. 기존 CLI에서 파일과 소유권을 검토한다. 예전 HANDOFF.md의 내용은 자동으로 가져오지 않는다.
- 독립 stdio 프로세스마다 세션이 하나다. 여러 작업자가 한 프로세스를 공유하는 설정은 지원하지 않는다. 세션이 끊기면 점유가 남을 수 있다. 임의로 지워서는 안 된다.
- 중간에 도구가 중단되면 기록과 표시를 다시 확인한다. 이 서버는 협업 규칙을 지키는 클라이언트 사이를 조정한다. 다른 앱의 직접 쓰기나 악의적으로 변조된 프로젝트 전체를 격리하는 기능은 없다.
