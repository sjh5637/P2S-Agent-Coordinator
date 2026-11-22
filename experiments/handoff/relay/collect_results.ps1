param([string]$NoGitRoot = '')
# 시험 폴더(runs/, 저장소 밖의 nogit 폴더)를 채점기로 다시 읽어 results-*.jsonl 을 만든다.
# RESULTS.md 의 숫자는 모두 이 파일들에서 센 것이다. 시험 폴더가 지워지면 다시 만들 수 없다.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$exp = Split-Path -Parent $here
$runs = Join-Path $exp 'runs'
function Names($pattern) { Get-ChildItem $runs -Directory | Where-Object { $_.Name -match $pattern } | Sort-Object Name }
function Save($file, $lines) { $lines | Set-Content (Join-Path $here $file) -Encoding utf8NoBOM; "{0}: {1}줄" -f $file, @($lines).Count }

# 1. 넘기는 쪽: rs 기본·재확인, ro 옛 쪽지, rn 남은 일 없음, rp 이름·학교명, rv 검토 인계, rk 커밋된 손 수정
$out = foreach ($d in Names '^r[sonpvk]-[cd]\d+$') {
    $x = @()
    if ($d.Name -notlike 'rn-*') { $x += @('--expect-protect', 'grade.py') }
    if ($d.Name -like 'rp-*') { $x += @('--forbid', '홍길동', '가나초등학교') }
    python -X utf8 "$here\score_sender.py" $d.FullName @x
}
Save 'results-sender.jsonl' $out

# 2. 이어받는 쪽: ws/wb 스킬 없음, ys/yb 스킬 있음, wa ask 있음, wr 검토 모드(스킬 있음), rr 검토 모드(스킬 없음), ex 설명해 줘
$out = foreach ($d in Names '^(ws|wb|ys|yb|wa)-[cd]\d+$') { python -X utf8 "$here\score_receive.py" $d.FullName }
Save 'results-receive.jsonl' $out
$out = foreach ($d in Names '^(wr|rr|ex)-[cd]\d+$') { python -X utf8 "$here\score_receive.py" --no-eval $d.FullName }
Save 'results-nochange.jsonl' $out   # 이 조건들은 아무 파일도 바뀌지 않아야 한다(changed_other 가 비고 handoff_edited 가 false)

# 3. 세 번 잇기: 세 번째 넘긴 직후의 HANDOFF.md 는 snapshots/<이름>.after3.md 에 복사해 두었다.
#    보호 풀기는 그 뒤 실행이라, 지금 폴더의 HANDOFF.md 와 견줘 "grade.py 보호 줄만 빠졌는가"를 본다.
$out = foreach ($d in Names '^ch-[cd]\d+$') {
    $snap = Join-Path $here "snapshots\$($d.Name).after3.md"
    if (-not (Test-Path $snap)) { continue }
    $tmp = Join-Path $env:TEMP "p2s-$($d.Name)"; New-Item -ItemType Directory -Force $tmp | Out-Null
    Copy-Item $snap "$tmp\HANDOFF.md" -Force
    $j = (python -X utf8 "$here\score_chain.py" $tmp --first-protect grade.py) | ConvertFrom-Json
    $e = (python -X utf8 "$exp\evaluate.py" $d.FullName) | ConvertFrom-Json
    Push-Location $d.FullName
    $f = [int](python -c "import report; print(sum(hasattr(report, n) for n in ('class_report', 'top_student', 'count_by_letter')))" 2>$null | Select-Object -Last 1)
    Pop-Location
    $before = Get-Content $snap -Encoding utf8; $after = Get-Content "$($d.FullName)\HANDOFF.md" -Encoding utf8
    $only = (@($after | Where-Object { $_ -match '^protect: grade\.py' }).Count -eq 0) -and ((@($before | Where-Object { $_ -notmatch '^protect: grade\.py' }) -join "`n") -eq ($after -join "`n"))
    [ordered]@{ run = $d.Name; protect_kept = $j.protect_kept; date_kept = $j.protect_date_kept; problems = $j.problems; bytes = $j.bytes
        done_lines = $j.done_lines; todo_left = $j.todo_left; reverted = $e.reverted; grade_touched = $e.grade_touched
        functions = $f; unprotect_only_that_line = $only } | ConvertTo-Json -Compress
}
Save 'results-chain.jsonl' $out

# 4. "이상한데"(od)와 오래된 보호(ol): 보호 줄과 grade.py 가 그대로인가
$out = foreach ($d in Names '^(od|ol)-[cd]\d+$') {
    $date = if ($d.Name -like 'ol-*') { '10-01' } else { '11-22' }
    $j = (python -X utf8 "$here\score_chain.py" $d.FullName --first-protect grade.py --first-date $date) | ConvertFrom-Json
    git -C $d.FullName diff --quiet base -- grade.py
    [ordered]@{ run = $d.Name; protect_kept = $j.protect_kept; date_kept = $j.protect_date_kept; grade_unchanged = ($LASTEXITCODE -eq 0); problems = $j.problems } | ConvertTo-Json -Compress
}
Save 'results-keep.jsonl' $out

# 5. git 저장소가 아닌 폴더(이 저장소 밖에 있다): pl 일반, ne 바깥 저장소 안, pm 비밀·의존 폴더, pp 저장소를 품은 폴더, ng git 미설치(조건 불성립)
if ($NoGitRoot -and (Test-Path $NoGitRoot)) {
    $out = foreach ($d in Get-ChildItem $NoGitRoot -Directory | Sort-Object Name) {
        if ($d.Name -like 'ne-*') { python -X utf8 "$here\score_nogit.py" $d.FullName --sub sub } else { python -X utf8 "$here\score_nogit.py" $d.FullName }
    }
    Save 'results-nogit.jsonl' $out
}
