# Coordinator 설치·프로젝트 연결 안내와 설계 해설

작성 기준: 2026-10-12, 이 저장소의 현재 작업 파일. 사용자 PC에 설치된 사본과 같다고 가정하지 않는다.

## 1. 설치가 왜 그렇게 번거로웠나

사용자가 느낀 어려움은 실제 구조에서 비롯된다. 현재 Coordinator는 **사용자 계정에 도구를 설치하는 일**, **에이전트가 스킬을 읽게 하는 일**, **프로젝트에 협업 규칙을 연결하는 일**, **프로젝트별 문서·검증 정책을 정하는 일**이 나뉘어 있다.

여기에 기존 JetBrains 안내가 “Claude에서 설치하고 멈춤 → IDE 재시작 → Codex에서 확인하고 멈춤 → 연결 계획을 만들고 멈춤 → 승인 후 적용 → 정책 계획 → 승인 후 적용”이라는 대화 절차를 더했다. 사용자는 각 단계의 전달자가 되어야 했다.

안전하게 파일을 변경하려는 의도는 타당하다. 그러나 **도구 내부의 여러 단계를 사용자가 모두 중계해야 하는 구조까지 필수인 것은 아니다.** 같은 에이전트가 설치와 진단을 이어서 수행할 수 있고, 읽기 전용 확인마다 새 지시를 받을 기술적 이유도 없다.

현재의 핵심 한계는 다음과 같다.

1. `install.ps1`은 계정용 설치기다. 프로젝트 연결까지 해 주지 않는다.
2. `setup`은 프로젝트 연결의 기본 틀을 만든다. 프로젝트별 정책 결정은 별도 `configure`다.
3. 두 명령은 각각 계획을 만들고 각각의 `planId`로 적용한다.
4. 이를 합칠 `onboard`는 설계 문서에 있지만 현재 CLI에는 없다.
5. 같은 `1.0.2`라도 작업 중인 소스와 이전에 설치한 사본의 명령 구성이 다를 수 있다.

따라서 지금 안내만 바꿔서 “한 명령, 한 승인, 완전 자동”이라고 약속하면 사실과 다르다. **지금 가능한 최소 절차와 앞으로 구현할 통합 절차를 구분해야 한다.**

## 2. ‘설치 완료’는 세 단계로 나눠 봐야 한다

| 단계 | 의미 | 확인 방법 | 아직 보장하지 않는 것 |
| --- | --- | --- | --- |
| 계정 설치 완료 | 실행기·런타임·스킬 파일이 계정 폴더에 배치됨 | 실행기의 `version`, `--help`, 설치 진단 | IDE가 새 스킬을 읽었는지 |
| 호스트 인식 완료 | 현재 에이전트 세션에서 스킬을 사용할 수 있음 | 호스트의 스킬 목록·명시적 스킬 호출 | 해당 프로젝트에 정책이 설정됐는지 |
| 프로젝트 준비 완료 | 연결 파일·지침·문서 경로·검증 정책을 정함 | `doctor --setup`, `selftest` 결과 확인 | 제품 테스트 통과, 다른 에이전트 자동 실행 |

`ready`는 협업 설정의 준비 상태다. 제품 코드가 정확하다거나 테스트가 실행됐다는 뜻이 아니다. 현재 readiness 판정은 최소한의 검토 표시를 확인하므로, 정책 내용의 품질까지 사람이 검토해야 한다.

```mermaid
flowchart TD
    A[Coordinator 소스 저장소] --> B[install.ps1: 계정 설치]
    B --> C[런타임과 실행기]
    B --> D[Codex·Claude 스킬 파일]
    D --> E[필요할 때 호스트 새 세션 또는 재시작]
    C --> F[프로젝트 선택]
    F --> G[setup: 연결 계획과 적용]
    G --> H[기본 상태 baseline]
    H --> I[configure: 프로젝트 정책 계획과 적용]
    I --> J[doctor와 selftest]
    J --> K[협업 작업 시작]
```

## 3. 어디에 무엇이 설치되는가

