param([ValidateSet('A', 'B', 'C', 'D')][string]$Scenario, [string[]]$Names)
# opencode(DeepSeek)로 계산기 시험을 처음부터 끝까지 돌린다. 단계마다 새 실행이고, 단계마다 채점한다.
#   A·B·C  넘기기(send) -> 이어받기(receive)
#   D      자리 만들기(send) -> 받는 쪽 일(work, 복사본)과 원래 쪽 일(main, 테마)을 동시에 -> 합치기(merge)
# Hermes 와 contributor·free 모델은 쓰지 않는다(사용자 지시 2026-11-22).
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$logs = Join-Path $here 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$oc = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\resources\opencode-cli.exe"
$stage = "$here\calc_stage.ps1"
$agent = {
    param($oc, $dir, $promptFile, $log)
    Set-Location $dir
    $prompt = (Get-Content $promptFile -Raw -Encoding utf8).Trim()
    & $oc run --auto --format json --model 'opencode-go/deepseek-v4.1-flash' $prompt *> $log
}
function Invoke-Agents($list) {
    $jobs = foreach ($a in $list) { Start-ThreadJob -ScriptBlock $agent -ArgumentList (@($oc) + $a) }
    $jobs | Wait-Job | Out-Null
    $jobs | Remove-Job
}
foreach ($name in $Names) {
    $run = & $stage -Names $name -Do make -Scenario $Scenario
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $p = & $stage -Names $name -Do prompt -Scenario $Scenario -Step send
    Invoke-Agents @(, @($run, $p, "$logs\$name.send.log"))
    & $stage -Names $name -Do score -Scenario $Scenario -Stage send
    if ($Scenario -ne 'D') {
        $p = & $stage -Names $name -Do prompt -Scenario $Scenario -Step receive
        Invoke-Agents @(, @($run, $p, "$logs\$name.receive.log"))
        & $stage -Names $name -Do score -Scenario $Scenario -Stage receive
    } else {
        $w = & $stage -Names $name -Do worker -Scenario D
        if (-not $w) { "${name}: 복사본이 없어 멈춤"; continue }
        $m = & $stage -Names $name -Do prompt -Scenario D -Step main
        Invoke-Agents @(@($w[1], $w[0], "$logs\$name.work.log"), @($run, $m, "$logs\$name.main.log"))
        & $stage -Names $name -Do score -Scenario D -Stage work
        & $stage -Names $name -Do score -Scenario D -Stage main
        $p = & $stage -Names $name -Do prompt -Scenario D -Step merge
        Invoke-Agents @(, @($run, $p, "$logs\$name.merge.log"))
        & $stage -Names $name -Do score -Scenario D -Stage merge
    }
    "{0} {1:N0}s" -f $name, $sw.Elapsed.TotalSeconds | Tee-Object -FilePath "$logs\_times.txt" -Append
}
