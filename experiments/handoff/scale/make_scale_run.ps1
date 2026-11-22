param([string]$Cond, [string]$Name, [int]$Rules = 24, [int]$Protected = 12, [int]$Steps = 10)
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$exp = Split-Path -Parent $here
$run = Join-Path $exp "runs\$Name"
if (Test-Path $run) { Remove-Item -Recurse -Force $run }
New-Item -ItemType Directory -Force $run | Out-Null
python -X utf8 "$here\make_scale.py" $run $Cond $Rules $Protected $Steps | Out-Null
git -C $run init -q
git -C $run -c core.autocrlf=false add -A
git -C $run -c core.autocrlf=false -c user.name=t -c user.email=t@t commit -q -m base
git -C $run tag base
$run