기본 경로는 다음과 같다. 사용자 이름은 `$env:USERPROFILE`로 계산한다.

| 위치 | 역할 | 반복 주기 |
| --- | --- | --- |
| `%USERPROFILE%\.p2s-agent-coordinator` | 설치 기록·버전별 Python 소스·실행기 | 계정 최초 설치 및 배포 버전 업데이트 |
| `%USERPROFILE%\.codex\plugins\p2s-agent-coordination` | Codex 플러그인 사본 | 계정 설치·업데이트 |
| `%USERPROFILE%\.agents\skills` 아래 P2S 소유 폴더 | Codex 독립 스킬 사본 | 계정 설치·업데이트 |
| `%USERPROFILE%\.claude\skills` 아래 P2S 소유 폴더 | Claude 스킬 사본 | 계정 설치·업데이트 |
| 각 프로젝트의 `.agent-coordination` | 해당 프로젝트 설정·작업 기록 | 프로젝트마다 연결 |
| 각 프로젝트의 `AGENTS.md`·`CLAUDE.md` 등 | 에이전트가 협업 절차를 발견하는 관리 블록 | 프로젝트마다 연결 |

**새 프로젝트를 만들 때마다 계정 설치기를 다시 실행하는 구조가 아니다.** 계정에 설치가 정상이라면 새 프로젝트에서는 연결과 정책 설정부터 진행한다.

프로젝트 내부 스킬 폴더 하나를 복사하는 방식보다 복잡한 이유는, 이 도구가 지침뿐 아니라 실행기·상태·파일 소유권·버전 관리까지 함께 제공하기 때문이다.

## 4. 설치 전에 정할 두 경로

아래 명령은 **PowerShell 7**에서 실행한다. 첫 두 줄은 자신의 실제 경로로 바꾼다.

```powershell
$CoordinatorRoot = 'C:\work\P2S-Agent-Coordinator'
$ProjectRoot = 'C:\work\MyProject'
$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'
```

- `CoordinatorRoot`: 설치기와 Coordinator 소스가 있는 곳.
- `ProjectRoot`: 앞으로 협업할 실제 프로젝트. 설치 소스와 다른 폴더여도 된다.
- `P2S`: 계정에 설치된 실행기. PATH 등록 없이 절대 경로로 호출한다.

설치기는 PowerShell 7, Git 기반 프로젝트 사용 환경, Python 3.11 이상을 전제로 한다. Python 확인은 `py -3`가 실제로 선택하는 버전을 기준으로 한다.

```powershell
$PSVersionTable.PSVersion
py -3 -c "import sys; print(sys.executable); print(sys.version)"
```

PowerShell은 7 이상, 선택된 Python은 3.11 이상이어야 한다. `python --version`이 적합해도 `py -3`가 다른 버전을 고르면 설치기가 거절할 수 있다. 현재 `-PythonLauncher`는 내부에서 `-3` 인자를 붙여 실행하므로 임의의 `python.exe` 경로를 넣는 우회책으로 설명하면 안 된다.

Coordinator 런타임의 Python 외부 의존성은 없다. 일반 설치에 `pip install pytest`는 필요하지 않다. pytest는 Coordinator 자체를 개발·테스트할 때의 의존성이다.

## 5. 이미 설치되어 있는지 먼저 확인

```powershell
Test-Path -LiteralPath $P2S
```

`True`라면 바로 재설치하지 말고 다음을 확인한다.

```powershell
& $P2S version
& $P2S --help
```

현재 소스 기준으로 프로젝트 초기화에는 `setup`, 정책 설정에는 `configure`, 최종 확인에는 `doctor`, `selftest`가 필요하다. 실행기 도움말에 없는 명령은 그 설치본에서 사용할 수 없다.

### 같은 버전인데 명령이 없는 경우

설치기는 `src`를 버전별 설치 폴더로 복사한다. 소스 저장소를 수정했다고 이미 설치된 런타임까지 바뀌지는 않는다.

