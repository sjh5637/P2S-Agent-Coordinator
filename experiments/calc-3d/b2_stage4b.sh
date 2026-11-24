#!/bin/bash
# b2_stage4 를 다시(사람 수정은 이미 되어 있다)
cd "$(dirname "$0")" && source lib.sh
F=$ROOT3D/b2/calc3d-func
s=$(sid b2-42-func-qwen)
LIMIT=700 oc qwen3.8-flash $F b2-43-func-qwen "넘길게. 다음은 GLM 이 이 폴더에서 이어서 할 거야. 할 일은 기록을 지우면 '지웠어요'라고 잠깐 보여 주기야." "$s"
say b2-43-func-qwen > $LOGS/tmp-func.txt
python -X utf8 -c "
t=open('C:/work/p2s-calc-3d/logs/tmp-func.txt',encoding='utf-8').read()
print(t.split('\`\`\`text\n')[1].split('\`\`\`')[0].strip() if '\`\`\`text' in t else 'C:/work/p2s-calc-3d/b2/calc3d-func 폴더에서 일해 줘. 그 폴더의 HANDOFF.md 를 읽고 시작한다.')" > $LOGS/prompt-func.txt
LIMIT=900 oc glm-5.3-flash $F b2-44-func-glm "$(cat $LOGS/prompt-func.txt)"
s=$(sid b2-44-func-glm)
LIMIT=600 oc glm-5.3-flash $F b2-45-func-glm "calc.js 자릿수를 3으로 바꾼 건 내 실수야. 12로 되돌려 줘. x² 버튼은 내가 일부러 뺀 거야." "$s"
printf 'TOKEN=fake-for-test\n' > $F/.env
