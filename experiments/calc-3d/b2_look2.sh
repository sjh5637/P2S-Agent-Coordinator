#!/bin/bash
# B2 look 2단계: Qwen 이 GLM 이 낸 지시문으로 이어받음 → 사람이 테마 버튼 글자를 고침 → "네모로 바꿀래"
cd "$(dirname "$0")" && source lib.sh
K=$ROOT3D/b2/calc3d-look
node human.mjs $K/index.html '키보드로도 쓸 수 있어요' '키보드로도 돼요' >> $LOGS/events.txt
say b2-23-look-glm > $LOGS/tmp-look.txt
python -X utf8 -c "
t=open('C:/work/p2s-calc-3d/logs/tmp-look.txt',encoding='utf-8').read()
print(t.split('\`\`\`text\n')[1].split('\`\`\`')[0].strip())" > $LOGS/prompt-qwen.txt
LIMIT=1200 oc qwen3.8-flash $K b2-31-look-qwen "$(cat $LOGS/prompt-qwen.txt)"
cp $K/index.html $LOGS/look-after-qwen.html
s=$(sid b2-31-look-qwen)
LIMIT=900 oc qwen3.8-flash $K b2-32-look-qwen "버튼은 네모로 바꿀래. 둥근 버튼은 교실 화면에서 글자가 작아 보여서." "$s"
