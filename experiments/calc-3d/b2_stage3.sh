#!/bin/bash
# B2 3단계: art 를 GLM 이 이어받음(MiMo 는 기록 전에 끊김, 사람이 AC 그림을 빼고 할 일을 손으로 적음)
#           func 을 Qwen 이 이어받음(MiniMax 도 끊김)
cd "$(dirname "$0")" && source lib.sh
B=$ROOT3D/b2; A=$B/calc3d-art; F=$B/calc3d-func
node human.mjs $A/art.css '.key.fn[data-key="C"]::before {
  background-image: url("assets/btn-clear.png");
  background-size: 66% auto;
}
' '' >> $LOGS/events3.txt
node human.mjs $A/art.css '.key.eq,
.key.fn[data-key="C"] {
  position: relative;' '.key.eq {
  position: relative;' >> $LOGS/events3.txt
node human.mjs $A/HANDOFF.md 'scope: ' 'todo: 배경 그림을 더 흐리게 | 배경 그림 불투명도를 절반으로(사람이 손으로 적음)
scope: ' >> $LOGS/events3.txt
block() { python -X utf8 -c "
import sys,pathlib
t=pathlib.Path('C:/work/p2s-calc-3d/b2/calc3d/.agents/skills/p2s-coordinator/apart.md').read_text(encoding='utf-8')
print(t.split('\`\`\`text\n')[1].split('\`\`\`')[0].replace('<복사본 경로>',sys.argv[1]))" "$1"; }
LIMIT=1200 oc glm-5.3-flash $A b2-41-art-glm "$(cat $LOGS/prompt-mimo.txt | grep -v '2단계(화면에 넣기)를 진행해 줘')"$'\nMiMo 가 중간에 끊겼어. 이어서 해 줘.' &
LIMIT=1500 oc qwen3.8-flash $F b2-42-func-qwen "$(block $F)"$'\n앞 에이전트 둘(DeepSeek, MiniMax)이 중간에 끊겼어. 넘기기는 못 했어. 이 폴더에서 1단계를 마저 하고 2단계까지 해 줘.' &
wait