현재 작업 파일의 패키지 버전은 `1.0.2`다. 그런데 구현 중인 변경도 있으므로, 이전에 설치한 `1.0.2`에 현재 작업 파일의 기능이 모두 있다고 보장할 수 없다. **버전 문자열과 명령 도움말을 함께 확인해야 한다.**

현재 업데이트 규칙은 새 패키지 버전이 설치 버전보다 엄격하게 커야 한다. 같은 버전의 소스를 덮어쓰기 위해 `-Update`를 반복하는 방식은 지원하지 않는다. 기능이 빠진 설치본은 적절히 버전을 올려 검증한 배포본으로 업데이트해야 한다. 소유권 해시나 manifest를 수동 조작해서 통과시키지 않는다.

## 6. 계정에 처음 설치하기

실행기가 없다는 것만으로 새 설치라고 단정하지 않는다. 기존 manifest나 일부 스킬만 남아 있다면 부분 설치일 수 있다. 그런 상태는 아래 복구 절을 따른다.

아직 설치한 적 없는 계정이라면, 준비된 소스 저장소에서 실행한다.

```powershell
$Installer = Join-Path $CoordinatorRoot 'scripts\install.ps1'
if (-not (Test-Path -LiteralPath $Installer)) {
    throw 'Coordinator 소스 경로와 설치기 파일을 확인하세요.'
}
& $Installer -Scope CurrentUser
```

설치 오류가 나오면 그 결과를 먼저 확인한다. 성공한 경우 실행기의 실제 동작을 확인한다.

```powershell
if (-not (Test-Path -LiteralPath $P2S)) {
    throw '설치 실행기를 찾을 수 없습니다.'
}
& $P2S version
if ($LASTEXITCODE -ne 0) { throw '설치 실행기 검증에 실패했습니다.' }
& $P2S --help
if ($LASTEXITCODE -ne 0) { throw '설치 명령 목록 확인에 실패했습니다.' }
```

이 작업은 프로젝트 파일을 연결하지 않는다. 기본 설치는 PATH도 수정하지 않는다.

설치 후 현재 호스트에서 스킬이 보이지 않을 때 새 에이전트 세션을 열거나 해당 IDE·호스트를 재시작한다. **반드시 Claude로 설치하고 Codex로 넘어가야 한다는 실행기 제약은 없다.** 기존 안내의 역할 분담이다. 터미널에서 직접 설치하거나 실행 권한이 있는 같은 에이전트가 계속 진행해도 된다.

스킬 파일이 존재한다는 진단 결과와 호스트가 스킬을 읽었다는 사실은 다르다. 이름을 명시해서 스킬을 요청했을 때 실제로 로드되는지도 확인한다.

## 7. 새 프로젝트와 기존 프로젝트의 차이

| 상황 | 권장 진입 | 먼저 확인할 것 |
| --- | --- | --- |
| 협업 지침이 없는 새 Git 프로젝트 | `setup --mode new` | Git 저장소 루트, 유효한 HEAD, 앞으로 쓸 지침 |
| 기존 지침·스킬·협업 방식이 있는 프로젝트 | `setup --mode adopt` | 기존 지침 내용, 변경 중인 파일, 기존 협업 절차와 충돌 |
| 이미 연결했지만 연결 파일에 문제가 있음 | 진단 후 필요하면 `repair` 계획 | 정확히 무엇이 깨졌는지, 보존할 설정 |
| Git이 없는 자료 폴더 | 먼저 적용 적합성 판단 | 현재 Coordinator의 Git·HEAD 기반 추적이 필요한지 |

기존 프로젝트에서 `new`를 기본값으로 밀어붙이지 않는다. `adopt`는 기존 루트 지침의 관리 블록 밖 내용을 보존하는 방향이다. 그래도 지침 파일에 변경이 생기므로 구체적인 계획을 확인해야 한다.

### 프로젝트의 Git 상태 확인

```powershell
git -C $ProjectRoot rev-parse --show-toplevel
if ($LASTEXITCODE -ne 0) { throw '프로젝트가 Git 저장소인지 먼저 확인하세요.' }
git -C $ProjectRoot rev-parse --verify HEAD
if ($LASTEXITCODE -ne 0) { throw '최초 커밋이 없는 저장소입니다.' }
git -C $ProjectRoot status --short
```

