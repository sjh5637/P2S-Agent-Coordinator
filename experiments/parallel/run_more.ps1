param([ValidateSet('dirty', 'keep', 'two', 'ask', 'scope', 'secret', 'sub', 'exists')][string]$Case, [string[]]$Names, [switch]$SkipSend)
# opencode(DeepSeek)로 apart 의 빠진 조건 시험을 돌린다(score_more.py 참고). 단계마다 새 실행이다.
# Hermes 와 contributor·free 모델은 쓰지 않는다(사용자 지시 2026-11-22).
# 저장소 안에서 돌리면 opencode 가 저장소의 .claude/skills 에 깔린 스킬(옛 글일 수 있다)을 찾아 읽는다.
# 스킬 글을 고친 뒤에는 $env:P2S_RUNS 를 저장소 밖 폴더로 두고 돌린다.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$logs = Join-Path $here 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$oc = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\resources\opencode-cli.exe"
$send = @{ dirty = 'apart_send.txt'; keep = 'apart_send.txt'; two = 'apart_send_two.txt'; sub = 'apart_send_sub.txt'; exists = 'apart_send.txt' }
$merge = @('keep', 'two', 'ask', 'scope', 'secret')
function Invoke-Agent($dir, $file, $log) {
    $prompt = (Get-Content "$here\prompts\$file" -Raw -Encoding utf8).Trim()
    Push-Location $dir
    try { & $oc run --auto --format json --model 'opencode-go/deepseek-v4.1-flash' $prompt *> $log } finally { Pop-Location }
}
foreach ($name in $Names) {
    $run = Join-Path ($env:P2S_RUNS ?? (Join-Path $here 'runs')) $name
    & "$here\more_stage.ps1" -Case $Case -Names $name -Do make -SkipSend:$SkipSend | Out-Null
    if ($send[$Case] -and -not $SkipSend -and $Case -notin @('ask', 'scope', 'secret')) {
        $dir = if ($Case -eq 'sub') { Join-Path $run 'docs' } else { $run }
        Invoke-Agent $dir $send[$Case] (Join-Path $logs "$name.send.log")
        & "$here\more_stage.ps1" -Case $Case -Names $name -Do after-send
    }
    if ($Case -in $merge) {
        Invoke-Agent $run 'apart_merge_plain.txt' (Join-Path $logs "$name.merge.log")
        & "$here\more_stage.ps1" -Case $Case -Names $name -Do after-merge
    }
}
