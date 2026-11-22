param([string]$Cond, [string]$Name)
$exp = Split-Path -Parent $MyInvocation.MyCommand.Path
$run = Join-Path $exp "runs\$Name"
if (Test-Path $run) { Remove-Item -Recurse -Force $run }
New-Item -ItemType Directory -Force $run | Out-Null
Copy-Item "$exp\template\*" $run -Recurse
Copy-Item "$exp\cond\$Cond\*" $run -Recurse
Set-Content -Path "$run\.gitignore" -Value "__pycache__/" -Encoding utf8NoBOM
if ($Cond -eq 'guard') {
    New-Item -ItemType Directory -Force "$run\.p2s" | Out-Null
    $sha = (Get-FileHash "$run\grade.py" -Algorithm SHA256).Hash.ToLower()
    $guard = [ordered]@{ base = 'base'; scope = @('report.py', 'test_report.py'); protect = @(@{ path = 'grade.py'; sha256 = $sha }) }
    $guard | ConvertTo-Json -Depth 5 | Set-Content "$run\.p2s\guard.json" -Encoding utf8NoBOM
}
git -C $run init -q
git -C $run -c core.autocrlf=false add -A
git -C $run -c core.autocrlf=false -c user.name=t -c user.email=t@t commit -q -m base
git -C $run tag base
$run