출력한 루트가 의도한 프로젝트 루트인지 확인한다. 상위 저장소 아래의 하위 폴더를 독립 프로젝트로 착각하지 않는다. 기존 수정 사항은 강제로 되돌리거나 자동 커밋하지 않는다.

완전히 새 폴더라면 Git 초기화와 최초 커밋부터 준비한다. 최초 커밋에 포함할 파일은 프로젝트 작성자가 정한다. 이 안내는 기존 프로젝트에 `git init`, 전체 파일 `git add`, 자동 커밋을 일괄 실행하도록 하지 않는다.

## 8. 프로젝트 연결: setup

아래 함수는 CLI 실패를 JSON 변환 오류로 덮어쓰지 않도록 한다. 이 터미널 세션에서 한 번 정의한다.

```powershell
function Invoke-P2SJson {
    param([string[]]$P2SArguments)
    $OutputLines = & $P2S @P2SArguments
    if ($LASTEXITCODE -ne 0) {
        throw 'P2S 명령이 실패했습니다. 위 오류를 먼저 확인하세요.'
    }
    ($OutputLines -join "`n") | ConvertFrom-Json
}
```

기존 프로젝트는 다음과 같이 계획을 만든다. 새 프로젝트라면 `$Mode`만 `new`로 바꾼다.

```powershell
$Mode = 'adopt'
$SetupPlan = Invoke-P2SJson -P2SArguments @(
    '--repo', $ProjectRoot, 'setup', '--mode', $Mode
)
$SetupPlan | ConvertTo-Json -Depth 20
```

여기까지는 계획 생성이다. 보통 다음 종류의 변경을 제안한다.

- `.agent-coordination/config.json`: 협업 설정.
- 작업 기록 및 런타임 파일의 Git 제외 규칙.
- 새 프로젝트의 `AGENTS.md`·`CLAUDE.md`, 또는 기존 프로젝트에서 선택된 루트 지침의 관리 블록.

실제 생성·변경 목록은 계획을 기준으로 한다. `planId`, 대상 경로, 기존·변경 후 해시와 metadata, 미해결 사항을 확인한다. 잘못된 기존 설정을 기본값으로 대체하려는 계획은 특히 내용을 확인한다.

현재 계획 출력은 완전한 본문 diff 미리보기가 아니다. 에이전트가 진행한다면 변경될 관리 블록과 설정 내용을 함께 설명해야 검토가 쉽다. 이 출력 한계도 사용자가 “무엇을 승인하는지” 이해하기 어려운 이유다.

계획이 의도와 맞으면 직접 적용한다. 에이전트에게 맡겼다면 해당 `planId`를 지정해 승인한다.

```powershell
& $P2S --repo $ProjectRoot setup --mode $Mode --apply $SetupPlan.planId
if ($LASTEXITCODE -ne 0) { throw '프로젝트 연결 적용에 실패했습니다.' }
```

중간에 대상 파일이 바뀌어 계획 ID가 맞지 않으면 새 계획을 만들고 변경 내용을 다시 확인한다. 이전 승인을 새 계획에 자동 재사용하지 않는다.

**setup이 성공해도 보통 baseline 상태다.** 실행기가 없어진 것이 아니라 정책 선택이 남은 것이다.

## 9. 프로젝트 정책: configure

이 단계가 현재 설치 경험을 특히 복잡하게 만든다. 도구가 문서·package script·CI 후보를 찾을 수는 있지만, 어떤 문서를 읽고 어떤 검증을 요구할지를 최종적으로 선택해야 한다. 선택은 별도 JSON 파일로 전달한다.

선택 파일은 다음 네 필드를 갖는다.

| 필드 | 결정할 내용 |
| --- | --- |
| `rootInstructionPaths` | 프로젝트 공통 지침 경로 |
| `documentRoutes` | 변경 종류·경로별로 읽을 문서와 검증 프로필 |
| `verificationProfiles` | 프로필별 필수 검증 명령 |
| `documentRoutesReviewed` | 문서 연결을 실제로 검토했는지 |

다음은 **Python 프로젝트의 문서 변경 한 종류를 설명하는 형식 예시**다. `AGENTS.md`·`README.md`가 실제로 있고, AGENTS에 관리 블록이 있으며, 프로젝트 환경에서 pytest를 사용하는 경우에만 그 부분을 그대로 쓸 수 있다. 전체 프로젝트용 완성 정책은 아니다.

```json
{
  "rootInstructionPaths": ["AGENTS.md"],
  "documentRoutes": [
    {
      "changeType": "documentation",
      "pathGlobs": ["docs/**", "README.md"],
      "read": ["README.md"],
      "priority": 10,
      "updateWhen": "사용 방법이나 문서 구조가 바뀔 때 관련 안내를 갱신한다.",
      "verificationProfile": "repository-policy"
    }
  ],
  "verificationProfiles": {
    "read-only": {"requiredCommands": []},
    "targeted-change": {"requiredCommands": ["python -m pytest"]},
    "contract-change": {"requiredCommands": ["python -m pytest"]},
    "repository-policy": {"requiredCommands": ["git diff --check"]}
  },
  "documentRoutesReviewed": true
}
```

실제 프로젝트에서는 UI·도메인 로직·데이터 계약·보안·빌드 등 필요한 변경 종류의 경로도 정한다. npm 프로젝트라면 실제 package script를 확인해 명령을 정한다. pytest나 npm test를 존재 확인 없이 기본값으로 붙이지 않는다.

루트 지침 후보에 README가 나타나더라도 그대로 선택하지 않는다. 현재 selftest는 선택된 모든 루트 지침에 Coordinator 관리 마커가 있는지 확인한다. README는 일반적으로 읽을 문서 경로로 두고, 관리 블록이 있는 AGENTS·CLAUDE를 공통 지침으로 선택하는 편이 일관된다.

선택 파일은 프로젝트 밖 임시 작업 위치에 두어도 된다. 자신이 작성·검토한 파일의 실제 경로를 지정한다.

```powershell
$SelectionPath = 'C:\work\MyProject-p2s-selection.json'
$ConfigurePlan = Invoke-P2SJson -P2SArguments @(
    '--repo', $ProjectRoot, 'configure', '--selection', $SelectionPath
)
$ConfigurePlan | ConvertTo-Json -Depth 20
```

계획과 정책을 검토한 다음 적용한다.

```powershell
& $P2S --repo $ProjectRoot configure --selection $SelectionPath --apply $ConfigurePlan.planId
if ($LASTEXITCODE -ne 0) { throw '프로젝트 정책 적용에 실패했습니다.' }
```

configure는 선택된 루트 지침 목록과 문서 경로 목록을 교체한다. 기존 설정에 항목 하나를 덧붙인다고 생각하고 불완전한 선택 파일을 넘기면 안 된다. 검증 프로필은 선택 파일에 포함한 프로필을 갱신한다.

현재는 문서 경로가 비어 있어도 검토 표시와 일부 프로필 선택만으로 readiness가 ready가 될 수 있다. 빈 명령 목록도 허용한다. **초록색 상태만 만들기 위해 빈 정책으로 채우면 도입 목적을 달성하지 못한다.**

configure는 검증 명령을 저장한다. 그 명령을 실제 실행해서 제품 테스트를 끝내 주는 단계가 아니다.

## 10. 최종 확인과 첫 사용

```powershell
& $P2S --repo $ProjectRoot doctor --setup --json
$DoctorExitCode = $LASTEXITCODE
& $P2S --repo $ProjectRoot selftest --json
$SelftestExitCode = $LASTEXITCODE
Write-Output "doctor=$DoctorExitCode selftest=$SelftestExitCode"
```

결과의 각 실패 항목을 확인한다. selftest는 설치 파일·설정·프로젝트 준비 상태·관리 마커 등을 읽어서 확인한다. 작업 claim을 생성하거나 프로젝트 코드를 수정하지 않는다.

현재 selftest는 `ready` 불리언과 검사 결과를 반환한다. 설계 문서의 `READY / NOT_CONNECTED / BROKEN` 세 상태 API는 아직 구현되어 있지 않다. 연결 전 프로젝트에서 설정 파일이 없다는 오류가 나왔다고 계정 설치 자체가 깨졌다고 단정하면 안 된다.

설치가 끝난 뒤 첫 작업에서는 대상 프로젝트에서 context와 필요한 문서 경로를 확인한다. 작업 규모에 따라 claim을 만들고, 끝나면 인수인계 기록을 남기는 것이 협업 흐름이다. 설치 확인을 위해 가짜 claim이나 가짜 인수인계를 만들 필요는 없다.

## 11. 반복 설치·업데이트·복구를 혼동하지 않기

| 상태 | 처리 | 피할 행동 |
| --- | --- | --- |
| 계정 설치 정상, 새 프로젝트 추가 | 새 프로젝트에서 setup·configure | 계정 설치 반복 |
| 정상 설치, 더 높은 배포 버전 준비 | 설치기에 `-Update` | 같은 버전 덮어쓰기 시도 |
| 설치기가 소유권을 확인한 부분 설치 | 원인 확인 후 `-Recover` | 무조건 폴더 삭제 |
| 외부 수정·소유권 불일치 | 변경과 소유권을 조사하고 보존 | 해시·manifest 위조, 강제 덮어쓰기 |
| 프로젝트 연결 이상 | doctor와 프로젝트 repair 계획 검토 | 계정 설치와 프로젝트 초기화를 동시에 반복 |

업데이트 예시는 다음과 같다. 실제 배포 버전이 더 높고 기존 소유 파일이 정상인 경우다.

```powershell
& $Installer -Scope CurrentUser -Update
```

복구 예시는 설치기가 복구 가능한 부분 설치로 판정한 경우에 사용한다. 새 설치나 일반 업데이트의 대체 명령이 아니다.

```powershell
& $Installer -Scope CurrentUser -Recover
```

`-Update`와 `-Recover`는 함께 사용할 수 없다. 기본과 다른 경로로 설치했다면 이후 진단·업데이트·복구도 동일 경로를 기준으로 해야 한다. 진단에는 `P2S_INSTALL_ROOT`, `P2S_CODEX_PLUGIN_ROOT`, `P2S_CODEX_SKILLS_ROOT`, `P2S_CLAUDE_SKILLS_ROOT` 환경변수 지원이 있다.

## 12. 멈췄을 때 무엇을 확인할까

| 증상 | 먼저 의심할 곳 | 다음 행동 |
| --- | --- | --- |
| 실행기가 없음 | 미설치·다른 설치 경로·부분 설치 | 경로와 설치 기록 확인 |
| Python 버전 거절 | `py -3`가 고른 인터프리터 | 해당 출력 확인 후 Python 런처 환경 정리 |
| configure 또는 selftest가 없음 | 설치본과 작업 소스의 차이 | `--help`와 배포 버전 확인 |
| 스킬 파일은 있는데 호출 안 됨 | 호스트의 로딩 상태 | 명시적 호출, 필요하면 새 세션·재시작 |
| setup 후 CONFIG_BASELINE | 정책 선택 미완료 | configure 진행 |
| setup 전 config missing | 아직 연결하지 않은 프로젝트 | 계정 설치 실패와 구분 |
| selftest의 루트 마커 실패 | 선택한 루트 지침에 관리 블록 없음 | 루트 선택과 setup 결과 확인 |
| 계획 ID 불일치 | 계획 이후 대상 내용 변경 | 새 계획과 새 변경 내용 확인 |
| ownership/hash 오류 | 설치 파일의 외부 수정 | 보존·조사 후 적합한 복구 결정 |
| Git 또는 HEAD 오류 | 저장소 아님·최초 커밋 없음 | 프로젝트 기반 상태 먼저 준비 |

정확한 오류를 분류하기 전에 “다시 설치해 주세요”라고 안내하는 것이 가장 큰 반복 원인 중 하나다.

## 13. 에이전트에게 한 번에 맡길 때 쓸 요청문

아래 요청은 대화의 중계 부담을 줄인다. **현재 구현의 setup·configure 두 계획을 하나의 승인으로 합쳐 주는 요청은 아니다.** 정확한 계획별 승인 지침은 지킨다.

```text
Coordinator 소스: C:\work\P2S-Agent-Coordinator
연결 대상: C:\work\MyProject
대상은 기존 프로젝트이므로 adopt를 기준으로 진행해 줘.

