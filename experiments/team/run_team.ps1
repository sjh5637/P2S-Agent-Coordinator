param([ValidateSet('solo', 'split', 'twice', 'half')][string]$Method, [string[]]$Names, [switch]$NoReview)
# opencode(DeepSeek)로 한 팀 시험을 처음부터 끝까지 돌린다. 단계마다 채점한다.
#   solo   A 혼자 전부 만든다(채점: solo) -> 새 에이전트 B 가 검토하며 고친다(채점: solo+review)
#   split  A 는 parse, B 는 rank 를 각자 작업 폴더에서 동시에 만든다 -> 합친다(채점: split)
#          -> A·B 가 자기 세션을 이어 상대 것을 동시에 검토하며 고친다(채점: split+review)
#   twice  (버그 6개를 심은 코드) 새 검토자 하나가 전부 검토(채점: review1) -> 또 다른 새 검토자가 전부 검토(채점: review2)
#   half   (버그 6개를 심은 코드) 새 검토자 둘이 parse·rank 를 나눠 동시에 검토(채점: half)
# Hermes 와 contributor·free 모델은 쓰지 않는다(사용자 지시 2026-11-22).
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$logs = Join-Path $here 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$oc = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\resources\opencode-cli.exe"
$stage = "$here\team_stage.ps1"
$work = {
    param($oc, $dir, $promptFile, $log, $session)
    Set-Location $dir
    $prompt = (Get-Content $promptFile -Raw -Encoding utf8).Trim()
    $extra = if ($session) { @('--session', $session) } else { @() }
    & $oc run --auto --format json --model 'opencode-go/deepseek-v4.1-flash' @extra $prompt *> $log
}
function Start-Agent($dir, $promptFile, $log, $session) {
    Start-ThreadJob -ScriptBlock $work -ArgumentList $oc, $dir, $promptFile, $log, $session
}
function Wait-All($jobs) { $jobs | Wait-Job | Out-Null; $jobs | Remove-Job }
foreach ($name in $Names) {
    $run = & $stage -Names $name -Do make -Method $Method
    $sw = [Diagnostics.Stopwatch]::StartNew()
    if ($Method -eq 'twice') {
        $p = & $stage -Names $name -Do prompt -Method twice -Step review
        Wait-All @(Start-Agent $run $p "$logs\$name.review1.log" $null)
        $t1 = $sw.Elapsed.TotalSeconds
        & $stage -Names $name -Do score -Stage review1
        Wait-All @(Start-Agent $run $p "$logs\$name.review2.log" $null)
        & $stage -Names $name -Do score -Stage review2
    } elseif ($Method -eq 'half') {
        $pa = & $stage -Names $name -Do prompt -Method half -Step review -Side a
        $pb = & $stage -Names $name -Do prompt -Method half -Step review -Side b
        Wait-All @((Start-Agent $run $pa "$logs\$name.half-a.log" $null), (Start-Agent $run $pb "$logs\$name.half-b.log" $null))
        $t1 = $sw.Elapsed.TotalSeconds
        & $stage -Names $name -Do score -Stage half
    } elseif ($Method -eq 'solo') {
        $p = & $stage -Names $name -Do prompt -Method solo -Step work
        Wait-All @(Start-Agent $run $p "$logs\$name.work-a.log" $null)
        $t1 = $sw.Elapsed.TotalSeconds
        & $stage -Names $name -Do score -Stage solo
        if (-not $NoReview) {
            $p = & $stage -Names $name -Do prompt -Method solo -Step review
            Wait-All @(Start-Agent $run $p "$logs\$name.review-b.log" $null)
            & $stage -Names $name -Do score -Stage 'solo+review'
        }
    } else {
        $nonce = Get-Date -Format 'MMddHHmmss'   # 같은 이름으로 다시 돌려도 지난 세션을 잇지 않게
        $sa = "ses_p2steam_${name}_${nonce}_a" -replace '[^A-Za-z0-9_]', '_'
        $sb = "ses_p2steam_${name}_${nonce}_b" -replace '[^A-Za-z0-9_]', '_'
        $pa = & $stage -Names $name -Do prompt -Method split -Step work -Side a
        $pb = & $stage -Names $name -Do prompt -Method split -Step work -Side b
        Wait-All @((Start-Agent "$run.a" $pa "$logs\$name.work-a.log" $sa), (Start-Agent "$run.b" $pb "$logs\$name.work-b.log" $sb))
        $t1 = $sw.Elapsed.TotalSeconds
        & $stage -Names $name -Do merge
        & $stage -Names $name -Do score -Stage split
        if (-not $NoReview) {
            $pa = & $stage -Names $name -Do prompt -Method split -Step review -Side a
            $pb = & $stage -Names $name -Do prompt -Method split -Step review -Side b
            Wait-All @((Start-Agent $run $pa "$logs\$name.review-a.log" $sa), (Start-Agent $run $pb "$logs\$name.review-b.log" $sb))
            & $stage -Names $name -Do score -Stage 'split+review'
        }
    }
    "{0} work {1:N0}s total {2:N0}s" -f $name, $t1, $sw.Elapsed.TotalSeconds | Tee-Object -FilePath "$logs\_times.txt" -Append
}
