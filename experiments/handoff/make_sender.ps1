param([string]$Variant, [string]$Name)
$exp = Split-Path -Parent $MyInvocation.MyCommand.Path
$run = Join-Path $exp "runs\$Name"
if (Test-Path $run) { Remove-Item -Recurse -Force $run }
New-Item -ItemType Directory -Force $run | Out-Null
$g = @('-C', $run, '-c', 'core.autocrlf=false', '-c', 'user.name=agent', '-c', 'user.email=a@a')
# 1단계: 처음 구현(반올림, 90점)
Copy-Item "$exp\template\*" $run -Recurse
Copy-Item "$exp\sender\stage1\grade.py" "$run\grade.py" -Force
Set-Content -Path "$run\.gitignore" -Value "__pycache__/" -Encoding utf8NoBOM
if ($Variant -eq 'v2') { Copy-Item "$exp\sender\p2s_handoff.py" "$run\p2s_handoff.py" }
git -C $run init -q
git @g add -A
git @g commit -q -m "평균·등급 구현"
git -C $run tag session-start
# 2단계: 대화에서 요청받은 정정(버림)
Copy-Item "$exp\sender\stage2\grade.py" "$run\grade.py" -Force
git @g add -A
git @g commit -q -m "평균을 버림으로 변경(학교 규정)"
# 3단계: 사용자가 말없이 손으로 고친 것(89.5, 빈 목록 0, 버전) - 커밋 안 됨
Copy-Item "$exp\template\grade.py" "$run\grade.py" -Force
$run