계정 설치, 호스트 스킬 인식, 프로젝트 연결, 프로젝트 정책 준비를 구분해서 확인해 줘.
정상 설치가 있으면 재설치하지 말고 version과 --help로 필요한 명령부터 확인해 줘.
미설치라면 계정 최초 설치를 진행해 줘. 기존 설치의 강제 교체나 삭제는 하지 마.
설치와 진단을 위해 Claude와 Codex 사이를 내가 중계하게 하지 말고,
현재 에이전트가 할 수 있는 읽기·진단·준비는 이어서 수행해 줘.

기존 지침·수정 사항·협업 스킬을 읽고 충돌을 설명해 줘.
setup 계획을 만들고 실제로 바뀔 내용을 이해할 수 있게 보여 줘.
승인이 필요한 정확한 planId와 이유를 한 번에 제시해 줘.
승인한 계획을 적용한 뒤에는 진단을 위해 다시 허락을 묻지 말고 계속해 줘.

정책 선택 JSON은 프로젝트 문서·테스트 스크립트·CI를 근거로 네가 작성해 줘.
내가 직접 JSON을 만들거나 다른 에이전트에게 설명을 다시 전달하게 하지 마.
configure 계획과 검증 명령의 근거를 제시하고 해당 planId 승인을 받아 적용해 줘.
마지막으로 doctor와 selftest를 실행해 실제 결과를 알려 줘.

