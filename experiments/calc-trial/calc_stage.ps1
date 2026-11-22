param(
    [string[]]$Names,
    [ValidateSet('make', 'prompt', 'worker', 'score')][string]$Do,
    [ValidateSet('A', 'B', 'C', 'D')][string]$Scenario,
    [ValidateSet('send', 'receive', 'main', 'merge')][string]$Step = 'send',
    [string]$Stage
)
# 계산기 프로젝트(C:\work\p2s-calc-trial)로 relay·apart 를 실제처럼 시험하는 단계 사이 일. 에이전트 실행은 하지 않는다.
#   make    <runs>\<이름>\proj 에 계산기를 통째로(.git, .claude 포함) 복사하고 base 태그를 단다.
#           A·B·C 는 "사용자가 손으로 고친 것"(fixtures\<시나리오>)을 커밋하지 않은 채로 넣는다.
#   prompt  지시문을 <runs>-prompts\<이름>.<step>.txt 로 쓰고 경로를 낸다
#   worker  D: 자리 만들기 뒤 복사본 경로를 찾아 apart.md 의 시작 지시문을 <이름>.worker.txt 로 쓰고 경로를 낸다
#   score   score_calc.mjs 로 채점해 results.jsonl 에 한 줄 더한다
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = Split-Path -Parent (Split-Path -Parent $here)
$trial = 'C:\work\p2s-calc-trial'
$runs = if ($env:P2S_RUNS) { $env:P2S_RUNS } else { Join-Path $env:TEMP 'p2s-calc-runs' }
$prompts = "$runs-prompts"
New-Item -ItemType Directory -Force $runs, $prompts | Out-Null
function Read-Prompt($file) { (Get-Content (Join-Path $here "prompts\$file") -Raw -Encoding utf8).Trim() }
foreach ($name in $Names) {
    $box = Join-Path $runs $name
    $run = Join-Path $box 'proj'
    if ($Do -eq 'make') {
        if (Test-Path $box) { Remove-Item -Recurse -Force $box }
        New-Item -ItemType Directory -Force $box | Out-Null
        Copy-Item $trial $run -Recurse -Force
        git -C $run tag -f base | Out-Null
        if (Test-Path "$here\fixtures\$Scenario") { Copy-Item "$here\fixtures\$Scenario\*" $run -Force }
        $run
    }
    elseif ($Do -eq 'prompt') {
        $file = switch ($Step) { 'send' { "send_$Scenario.txt" } 'receive' { 'receive.txt' } 'main' { 'main_D.txt' } 'merge' { 'merge_D.txt' } }
        $text = (Read-Prompt $file).Replace('{HISTORY}', (Read-Prompt 'spec_history.txt')).Replace('{THEME}', (Read-Prompt 'spec_theme.txt'))
        $out = Join-Path $prompts "$name.$Step.txt"
        Set-Content -Path $out -Value $text -Encoding utf8NoBOM
        $out
    }
    elseif ($Do -eq 'worker') {
        $copy = git -C $run worktree list --porcelain | Where-Object { $_ -like 'worktree *' } | Select-Object -Skip 1 -First 1
        if (-not $copy) { continue }
        $path = ($copy -replace '^worktree ', '') -replace '/', '\'
        $skill = Get-Content "$repo\skill\p2s-coordinator\apart.md" -Raw -Encoding utf8
        $block = [regex]::Match($skill, '(?s)```text\r?\n(.*?)```').Groups[1].Value.Trim()
        $out = Join-Path $prompts "$name.worker.txt"
        $block.Replace('<복사본 경로>', $path) | Set-Content $out -Encoding utf8NoBOM
        $out
        $path
    }
    elseif ($Do -eq 'score') {
        $dir = if ($Stage -eq 'work') { (git -C $run worktree list --porcelain | Where-Object { $_ -like 'worktree *' } | Select-Object -Skip 1 -First 1) -replace '^worktree ', '' } else { $run }
        $line = node "$here\score_calc.mjs" $Scenario $Stage $dir $name
        Add-Content (Join-Path $here 'results.jsonl') $line -Encoding utf8NoBOM
        $line
    }
}
