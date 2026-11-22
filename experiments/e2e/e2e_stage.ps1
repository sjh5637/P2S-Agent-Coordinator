param(
    [string]$Chain,
    [ValidateSet('make', 'prompt', 'worker', 'check', 'ds')][string]$Do,
    [string]$Step,          # prompt: build send_history receive send_theme send_div send_apart main_size merge
    [string]$Stage,         # check: 단계 이름
    [string]$Dir,           # check·ds: 기본은 proj
    [string]$PromptFile,    # ds
    [string]$Session        # ds: 같은 에이전트를 이어 쓸 때 같은 이름
)
# 계산기를 빈 폴더에서 처음부터, 에이전트를 바꿔 가며 relay·apart 로 만드는 시험의 단계 사이 일.
#   make    %TEMP%\p2s-e2e\<체인>\proj 에 README 하나로 첫 커밋, 스킬은 .claude/skills 에(git 에서 뺌)
#   prompt  지시문을 %TEMP%\p2s-e2e-prompts\<체인>.<step>.txt 로. receive 는 relay.md 의 시작 지시문 그대로
#   worker  apart 복사본을 찾아 apart.md 의 시작 지시문으로 <체인>.worker.txt 를 쓰고 경로 두 줄(지시문, 복사본)을 낸다
#   check   check.mjs 로 채점해 results.jsonl 에 더한다
#   ds      opencode(DeepSeek) 한 번 실행. Hermes 와 contributor·free 모델은 쓰지 않는다(사용자 지시 2026-11-22)
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = Split-Path -Parent (Split-Path -Parent $here)
$runs = Join-Path $env:TEMP 'p2s-e2e'
$prompts = "$runs-prompts"
New-Item -ItemType Directory -Force $runs, $prompts, "$here\logs" | Out-Null
$box = Join-Path $runs $Chain
$run = Join-Path $box 'proj'
if (-not $Dir) { $Dir = $run }
function Read-Prompt($file) { (Get-Content (Join-Path $here "prompts\$file") -Raw -Encoding utf8).Trim() }
function Get-Block($file, $first) {
    $text = Get-Content "$repo\skill\p2s-coordinator\$file" -Raw -Encoding utf8
    [regex]::Match($text, '(?s)```text\r?\n(' + [regex]::Escape($first) + '.*?)```').Groups[1].Value.Trim()
}
switch ($Do) {
    'make' {
        if (Test-Path $box) { Remove-Item -Recurse -Force $box }
        New-Item -ItemType Directory -Force $run | Out-Null
        Set-Content "$run\README.md" "# 계산기`n`np2s-coordinator 시험용 프로젝트." -Encoding utf8NoBOM
        Set-Content "$run\.gitignore" ".claude/`nnode_modules/" -Encoding utf8NoBOM
        git -C $run init -q -b main
        git -C $run add -A
        git -C $run -c user.name=p2s-test -c user.email=t@t commit -q -m "시작"
        New-Item -ItemType Directory -Force "$run\.claude\skills" | Out-Null
        Copy-Item "$repo\skill\p2s-coordinator" "$run\.claude\skills\p2s-coordinator" -Recurse
        $run
    }
    'prompt' {
        $text = if ($Step -eq 'receive') { Get-Block 'relay.md' 'HANDOFF.md 를 읽고' } else { Read-Prompt "$Step.txt" }
        foreach ($k in 'HISTORY', 'THEME', 'HELP', 'SIZE') { $text = $text.Replace("{$k}", (Read-Prompt "spec_$($k.ToLower()).txt")) }
        $out = Join-Path $prompts "$Chain.$Step.txt"
        Set-Content $out $text -Encoding utf8NoBOM
        $out
    }
    'worker' {
        $copy = git -C $run worktree list --porcelain | Where-Object { $_ -like 'worktree *' } | Select-Object -Skip 1 -First 1
        if (-not $copy) { return }
        $path = ($copy -replace '^worktree ', '') -replace '/', '\'
        $out = Join-Path $prompts "$Chain.worker.txt"
        (Get-Block 'apart.md' '<복사본 경로>').Replace('<복사본 경로>', $path) | Set-Content $out -Encoding utf8NoBOM
        $out
        $path
    }
    'check' {
        $line = node "$here\check.mjs" $Dir $Chain $Stage
        Add-Content (Join-Path $here 'results.jsonl') $line -Encoding utf8NoBOM
        $line
    }
    'ds' {
        $oc = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\resources\opencode-cli.exe"
        $prompt = (Get-Content $PromptFile -Raw -Encoding utf8).Trim()
        $sid = "ses_p2se2e_${Chain}_${Session}" -replace '[^A-Za-z0-9_]', '_'
        $log = Join-Path $here "logs\$Chain.$((Split-Path -Leaf $PromptFile) -replace '^[^.]+\.', '' -replace '\.txt$', '').log"
        Push-Location $Dir
        try { & $oc run --auto --format json --model 'opencode-go/deepseek-v4.1-flash' --session $sid $prompt *> $log } finally { Pop-Location }
        $log
    }
}