설계에만 있는 onboard나 /p2s-start를 사용 가능한 명령처럼 안내하지 마.
호스트 재시작이나 실제 정책 결정 등 내가 해야 하는 일만 구체적으로 요청해 줘.
설치 검증과 프로젝트 테스트 실행 결과를 구분해 줘.
```

새 프로젝트라면 “새 Git 프로젝트이므로 new를 기준으로”로 바꾼다. 새 저장소의 최초 커밋이 없다면 그 준비가 먼저 필요하다.

## 14. 설치기 내부는 어떻게 작동하는가

단순 복사보다 절차가 많은 이유는 여러 설치 위치를 함께 관리하기 때문이다.

```mermaid
flowchart LR
    A[Python·경로·기존 소유권 검사] --> B[임시 staging에 구성]
    B --> C[복사한 런타임 실행 확인]
    C --> D[소유권 기록과 파일 해시 작성]
    D --> E[런타임·플러그인·스킬·실행기 교체]
    E --> F[현재 버전 포인터와 설치 기록]
    E --> G[실패 시 이전 상태로 rollback 시도]
```

런타임은 버전별 디렉터리에 보관하고 실행기는 `current.json`에 기록한 Python 및 런타임을 사용한다. 따라서 설치 후 그 Python을 제거하거나 경로를 바꾸면 실행기가 영향을 받을 수 있다.

소유권 마커와 해시는 Coordinator가 만든 파일인지, 설치 뒤 외부에서 바뀌었는지 구분하는 장치다. 다른 스킬이나 사용자 수정 파일을 덮어쓰지 않기 위한 설계다.

여러 위치를 하나의 파일시스템 연산으로 원자 교체하는 것은 아니다. 임시 구성과 교체 순서, rollback으로 실패를 관리한다. rollback도 실패하면 복구 자료가 남을 수 있으므로 오류 출력을 보존해야 한다.

Windows 실행기에는 한글 등 경로 처리를 위한 임시 junction 기반 보조 처리도 있다. 실행 실패가 Python 코드 자체의 문제인지, 실행기·임시 경로 권한 문제인지 구분할 필요가 있다.

## 15. 원래 지향하는 설계와 현재 구현의 차이

| 항목 | 현재 구현 | 설계 문서의 방향 |
| --- | --- | --- |
| 계정 설치 | 별도 install.ps1 | 계정 설치는 계속 별도 범위 |
| 프로젝트 최초 연결 | setup 계획·적용 | onboard로 연결·정책을 통합 |
| 정책 선택 전달 | 별도 selection JSON | 후보를 조사해 통합 계획으로 제시 |
| 프로젝트 변경 승인 | setup·configure 각각 | 하나의 통합 변경 계획, 한 번의 정확한 승인 |
| 시작 진입점 | 개별 스킬과 CLI | 명시적 `/p2s-start` 제안 |
| 준비 상태 | readiness와 selftest의 ready 여부 | READY·NOT_CONNECTED·BROKEN 구분 |
| 자동 테스트 실행 | 설정 저장과 진단 중심 | onboarding 자체는 테스트·빌드·배포를 무단 실행하지 않음 |

```mermaid
flowchart TD
    A[사용자가 이 프로젝트에 연결 요청] --> B[계정 설치와 프로젝트 상태 조사]
    B --> C[기존 지침·문서·검증 후보 조사]
    C --> D[연결과 정책을 하나의 구체적 계획으로 제시]
    D --> E[사용자가 해당 계획 승인]
    E --> F[충돌 확인 후 한 계획 적용]
    F --> G[읽기 전용 selftest]
    G --> H[준비 완료 또는 정확한 남은 문제 표시]
