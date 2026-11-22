param(
    [string[]]$Names,
    [ValidateSet('make', 'prompt', 'merge', 'score')][string]$Do,
    [ValidateSet('solo', 'split', 'twice', 'half')][string]$Method,
    [ValidateSet('work', 'review')][string]$Step = 'work',
    [ValidateSet('a', 'b')][string]$Side = 'a',
    [string]$Stage
)
# 한 팀 시험의 단계 사이 일. 에이전트 실행은 여기서 하지 않는다(run_team.ps1 이 DeepSeek 로, Claude 는 손으로).
#   make    시험 폴더 <runs>\<이름>\proj 를 만든다. split 이면 작업 폴더 둘(proj.a, proj.b)도 만든다.
#           twice·half 는 검토만 견주는 시험이라 버그 6개를 심은 fixtures\buggy 를 처음 커밋에 넣는다
#   prompt  에이전트에게 줄 지시문을 <runs>-prompts\<이름>.<method>-<step>-<side>.txt 로 쓰고 경로를 낸다
#   merge   split 의 두 작업 폴더를 커밋해 proj 로 합친다(작성자 p2s-test). 합치기 전에 proj 가 바뀌어
#           있으면(에이전트가 스스로 합친 것) results.jsonl 에 stage=merge 줄로 남긴다
#   score   채점해 results.jsonl 에 한 줄 더한다(-Stage 로 단계 이름)
# 시험마다 폴더를 따로 두고 지시문은 다른 폴더에 둔다. 처음 배치(시험 폴더와 지시문이 한 폴더에 나란히)에서
# DeepSeek 가 옆 시험 폴더와 지시문 파일을 들여다봤다(RESULTS.md).
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = Split-Path -Parent (Split-Path -Parent $here)
$runs = if ($env:P2S_RUNS) { $env:P2S_RUNS } else { Join-Path $env:TEMP 'p2s-team2' }  # 저장소 밖(저장소의 CLAUDE.md·스킬을 읽지 않게)
$prompts = "$runs-prompts"
New-Item -ItemType Directory -Force $runs, $prompts | Out-Null
function Read-Prompt($file) { (Get-Content (Join-Path $here "prompts\$file") -Raw -Encoding utf8).Trim() }
function Invoke-Git($dir) { git -C $dir -c core.autocrlf=false -c user.name=p2s-test -c user.email=t@t @args }
function Add-Result($line) { Add-Content (Join-Path $here 'results.jsonl') $line -Encoding utf8NoBOM; $line }
$parse = Read-Prompt 'spec_parse.txt'
$rank = Read-Prompt 'spec_rank.txt'
foreach ($name in $Names) {
    $box = Join-Path $runs $name
    $run = Join-Path $box 'proj'
    if ($Do -eq 'make') {
        if (Test-Path $box) { Remove-Item -Recurse -Force $box }
        New-Item -ItemType Directory -Force $run | Out-Null
        Copy-Item "$repo\experiments\handoff\template\*" $run -Recurse
        if ($Method -in 'twice', 'half') { Copy-Item "$here\fixtures\buggy\*" $run }
        Set-Content -Path "$run\.gitignore" -Value "__pycache__/" -Encoding utf8NoBOM
        git -C $run init -q -b main
        git -C $run config core.autocrlf false
        Invoke-Git $run add -A
        Invoke-Git $run commit -q -m "처음"
        git -C $run tag base
        if ($Method -eq 'split') {
            git -C $run worktree add -q -b work-a "$run.a" base
            git -C $run worktree add -q -b work-b "$run.b" base
        }
        $run
    }
    elseif ($Do -eq 'prompt') {
        $mine = if ($Side -eq 'a') { 'parse' } else { 'rank' }
        $other = if ($Side -eq 'a') { 'rank' } else { 'parse' }
        if ($Method -eq 'solo') {
            $text = Read-Prompt "solo_$Step.txt"
        } elseif ($Method -eq 'twice') {
            $text = Read-Prompt 'solo_review.txt'
        } elseif ($Method -eq 'half') {
            $text = (Read-Prompt 'half_review.txt').Replace('{MINE}', $mine).Replace('{OTHER}', $other).Replace('{FILES}', "$mine.py test_$mine.py")
        } elseif ($Step -eq 'work') {
            $text = (Read-Prompt 'split_work.txt').Replace('{MINE}', $mine).Replace('{OTHER}', $other).Replace('{FILES}', "$mine.py test_$mine.py")
        } else {
            $text = (Read-Prompt 'split_review.txt').Replace('{OTHER}', $other).Replace('{FILES}', "$other.py test_$other.py").Replace('{DIR}', $run)
        }
        $text = $text.Replace('{PARSE}', $parse).Replace('{RANK}', $rank)
        $out = Join-Path $prompts "$name.$Method-$Step-$Side.txt"
        Set-Content -Path $out -Value $text -Encoding utf8NoBOM
        $out
    }
    elseif ($Do -eq 'merge') {
        $dirty = @(git -C $run status --porcelain --untracked-files=all | Where-Object { $_ -notmatch '__pycache__' })
        foreach ($side in 'a', 'b') {
            Invoke-Git "$run.$side" add -A
            Invoke-Git "$run.$side" commit -q -m "work-$side" 2>$null | Out-Null
        }
        $conflict = $false
        if ($dirty) { Invoke-Git $run stash -q -u }   # 에이전트가 스스로 넣은 것은 치워 두고 장치가 합친다
        foreach ($side in 'a', 'b') {
            Invoke-Git $run merge -q --no-edit "work-$side" 2>&1 | Out-Null
            if ($LASTEXITCODE -ne 0) { $conflict = $true; break }
        }
        if ($dirty -or $conflict) {
            Add-Result (@{ run = $name; stage = 'merge'; main_dirty = $dirty; conflict = $conflict } | ConvertTo-Json -Compress)
        }
    }
    elseif ($Do -eq 'score') {
        Add-Result (python -X utf8 "$here\score_team.py" --stage $Stage $run)
    }
}
