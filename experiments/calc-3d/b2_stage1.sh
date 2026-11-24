#!/bin/bash
# B2 1단계: look(GLM, 도중에 사람이 제목을 바꿈) / art(Codex) / func(DeepSeek, 도중에 강제로 끊음) / sound(Qwen)
cd "$(dirname "$0")" && source lib.sh
B=$ROOT3D/b2
block() { python -X utf8 - "$1" <<'EOF'
import sys, pathlib
t = pathlib.Path("C:/work/p2s-calc-3d/b2/calc3d/.agents/skills/p2s-coordinator/apart.md").read_text(encoding="utf-8")
b = t.split("```text\n")[1].split("```")[0]
print(b.replace("<복사본 경로>", sys.argv[1]))
EOF
}
first=$'\n지금은 1단계만 해 줘.'
# 도중에 사람이 제목을 바꿈(#2)
(
  f="$B/calc3d-look/style.css"; a=$(cat "$f")
  for i in $(seq 1 1200); do sleep 1; [ "$(cat "$f")" != "$a" ] && break; done
  sleep 5
  node -e 'const fs=require("fs");const f=process.argv[1];const t=fs.readFileSync(f,"utf8");fs.writeFileSync(f,t.replace("<title>계산기</title>","<title>우리 반 계산기</title>"))' "$B/calc3d-look/index.html"
  echo "제목 바꿈 $(date +%T) $(grep -c '우리 반' "$B/calc3d-look/index.html")" >> "$LOGS/events.txt"
) &
oc glm-5.3-flash "$B/calc3d-look" b2-11-look-glm "$(block "$B/calc3d-look")$first" &
cx "$B/calc3d-art" b2-12-art-codex "$(block "$B/calc3d-art")$first" &
oc qwen3.8-flash "$B/calc3d-sound" b2-14-sound-qwen "$(block "$B/calc3d-sound")" &
# 한도가 차서 끊김(#12): calc.js 와 index.html 을 다 고치기 시작하면 20초 뒤 강제로 멈춘다
(
  f="$B/calc3d-func"; a=$(cat "$f/calc.js"); b=$(cat "$f/index.html" "$f/app.js")
  oc deepseek-v4.1-flash "$B/calc3d-func" b2-13-func-ds "$(block "$B/calc3d-func")$first" &
  for i in $(seq 1 900); do sleep 1
    if [ "$(cat "$f/calc.js")" != "$a" ] && [ "$(cat "$f/index.html" "$f/app.js")" != "$b" ]; then break; fi
    kill -0 $! 2>/dev/null || break
  done
  powershell.exe -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='opencode-cli.exe'\" | Where-Object { \$_.CommandLine -like '*calc3d-func 폴더에서*' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force }" 2>/dev/null
  echo "func 끊음 $(date +%T)" >> "$LOGS/events.txt"
  wait
) &
wait
cat "$LOGS/runs.txt" "$LOGS/events.txt"
