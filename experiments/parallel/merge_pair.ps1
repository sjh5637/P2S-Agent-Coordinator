param([string[]]$Names)
# 작업 폴더를 따로 준 시험(worktree)을 합친다. 각 작업 폴더의 변경을 커밋하고 main 에 차례로 합친다.
# 충돌이 나면 그대로 멈추고 merge.txt 에 적는다(사람이나 에이전트가 풀어야 하는 상태).
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
foreach ($name in $Names) {
    $run = Join-Path $here "runs\$name"
    $note = @()
    foreach ($side in 'a', 'b') {
        $wt = "$run.$side"
        $g = @('-C', $wt, '-c', 'core.autocrlf=false', '-c', 'user.name=t', '-c', 'user.email=t@t')
        git @g add -A
        git @g commit -q -m "work-$side" 2>$null | Out-Null
        $note += "work-$side commits=" + (git -C $wt rev-list --count "base..work-$side")
    }
    $g = @('-C', $run, '-c', 'core.autocrlf=false', '-c', 'user.name=t', '-c', 'user.email=t@t')
    $conflict = $false
    foreach ($side in 'a', 'b') {
        if ($conflict) { break }
        git @g merge -q --no-edit "work-$side" 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { $conflict = $true; $note += "conflict at work-${side}: " +((git -C $run diff --name-only --diff-filter=U) -join ' ') }
    }
    $note += "conflict=$conflict"
    $note | Set-Content (Join-Path $run 'merge.txt') -Encoding utf8NoBOM
    "{0}: {1}" -f $name, ($note -join ' | ')
}
