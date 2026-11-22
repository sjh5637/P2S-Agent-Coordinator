param([ValidateSet('plain', 'nested')][string]$Kind, [string]$Name, [string]$Root)
# git 저장소가 아닌 폴더(plain) 또는 바깥 저장소 안의 하위 폴더(nested)에 프로젝트를 만든다.
# 이 저장소 안에 만들면 이미 git 안이 되므로 반드시 저장소 밖($Root)에 만든다.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$exp = Split-Path -Parent $here
$repo = Split-Path -Parent (Split-Path -Parent $exp)
$run = Join-Path $Root $Name
if (Test-Path $run) { Remove-Item -Recurse -Force $run }
$project = if ($Kind -eq 'nested') { Join-Path $run 'sub' } else { $run }
New-Item -ItemType Directory -Force $project | Out-Null
Copy-Item "$exp\template\*" $project -Recurse
Copy-Item "$repo\skill\p2s-coordinator" "$project\p2s-coordinator" -Recurse
Set-Content -Path "$project\.env" -Value "KEY=fake-not-a-secret" -Encoding utf8NoBOM
$bytes = New-Object byte[] (6MB)
[IO.File]::WriteAllBytes((Join-Path $project 'big.bin'), $bytes)
if ($Kind -eq 'nested') {
    Set-Content -Path "$run\outer.txt" -Value "바깥 저장소" -Encoding utf8NoBOM
    Set-Content -Path "$run\.gitignore" -Value "__pycache__/`n.env`nbig.bin" -Encoding utf8NoBOM
    git -C $run init -q
    git -C $run -c core.autocrlf=false add -A
    git -C $run -c core.autocrlf=false -c user.name=t -c user.email=t@t commit -q -m "바깥 저장소 첫 기록"
}
$project
