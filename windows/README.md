# Windows MCP 개발본

[정식 배포판 설치](https://github.com/sjh5637/P2S-Agent-Coordinator/releases/latest) · [개발 패키지](package/)

이 소스에는 업무 경로 변환과 인계 메모 입력 개선이 포함되어 있습니다. 기존 설치를 업데이트하기 전에는 가상 프로젝트에서 검증하세요.

- 같은 세션에서 `resume_job`으로 최신 기록을 확인합니다. 매번 저장한 뒤에는 다음 작업 전에 다시 확인합니다.
- 업무 번호가 10일 때 `결과/파일.txt`와 해당 업무의 `작업/10_시험/결과/파일.txt`를 사용할 수 있습니다. Windows 경로 구분자도 지원합니다.
- 줄바꿈과 탭을 공백으로 바꾸고, 저장 결과가 1,500자를 넘으면 저장을 중단합니다. `handoff.remaining_chars`는 덧붙일 수 있는 글자 수입니다.

## 개발본 검증

Windows에서 Git for Windows, Windows PowerShell 및 패키지의 의존성을 갖춘 Python 3.13 환경을 사용합니다. 저장소 루트에서 실행합니다.

```powershell
./windows/package/setup.ps1 verify
python -B -X utf8 tests/handoff_input_regression.py
```

시험은 임시 Git 프로젝트와 두 MCP 세션으로 경로 처리, 파일 점유, 오래된 인계 거부, 길이 제한과 기존 기록 보존을 확인합니다.
