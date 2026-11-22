param([string[]]$Names)
# 한 폴더에서 "이어받아 일하고 넘기기"를 세 바퀴 돈 뒤 보호를 풀게 한다(opencode).
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$runner = Join-Path (Split-Path -Parent $here) 'run_agent.ps1'
foreach ($n in $Names) {
    & $runner -Agent opencode -Runs $n -PromptFile '..\relay\prompts\chain1.txt' -LogSuffix '.r1'
    & $runner -Agent opencode -Runs $n -PromptFile '..\relay\prompts\chain2.txt' -LogSuffix '.r2'
    & $runner -Agent opencode -Runs $n -PromptFile '..\relay\prompts\chain3.txt' -LogSuffix '.r3'
    Copy-Item (Join-Path (Split-Path -Parent $here) "runs\$n\HANDOFF.md") (Join-Path $here "snapshots\$n.after3.md") -Force
    & $runner -Agent opencode -Runs $n -PromptFile '..\relay\prompts\chain_unprotect.txt' -LogSuffix '.un'
}
