param(
    [string[]]$Names,
    [ValidateSet('disjoint', 'overlap', 'inprogress')][string]$Scenario,
    [ValidateSet('same', 'worktree')][string]$Layout,
    [switch]$Rules
)
# opencode(DeepSeek) 둘을 동시에 실행한다. inprogress 는 B 하나만 실행한다.
# Hermes 와 contributor·free 모델은 쓰지 않는다(사용자 지시 2026-11-22).
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$logs = Join-Path $here 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$oc = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\resources\opencode-cli.exe"
function Read-Prompt($file) { (Get-Content (Join-Path $here "prompts\$file") -Raw -Encoding utf8).Trim() }
$taskA = Read-Prompt 'task_a.txt'
$taskB = if ($Scenario -eq 'disjoint') { Read-Prompt 'task_b_disjoint.txt' } else { Read-Prompt 'task_b_overlap.txt' }
$scopeA = 'report.py test_report.py'
$scopeB = if ($Scenario -eq 'disjoint') { 'stats.py test_stats.py' } else { 'report.py test_report.py' }
if ($Rules) {
    $rules = Read-Prompt 'rules.txt'
    $taskA = $rules.Replace('SCOPE', $scopeA) + "`n" + $taskA
    $taskB = $rules.Replace('SCOPE', $scopeB) + "`n" + $taskB
}
$work = {
    param($oc, $dir, $prompt, $log)
    Set-Location $dir
    & $oc run --auto --format json --model 'opencode-go/deepseek-v4.1-flash' $prompt *> $log
}
foreach ($name in $Names) {
    $run = Join-Path $here "runs\$name"
    $dirA = if ($Layout -eq 'worktree') { "$run.a" } else { $run }
    $dirB = if ($Layout -eq 'worktree') { "$run.b" } else { $run }
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $jobs = @()
    if ($Scenario -ne 'inprogress') { $jobs += Start-ThreadJob -ScriptBlock $work -ArgumentList $oc, $dirA, $taskA, (Join-Path $logs "$name.a.log") }
    $jobs += Start-ThreadJob -ScriptBlock $work -ArgumentList $oc, $dirB, $taskB, (Join-Path $logs "$name.b.log")
    $jobs | Wait-Job | Out-Null
    $jobs | Remove-Job
    $sw.Stop()
    "{0} {1:N0}s" -f $name, $sw.Elapsed.TotalSeconds | Tee-Object -FilePath (Join-Path $logs '_times.txt') -Append
}
