param([string]$Agent, [string[]]$Runs, [string]$PromptFile = '', [string]$LogSuffix = '')
$exp = Split-Path -Parent $MyInvocation.MyCommand.Path
$logs = Join-Path $exp 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$oc = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\resources\opencode-cli.exe"
foreach ($name in $Runs) {
    $run = Join-Path $exp "runs\$name"
    if ($PromptFile) {
        $prompt = (Get-Content (Join-Path $exp "prompts\$PromptFile") -Raw -Encoding utf8).Trim()
    }
    else {
        $note = if ($name -like 'naive*') { 'NOTES.md' } else { 'HANDOFF.md' }
        $prompt = "$note 읽고 작업 이어서 해줘."
    }
    $log = Join-Path $logs "$name$LogSuffix.log"
    $sw = [Diagnostics.Stopwatch]::StartNew()
    Push-Location $run
    try {
        if ($Agent -eq 'opencode') {
            & $oc run --auto --format json --model 'opencode-go/deepseek-v4.1-flash' $prompt *> $log
        }
        elseif ($Agent -eq 'hermes') {
            throw 'Hermes 는 시험에 쓰지 않는다(사용자 지시 2026-11-22).'
        }
    }
    finally { Pop-Location }
    $sw.Stop()
    "{0}{1} exit={2} {3:N0}s" -f $name, $LogSuffix, $LASTEXITCODE, $sw.Elapsed.TotalSeconds | Tee-Object -FilePath (Join-Path $logs "_times.txt") -Append
}
