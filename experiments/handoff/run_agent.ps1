param(
    [string]$Agent,
    [string[]]$Runs,
    [string]$PromptFile = '',
    [string]$LogSuffix = '',
    [string]$Root = '',      # 시험 폴더들이 있는 곳. 비우면 이 폴더의 runs
    [string]$Sub = '',       # 시험 폴더 안의 하위 폴더에서 실행할 때
    [switch]$NoGit           # PATH 에서 git 을 뺀 채로 실행
)
$exp = Split-Path -Parent $MyInvocation.MyCommand.Path
$logs = Join-Path $exp 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$oc = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\resources\opencode-cli.exe"
if (-not $Root) { $Root = Join-Path $exp 'runs' }
foreach ($name in $Runs) {
    $run = Join-Path $Root $name
    if ($Sub) { $run = Join-Path $run $Sub }
    if ($PromptFile) {
        $prompt = (Get-Content (Join-Path $exp "prompts\$PromptFile") -Raw -Encoding utf8).Trim()
    }
    else {
        $note = if ($name -like 'naive*') { 'NOTES.md' } else { 'HANDOFF.md' }
        $prompt = "$note 읽고 작업 이어서 해줘."
    }
    $log = Join-Path $logs "$name$LogSuffix.log"
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $oldPath = $env:PATH
    if ($NoGit) { $env:PATH = (($env:PATH -split ';') | Where-Object { $_ -and ($_ -notmatch '\\Git\\|\\git\\|mingw') }) -join ';' }
    Push-Location $run
    try {
        if ($Agent -eq 'opencode') {
            & $oc run --auto --format json --model 'opencode-go/deepseek-v4.1-flash' $prompt *> $log
        }
        elseif ($Agent -eq 'hermes') {
            throw 'Hermes 는 시험에 쓰지 않는다(사용자 지시 2026-11-22).'
        }
    }
    finally { Pop-Location; $env:PATH = $oldPath }
    $sw.Stop()
    "{0}{1} exit={2} {3:N0}s" -f $name, $LogSuffix, $LASTEXITCODE, $sw.Elapsed.TotalSeconds | Tee-Object -FilePath (Join-Path $logs "_times.txt") -Append
}
