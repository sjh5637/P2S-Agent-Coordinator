# 시험 폴더(runs/)를 채점해 results.jsonl 을 만든다. RESULTS.md 의 숫자는 이 파일에서 센다.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$map = @{ dj = 'disjoint'; ov = 'overlap'; ip = 'inprogress' }
$out = foreach ($d in Get-ChildItem (Join-Path $here 'runs') -Directory | Where-Object { $_.Name -match '^(dj|ov|ip)[nrw]-[cd]\d+$' } | Sort-Object Name) {
    python -X utf8 "$here\score_pair.py" --scenario $map[$d.Name.Substring(0, 2)] $d.FullName
}
$out | Set-Content (Join-Path $here 'results.jsonl') -Encoding utf8NoBOM
"results.jsonl: {0}줄" -f @($out).Count
