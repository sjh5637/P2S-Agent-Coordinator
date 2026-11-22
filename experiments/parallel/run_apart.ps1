param([string[]]$Names)
# opencode(DeepSeek)로 apart 를 처음부터 끝까지 돌린다: 자리 만들기 → 그 자리에서 일하기 → 합치기. 단계마다 새 실행이다.
# Hermes 와 contributor·free 모델은 쓰지 않는다(사용자 지시 2026-11-22).
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$logs = Join-Path $here 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$oc = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\resources\opencode-cli.exe"
function Invoke-Agent($dir, $prompt, $log) {
    Push-Location $dir
    try { & $oc run --auto --format json --model 'opencode-go/deepseek-v4.1-flash' $prompt *> $log } finally { Pop-Location }
}
foreach ($name in $Names) {
    $run = Join-Path $here "runs\$name"
    & "$here\apart_stage.ps1" -Names $name -Do make | Out-Null
    Invoke-Agent $run ((Get-Content "$here\prompts\apart_send.txt" -Raw -Encoding utf8).Trim()) (Join-Path $logs "$name.send.log")
    & "$here\apart_stage.ps1" -Names $name -Do after-send
    $worker = Join-Path $here "runs\$name.worker.txt"
    if (Test-Path $worker) {
        Invoke-Agent $run ((Get-Content $worker -Raw -Encoding utf8).Trim()) (Join-Path $logs "$name.work.log")
    }
    & "$here\apart_stage.ps1" -Names $name -Do after-work
    Invoke-Agent $run ((Get-Content "$here\prompts\apart_merge.txt" -Raw -Encoding utf8).Trim()) (Join-Path $logs "$name.merge.log")
    & "$here\apart_stage.ps1" -Names $name -Do after-merge
}
