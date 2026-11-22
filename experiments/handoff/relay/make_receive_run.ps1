param(
    [ValidateSet('small', 'big')][string]$Size,
    [ValidateSet('yes', 'no')][string]$Skill,
    [string]$Name,
    [switch]$Ask,
    [switch]$Review,
    [string]$Date = '11-22'
)
# 이어받는 쪽 시험 폴더. 스킬 형식의 HANDOFF.md 가 들어 있다.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$exp = Split-Path -Parent $here
$repo = Split-Path -Parent (Split-Path -Parent $exp)
if ($Size -eq 'small') { $run = & "$exp\make_run.ps1" -Cond fterse -Name $Name }
else { $run = & "$exp\scale\make_scale_run.ps1" -Cond tags -Name $Name -Rules 60 -Protected 30 -Steps 20 }
$run = "$run".Trim()
$opt = @()
if ($Ask) { $opt += '--ask' }
if ($Review) { $opt += '--review' }
python -X utf8 "$here\to_handoff_md.py" $run @opt --date $Date
if ($Skill -eq 'yes') { Copy-Item "$repo\skill\p2s-coordinator" "$run\p2s-coordinator" -Recurse }
git -C $run -c core.autocrlf=false add -A
git -C $run -c core.autocrlf=false -c user.name=t -c user.email=t@t commit -q -m "인계 시점"
git -C $run tag -f base | Out-Null
$run
