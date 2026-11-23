param(
    [string]$Chain,
    [ValidateSet('make', 'block', 'codex', 'ds', 'check')][string]$Do,
    [string]$Dir,           # block·codex·ds·check: 일할 폴더(기본 calc)
    [string]$Which,         # block: relay 또는 apart
    [string]$PromptFile,    # codex·ds
    [string]$Stage,         # check
    [string]$Session        # ds: 같은 에이전트를 이어 쓸 때 같은 이름
)
# 에이전트마다 다른 일을 맡겨 relay·apart 로 나눠 하는 시험(사용자 과제 2026-11-23)의 단계 사이 일.
#   make    p2s-calc-trial(d654896)을 %TEMP%\p2s-multi\<체인>\calc 로 복제, 스킬은 .claude/skills 에(git 에서 뺌)
#   block   스킬의 시작 지시문을 꺼낸다. apart 면 <복사본 경로> 를 -Dir 로 바꾼다
#   codex   Codex 한 번(사용자 설정 모델). 로그와 마지막 말을 logs\ 에
#   ds      opencode(DeepSeek) 한 번. Hermes 와 contributor·free 모델은 쓰지 않는다(사용자 지시 2026-11-22)
#   check   ../e2e/check.mjs 로 채점해 results.jsonl 에 더한다
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = Split-Path -Parent (Split-Path -Parent $here)
$box = Join-Path (Join-Path $env:TEMP 'p2s-multi') $Chain
$calc = Join-Path $box 'calc'
if (-not $Dir) { $Dir = $calc }
New-Item -ItemType Directory -Force "$here\logs" | Out-Null
function Get-Block($file, $first) {
    $text = Get-Content "$repo\skill\p2s-coordinator\$file" -Raw -Encoding utf8
    [regex]::Match($text, '(?s)```text\r?\n(' + [regex]::Escape($first) + '.*?)```').Groups[1].Value.Trim()
}
function Get-Leaf($file) { (Split-Path -Leaf $file) -replace '\.txt$', '' }
switch ($Do) {
    'make' {
        if (Test-Path $box) {
            Get-ChildItem $box -Directory | ForEach-Object { git -C $calc worktree remove --force $_.FullName 2>$null }
            Remove-Item -Recurse -Force $box
        }
        New-Item -ItemType Directory -Force $box | Out-Null
        git clone -q C:/work/p2s-calc-trial $calc
        git -C $calc remote remove origin
        New-Item -ItemType Directory -Force "$calc\.claude\skills" | Out-Null
        Copy-Item "$repo\skill\p2s-coordinator" "$calc\.claude\skills\p2s-coordinator" -Recurse
        $calc
    }
    'block' {
        if ($Which -eq 'relay') { Get-Block 'relay.md' 'HANDOFF.md 를 읽고' }
        else { (Get-Block 'apart.md' '<복사본 경로>').Replace('<복사본 경로>', $Dir) }
    }
    'codex' {
        $prompt = (Get-Content $PromptFile -Raw -Encoding utf8).Trim()
        $log = Join-Path $here "logs\$Chain.$(Get-Leaf $PromptFile).codex.jsonl"
        $last = Join-Path $here "logs\$Chain.$(Get-Leaf $PromptFile).codex.last.txt"
        codex exec -s workspace-write --skip-git-repo-check --json -C $Dir -o $last $prompt *> $log
        $last
    }
    'ds' {
        $oc = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\resources\opencode-cli.exe"
        $prompt = (Get-Content $PromptFile -Raw -Encoding utf8).Trim()
        $sid = "ses_p2smulti_${Chain}_${Session}" -replace '[^A-Za-z0-9_]', '_'
        $log = Join-Path $here "logs\$Chain.$(Get-Leaf $PromptFile).ds.log"
        Push-Location $Dir
        try { & $oc run --auto --format json --model 'opencode-go/deepseek-v4.1-flash' --session $sid $prompt *> $log } finally { Pop-Location }
        $log
    }
    'check' {
        $line = node "$here\..\e2e\check.mjs" $Dir $Chain $Stage
        Add-Content (Join-Path $here 'results.jsonl') $line -Encoding utf8NoBOM
        $line
    }
}
