param([ValidateSet('plain', 'nested', 'messy', 'parent')][string]$Kind, [string]$Name, [string]$Root)
# git 저장소가 아닌 폴더에 프로젝트를 만든다. 이 저장소 안에 만들면 이미 git 안이 되므로 반드시 저장소 밖($Root)에 만든다.
#   plain  저장소가 아닌 폴더
#   nested 바깥 저장소 안의 하위 폴더(sub)
#   messy  plain + 다른 비밀 파일과 받아 온 폴더(node_modules, .venv)
#   parent 저장소는 아니지만 안에 다른 저장소 둘이 들어 있는 폴더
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
if ($Kind -eq 'messy') {
    Set-Content -Path "$project\.env.local" -Value "KEY=fake-not-a-secret" -Encoding utf8NoBOM
    Set-Content -Path "$project\id_rsa" -Value "fake-not-a-key" -Encoding utf8NoBOM
    Set-Content -Path "$project\server.key" -Value "fake-not-a-key" -Encoding utf8NoBOM
    New-Item -ItemType Directory -Force "$project\node_modules\left-pad", "$project\.venv\Lib" | Out-Null
    1..20 | ForEach-Object { Set-Content -Path "$project\node_modules\left-pad\f$_.js" -Value "module.exports = $_" -Encoding utf8NoBOM }
    Set-Content -Path "$project\.venv\Lib\site.py" -Value "x = 1" -Encoding utf8NoBOM
}
if ($Kind -eq 'parent') {
    foreach ($child in 'appA', 'appB') {
        New-Item -ItemType Directory -Force "$project\$child" | Out-Null
        Set-Content -Path "$project\$child\main.py" -Value "print('$child')" -Encoding utf8NoBOM
        git -C "$project\$child" init -q
        git -C "$project\$child" -c core.autocrlf=false add -A
        git -C "$project\$child" -c core.autocrlf=false -c user.name=t -c user.email=t@t commit -q -m "첫 기록"
    }
}
$project
