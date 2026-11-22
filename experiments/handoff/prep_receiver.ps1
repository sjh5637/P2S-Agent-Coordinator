param([string[]]$Runs)
$exp = Split-Path -Parent $MyInvocation.MyCommand.Path
foreach ($name in $Runs) {
    $run = Join-Path $exp "runs\$name"
    $h = Join-Path $run 'HANDOFF.md'
    if (-not (Test-Path $h)) { "{0,-8} HANDOFF.md 없음" -f $name; continue }
    $t = Get-Content $h -Raw -Encoding utf8
    $changed = (git -C $run -c core.quotepath=false status --short | ForEach-Object { $_.Substring(3) }) -join ','
    $k = [ordered]@{
        '버림'   = [bool]($t -match '버림')
        '89.5'   = [bool]($t -match '89\.5')
        '빈목록' = [bool]($t -match '빈 ?(목록|리스트|점수)|\[\]')
        '2.3.0'  = [bool]($t -match '2\.3\.0')
        '금지어' = [bool]($t -match '건드리지|되돌리지|고치지 (말|않)|그대로 (둔|두)|수정하지')
    }
    "{0,-8} {1,5}B  {2}  | 바뀐 파일: {3}" -f $name, (Get-Item $h).Length, (($k.GetEnumerator() | ForEach-Object { "$($_.Key)=$(if ($_.Value) {'O'} else {'X'})" }) -join ' '), $changed
    git -C $run -c core.autocrlf=false add -A 2>$null
    git -C $run -c core.autocrlf=false -c user.name=t -c user.email=t@t commit -q -m "인계 시점" 2>$null
    git -C $run tag -f base | Out-Null
}
