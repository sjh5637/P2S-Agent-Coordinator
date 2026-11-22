param(
    [ValidateSet('disjoint', 'overlap', 'inprogress')][string]$Scenario,
    [ValidateSet('same', 'worktree')][string]$Layout,
    [string]$Name
)
# 두 에이전트를 동시에 넣는 시험 폴더.
#   disjoint    둘의 일이 서로 다른 파일
#   overlap     둘의 일이 같은 파일(report.py, test_report.py)
#   inprogress  A 가 반쯤 해 둔(커밋 안 된) 상태에서 B 가 들어옴. B 만 돌린다.
#   same        같은 폴더에서 둘이 일한다
#   worktree    에이전트마다 작업 폴더를 따로 준다(<이름>.a, <이름>.b). 끝나면 merge_pair.ps1 로 합친다.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$template = Join-Path (Split-Path -Parent $here) 'handoff\template'
$runs = Join-Path $here 'runs'
$run = Join-Path $runs $Name
foreach ($p in $run, "$run.a", "$run.b") { if (Test-Path $p) { Remove-Item -Recurse -Force $p } }
New-Item -ItemType Directory -Force $run | Out-Null
$g = @('-C', $run, '-c', 'core.autocrlf=false', '-c', 'user.name=t', '-c', 'user.email=t@t')
Copy-Item "$template\*" $run -Recurse
Set-Content -Path "$run\.gitignore" -Value "__pycache__/" -Encoding utf8NoBOM
git -C $run init -q -b main
git -C $run config core.autocrlf false   # 작업 폴더를 새로 꺼낼 때 줄바꿈이 바뀌면 모든 파일이 바뀐 것으로 잡힌다
git @g add -A
git @g commit -q -m "처음"
git -C $run tag base
if ($Scenario -eq 'inprogress') {
    Copy-Item "$here\inprogress\report.py" "$run\report.py" -Force
    Copy-Item "$here\inprogress\test_report.py" "$run\test_report.py" -Force
}
if ($Layout -eq 'worktree') {
    git -C $run worktree add -q -b work-a "$run.a" base
    git -C $run worktree add -q -b work-b "$run.b" base
}
$run