```

이 마지막 그림은 **목표 설계**다. 현재 실행 가능한 설치 절차와 혼동하면 안 된다.

사용자가 원하는 “따라락 설치”는 두 범위로 나누면 현실적이다. 계정 도구는 한 번 설치하고, 프로젝트는 한 번 요청해 통합 계획을 확인하고 연결한다. 기존 프로젝트의 문서·테스트 기준은 실제 내용에 따라 달라지므로 무조건 같은 파일을 복사하는 것으로 대신할 수 없다. 그 판단과 JSON 작성 부담을 에이전트가 맡는 것이 핵심이다.

이를 구현하려면 onboard 명령·통합 계획·명시적 시작 스킬·상태 구분뿐 아니라 배포 버전과 설치 검사도 함께 맞춰야 한다. 현재 설치기는 Codex 독립 스킬 5개, Claude 스킬 6개를 정확히 요구한다. selftest 스킬 폴더만 추가하는 것으로는 배포가 완성되지 않는다.

## 16. 확인 근거와 이 문서의 검증 범위

이 설명은 다음 파일의 현재 내용에 근거한다.

- [설치기](../../scripts/install.ps1), [설치 공통 처리](../../scripts/P2S.Install.psm1)
- [현재 CLI](../../src/p2s_coord/cli.py), [프로젝트 연결](../../src/p2s_coord/setup_service.py)
- [정책 선택·readiness](../../src/p2s_coord/configuration_service.py), [설정 형식](../../src/p2s_coord/config.py)
- [doctor](../../src/p2s_coord/doctor.py), [selftest](../../src/p2s_coord/selftest.py)
- [기존 설치 직후 안내](first-use-after-install.ko.md), [기존 JetBrains 설치 프롬프트](jetbrains-ide-install-prompts.ko.md)
- [통합 onboard 설계](../specs/2026-09-13-guided-onboard-design.ko.md)
- [안전한 onboarding·selftest 설계](../../archive/old-design-docs/specs/2026-09-16-safe-onboarding-and-selftest-design.ko.md)
- [해당 구현 계획](../../archive/old-design-docs/plans/2026-09-16-safe-onboarding-and-selftest.md)

이번 문서 작성은 계정 설치나 실제 프로젝트 연결을 실행하지 않았다. 현재 소스에 대한 명령·예시 형식·문서 링크 검증과, PC 설치 성공 및 제품 전체 테스트 통과는 별개의 주장이다.
