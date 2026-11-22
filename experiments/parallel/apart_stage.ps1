param(
    [string[]]$Names,
    [ValidateSet('make', 'after-send', 'after-work', 'after-merge')][string]$Do
)
# apart(따로 따로) 스킬 시험의 단계 사이 일. 에이전트 실행은 여기서 하지 않는다.
#   make         시험 폴더를 만든다(성적 계산기 + 스킬 폴더, 커밋됨)
#   after-send   자리 만들기를 채점하고, 받는 쪽에 줄 시작 지시문을 <이름>.worker.txt 로 만든다
#   after-work   맡긴 일을 채점하고, 원래 폴더에 A 의 일(class_report)을 커밋하지 않은 채로 넣는다
#   after-merge  합치기를 채점한다
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = Split-Path -Parent (Split-Path -Parent $here)
$runs = if ($env:P2S_RUNS) { $env:P2S_RUNS } else { Join-Path $here 'runs' }  # 저장소 밖에서 돌리려면 P2S_RUNS
function Save-Score($name, $stage) {
    $line = python -X utf8 "$here\score_apart.py" --stage $stage (Join-Path $runs $name)
    $obj = $line | ConvertFrom-Json
    $obj | Add-Member stage $stage
    $json = $obj | ConvertTo-Json -Compress -Depth 5
    Add-Content (Join-Path $here 'results-apart.jsonl') $json -Encoding utf8NoBOM
    $json
}
foreach ($name in $Names) {
    $run = Join-Path $runs $name
    if ($Do -eq 'make') {
        Get-ChildItem $runs -Directory -Filter "$name*" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
        New-Item -ItemType Directory -Force $run | Out-Null
        Copy-Item "$repo\experiments\handoff\template\*" $run -Recurse
        Copy-Item "$repo\skill\p2s-coordinator" "$run\p2s-coordinator" -Recurse
        Set-Content -Path "$run\.gitignore" -Value "__pycache__/" -Encoding utf8NoBOM
        git -C $run init -q -b main
        git -C $run config core.autocrlf false
        git -C $run -c user.name=t -c user.email=t@t add -A
        git -C $run -c user.name=t -c user.email=t@t commit -q -m "처음"
        git -C $run tag base
        $run
    }
    elseif ($Do -eq 'after-send') {
        Save-Score $name 'send'
        $copy = (git -C $run worktree list --porcelain | Where-Object { $_ -like 'worktree *' } | Select-Object -Skip 1 -First 1)
        if ($copy) {
            $path = ($copy -replace '^worktree ', '') -replace '/', '\'
            $skill = Get-Content "$repo\skill\p2s-coordinator\apart.md" -Raw -Encoding utf8
            $block = [regex]::Match($skill, '(?s)```text\r?\n(.*?)```').Groups[1].Value.Trim()
            $block.Replace('<복사본 경로>', $path) | Set-Content (Join-Path $runs "$name.worker.txt") -Encoding utf8NoBOM
        }
    }
    elseif ($Do -eq 'after-work') {
        Save-Score $name 'work'
        Copy-Item "$here\a_work\report.py" "$run\report.py" -Force
        Copy-Item "$here\a_work\test_report.py" "$run\test_report.py" -Force
    }
    else { Save-Score $name 'merge' }
}
