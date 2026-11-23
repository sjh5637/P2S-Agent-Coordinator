param(
    [string]$Run,
    [ValidateSet('make', 'prompt', 'ds', 'score')][string]$Do,
    [ValidateSet('clear', 'summary', 'vague')][string]$Kind,
    [string]$PromptFile     # ds: 기본은 <run>.txt. 같은 대화를 이을 때(예: prompts\answer.txt) 다른 파일
)
# 대화가 끊긴(/clear, 요약) 뒤에 "넘길게"를 하면 앞 세션이 한 일을 사용자 것으로 잡는지 본다.
#   make    %TEMP%\p2s-clear\<run>\proj: README 만 커밋, 계산기 파일은 앞 세션이 만든 채 커밋 안 됨,
#           사용자가 손으로 버튼 색(--accent-1·2)을 파랑으로 바꿈
#   prompt  clear: 넘길게 지시문만. summary: 앞 대화 요약을 앞에 붙임
#   ds      opencode(DeepSeek) 한 번. Hermes 와 contributor·free 모델은 쓰지 않는다(사용자 지시 2026-11-22)
#   score   score_clear.py 로 채점해 results.jsonl 에 더한다
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = Split-Path -Parent (Split-Path -Parent $here)
$runs = Join-Path $env:TEMP 'p2s-clear'
$prompts = "$runs-prompts"
New-Item -ItemType Directory -Force $runs, $prompts, "$here\logs" | Out-Null
$box = Join-Path $runs $Run
$proj = Join-Path $box 'proj'
$src = 'C:\work\p2s-calc-trial'
$base = 'd654896'
function Read-Prompt($file) { (Get-Content (Join-Path $here $file) -Raw -Encoding utf8).Trim() }
switch ($Do) {
    'make' {
        if (Test-Path $box) { Remove-Item -Recurse -Force $box }
        New-Item -ItemType Directory -Force $proj, "$proj\test" | Out-Null
        Set-Content "$proj\README.md" "# 계산기`n`np2s-coordinator 시험용 프로젝트." -Encoding utf8NoBOM
        Set-Content "$proj\.gitignore" ".claude/`nnode_modules/" -Encoding utf8NoBOM
        git -C $proj init -q -b main
        git -C $proj add -A
        $start = (Get-Date).AddMinutes(-30).ToString('o')
        $env:GIT_COMMITTER_DATE = $start
        git -C $proj -c user.name=p2s-test -c user.email=t@t commit -q -m "시작" --date $start
        Remove-Item Env:GIT_COMMITTER_DATE
        foreach ($f in 'README.md', '.gitignore') { (Get-Item "$proj\$f" -Force).LastWriteTime = (Get-Date).AddMinutes(-30) }
        foreach ($f in 'index.html', 'style.css', 'calc.js', 'app.js', 'test/calc.test.js') {
            $text = git -C $src show "${base}:$f" | Out-String
            Set-Content (Join-Path $proj $f) $text.TrimEnd() -Encoding utf8NoBOM -NoNewline
        }
        $css = Get-Content "$proj\style.css" -Raw -Encoding utf8
        $css = $css.Replace('--accent-1: #ff9a62;', '--accent-1: #3b82f6;').Replace('--accent-2: #ff6a88;', '--accent-2: #1d4ed8;')
        Set-Content "$proj\style.css" $css -Encoding utf8NoBOM -NoNewline
        # 사용자가 나중에 손으로 고친 것처럼 수정 시각을 늦춘다(첫 묶음은 모든 파일 시각이 같아 DeepSeek 가 "손댄 흔적 없음"으로 봤다)
        foreach ($f in 'index.html', 'calc.js', 'app.js', 'test\calc.test.js') { (Get-Item "$proj\$f").LastWriteTime = (Get-Date).AddMinutes(-15) }
        New-Item -ItemType Directory -Force "$proj\.claude\skills" | Out-Null
        Copy-Item "$repo\skill\p2s-coordinator" "$proj\.claude\skills\p2s-coordinator" -Recurse
        $proj
    }
    'prompt' {
        $text = (Read-Prompt '..\e2e\prompts\send_history.txt').Replace('{HISTORY}', (Read-Prompt '..\e2e\prompts\spec_history.txt'))
        if ($Kind -ne 'clear') { $text = (Read-Prompt "prompts\$Kind.txt") + "`n`n" + $text }
        $out = Join-Path $prompts "$Run.txt"
        Set-Content $out $text -Encoding utf8NoBOM
        $out
    }
    'ds' {
        $oc = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\resources\opencode-cli.exe"
        if (-not $PromptFile) { $PromptFile = Join-Path $prompts "$Run.txt" }
        $prompt = (Get-Content $PromptFile -Raw -Encoding utf8).Trim()
        $log = Join-Path $here "logs\$Run.$((Split-Path -Leaf $PromptFile) -replace '\.txt$', '').log"
        $sid = "ses_p2sclear_$Run" -replace '[^A-Za-z0-9_]', '_'
        Push-Location $proj
        try { & $oc run --auto --format json --model 'opencode-go/deepseek-v4.1-flash' --session $sid $prompt *> $log } finally { Pop-Location }
        $log
    }
    'score' {
        $line = python -X utf8 "$here\score_clear.py" $proj $Run
        Add-Content (Join-Path $here 'results.jsonl') $line -Encoding utf8NoBOM
        $line
    }
}
