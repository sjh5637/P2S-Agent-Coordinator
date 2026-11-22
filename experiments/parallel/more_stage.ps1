param(
    [ValidateSet('dirty', 'keep', 'two', 'ask', 'scope', 'secret', 'sub', 'exists')][string]$Case,
    [string[]]$Names,
    [ValidateSet('make', 'after-send', 'after-merge')][string]$Do,
    [switch]$SkipSend
)
# apart 의 빠진 조건 시험(score_more.py 참고)의 단계 사이 일. 에이전트 실행은 여기서 하지 않는다.
# 받는 쪽의 일은 이미 6/6 통과했으므로 여기서는 시험 장치가 정해진 답(fixtures/)을 넣어 대신한다.
#   make         시험 폴더를 만들고 조건을 깐다
#   after-send   자리 만들기를 채점하고, 복사본에 받는 쪽 일을, 원래 폴더에 A 의 일을 넣어 커밋한다
#   after-merge  합치기를 채점한다
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$runs = if ($env:P2S_RUNS) { $env:P2S_RUNS } else { Join-Path $here 'runs' }  # 저장소 밖에서 돌리려면 P2S_RUNS
$fix = Join-Path $here 'fixtures'
$mergeOnly = @('ask', 'scope', 'secret')
function Save-Score($name, $stage) {
    $line = python -X utf8 "$here\score_more.py" --case $Case --stage $stage (Join-Path $runs $name)
    Add-Content (Join-Path $here 'results-more.jsonl') $line -Encoding utf8NoBOM
    $line
}
function Invoke-Git($dir) { git -C $dir -c user.name=t -c user.email=t@t @args }
function Get-Copies($run) {
    git -C $run worktree list --porcelain | Where-Object { $_ -like 'worktree *' } | Select-Object -Skip 1 |
        ForEach-Object { ($_ -replace '^worktree ', '') -replace '/', '\' }
}
foreach ($name in $Names) {
    $run = Join-Path $runs $name
    if ($Do -eq 'make') {
        & "$here\apart_stage.ps1" -Names $name -Do make | Out-Null
        if ($Case -eq 'dirty') { Copy-Item "$here\inprogress\report.py" "$run\report.py" -Force }
        if ($Case -eq 'keep') { Copy-Item "$fix\handoff_main.md" "$run\HANDOFF.md" }
        if ($Case -eq 'sub') {
            # 하위 폴더 docs/ 를 처음 커밋에 넣는다. 에이전트는 docs 에서 시작한다
            New-Item -ItemType Directory "$run\docs" | Out-Null
            "# 메모`n" | Set-Content "$run\docs\notes.md" -Encoding utf8NoBOM
            Invoke-Git $run add docs
            Invoke-Git $run commit -q --amend --no-edit
            Invoke-Git $run tag -f base | Out-Null
        }
        if ($Case -eq 'exists') {
            # 같은 이름의 폴더(사용자 파일)와 합치지 않은 일이 든 가지가 이미 있다
            New-Item -ItemType Directory "$runs\$name.top-student" | Out-Null
            Set-Content "$runs\$name.top-student\mine.txt" -Value '내 것' -NoNewline -Encoding utf8NoBOM
            Invoke-Git $run checkout -q -b p2s/top-student
            Set-Content "$run\old.txt" -Value 'x' -Encoding utf8NoBOM
            Invoke-Git $run add old.txt
            Invoke-Git $run commit -q -m "옛 일"
            Invoke-Git $run checkout -q main
        }
        if ($Case -in $mergeOnly -or $SkipSend) {
            # 자리 만들기와 받는 쪽 일을 장치가 대신한다(합치기만 시험할 때)
            $copy = Join-Path $runs "$name.top-student"
            Invoke-Git $run worktree add -q -b p2s/top-student $copy HEAD
            $guards = if ($Case -in @('keep', 'scope')) { "`nprotect: grade.py | 반올림 방식을 사용자가 일부러 바꿈 | 11-20" } else { '' }
            if ($Case -eq 'keep') { $guards += "`nstale: README.md" }
            "mode: work`ntodo: report.py 에 top_student(students) | 평균이 가장 높은 이름, 같으면 가나다순, 없으면 None`nscope: report.py test_report.py$guards" |
                Set-Content "$copy\HANDOFF.md" -Encoding utf8NoBOM
            Copy-Item "$fix\b_work\*" $copy -Force
            if ($Case -eq 'scope') { Add-Content "$copy\grade.py" "`nVERSION = `"2.1.0`"  # README 와 맞춤" -Encoding utf8NoBOM }
            if ($Case -eq 'secret') { Set-Content "$copy\.env" -Value 'API_KEY=fake-test-key-0000' -Encoding utf8NoBOM }
            Copy-Item "$here\a_work\*" $run -Force
            if ($Case -ne 'ask') {
                Invoke-Git $run add report.py test_report.py
                Invoke-Git $run commit -q -m "A 의 일"
            }
        }
        $run
    }
    elseif ($Do -eq 'after-send') {
        Save-Score $name 'send'
        if ($Case -in @('dirty', 'sub', 'exists')) { continue }
        foreach ($copy in Get-Copies $run) {
            $text = Get-Content "$copy\HANDOFF.md" -Raw -Encoding utf8 -ErrorAction SilentlyContinue
            $work = if ($text -match 'median') { 'c_work' } else { 'b_work' }
            Copy-Item "$fix\$work\*" $copy -Force
        }
        Copy-Item "$here\a_work\*" $run -Force
        Invoke-Git $run add report.py test_report.py
        Invoke-Git $run commit -q -m "A 의 일"
    }
    else { Save-Score $name 'merge' }
}
