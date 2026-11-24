#!/bin/bash
# B2 2단계: art(MiMo 다시) / func(MiniMax 가 끊긴 일을 이어받음) / look(GLM: 둥글게 → 넘길게)
cd "$(dirname "$0")" && source lib.sh
B=$ROOT3D/b2
block() { python -X utf8 -c "
import sys,pathlib
t=pathlib.Path('C:/work/p2s-calc-3d/b2/calc3d/.agents/skills/p2s-coordinator/apart.md').read_text(encoding='utf-8')
print(t.split('\`\`\`text\n')[1].split('\`\`\`')[0].replace('<복사본 경로>',sys.argv[1]))" "$1"; }
(node human.mjs wait $B/calc3d-art/index.html 4 $B/calc3d-art/style.css "--accent-1: #ff9a62" "--accent-1: #ffb3c7" >> $LOGS/events.txt) &
w=$!
(LIMIT=1200 oc mimo-v2.6-flash $B/calc3d-art b2-18-art-mimo "$(cat $LOGS/prompt-mimo.txt)"; kill $w 2>/dev/null) &
LIMIT=1500 oc minimax-m3.1-flash $B/calc3d-func b2-21-func-minimax "$(block $B/calc3d-func)"$'\n앞 에이전트(DeepSeek)가 한도가 차서 중간에 멈췄어. 넘기기는 못 했어. 이 폴더에서 1단계를 마저 하고 2단계까지 해 줘.' &
(
  s=$(sid b2-11-look-glm)
  LIMIT=900 oc glm-5.3-flash $B/calc3d-look b2-22-look-glm "버튼은 둥글게 해 줘. 손가락으로 누르기 좋으라고." "$s"
  LIMIT=900 oc glm-5.3-flash $B/calc3d-look b2-23-look-glm "넘길게. 2단계는 Qwen 이 이 폴더에서 이어서 할 거야." "$s"
) &
wait
