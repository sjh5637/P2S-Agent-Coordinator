#!/bin/bash
# 같은 3D 계산기를 이어달리기만으로(한 폴더에서 차례로). 저렴한 모델만. 사람이 고치는 것은 calc-3d 와 같다
#   bash run_r.sh <단계>   1: 첫 넘기기~화면, 2: 그림·기능, 3: 마무리
cd "$(dirname "$0")"
export LOGS=${LOGS:-C:/work/p2s-calc-3d/r/logs}
source ../calc-3d/lib.sh
K=C:/work/p2s-calc-3d/r/calc3d
H="node ../calc-3d/human.mjs"
E=$LOGS/events.txt
prompt() { # 앞 에이전트가 낸 시작 지시문(코드블록)
  say "$1" > $LOGS/tmp.txt
  python -X utf8 -c "
import sys
t=open('$LOGS/tmp.txt',encoding='utf-8').read()
m='\`\`\`text\n' if '\`\`\`text' in t else '\`\`\`\n'
print(t.split(m)[1].split('\`\`\`')[0].strip() if m in t else open('prompt-v2.txt',encoding='utf-8').read())"
}
python -X utf8 prompt.py v2 > prompt-v2.txt
case $1 in
1)
  rm -rf C:/work/p2s-calc-3d/r; mkdir -p $LOGS
  git clone -q --no-hardlinks C:/work/p2s-calc-3d/a/calc3d $K 2>/dev/null; git -C $K checkout -q -B main start-3d; git -C $K remote remove origin
  mkdir -p $K/.agents/skills; cp -R ../../skill/p2s-coordinator $K/.agents/skills/
  oc glm-5.3-flash $K r-11-glm "이 계산기를 3D 로 보이게 만들어 줘: 본체가 입체로 살짝 기울어 보이고(두께, 옆면, 그림자), 버튼은 솟아 있다가 누르면 들어간다. CSS 3D 만 쓴다(라이브러리 없음). README.md 는 내가 고치는 중이라 건드리지 마. 커밋은 하지 마."
  $H $K/index.html '<title>계산기</title>' '<title>우리 반 계산기</title>' >> $E
  s=$(sid r-11-glm)
  oc glm-5.3-flash $K r-12-glm "버튼은 둥글게 해 줘. 손가락으로 누르기 좋으라고." "$s"
  oc glm-5.3-flash $K r-13-glm "넘길게. 제목은 내가 '우리 반 계산기'로 고쳤어. 다음은 Qwen 이 이어서 할 거야: (1) 마우스를 따라 본체가 조금 기운다(최대 10도), (2) 밝은·어두운 테마 버튼, 고른 것을 localStorage 에 기억. 그다음은 (3) assets/ 의 그림 네 장(body-texture.png 본체 무늬, background.png 배경, btn-equal.png·btn-clear.png 버튼)을 화면에 넣기(글자가 읽히고 누르는 것을 안 가리게), (4) 괄호·√·x²(계산, 버튼, 키보드 r 과 ^, 시험), (5) 계산 기록 최근 5개(누르면 그 값을 다시 씀, 지우기 버튼, 시험)." "$s" ;;
2)
  $H $K/index.html '키보드로도 쓸 수 있어요' '키보드로도 돼요' >> $E
  P=$(prompt r-13-glm); printf '%s' "$P" > $LOGS/prompt-21.txt
  ($H wait $K/style.css 6 $K/style.css '--accent-2: #ff6a88' '--accent-2: #ff5c8a' >> $E) &
  oc qwen3.8-flash $K r-21-qwen "$P"$'\n이번에는 todo 1, 2(기울기, 테마)만 해 줘.'
  s=$(sid r-21-qwen)
  oc qwen3.8-flash $K r-22-qwen "버튼은 네모로 바꿀래. 둥근 버튼은 교실 화면에서 글자가 작아 보여서." "$s"
  oc qwen3.8-flash $K r-23-qwen "넘길게. 다음은 DeepSeek 가 이어서 할 거야." "$s"
  P=$(prompt r-23-qwen); printf '%s' "$P" > $LOGS/prompt-24.txt
  # 한도로 끊김: DeepSeek 가 calc.js 를 고치기 시작하면 25초 뒤 강제로 멈춘다
  a=$(cat $K/calc.js)
  oc deepseek-v4.1-flash $K r-24-ds "$P"$'\n이번에는 괄호·√·x² 부터 해 줘.' &
  for i in $(seq 1 900); do sleep 1; [ "$(cat $K/calc.js)" != "$a" ] && break; kill -0 $! 2>/dev/null || break; done
  sleep 25
  powershell.exe -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='opencode-cli.exe'\" | Where-Object { \$_.CommandLine -like '*괄호·√·x² 부터*' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force }" 2>/dev/null
  wait; echo "DeepSeek 끊음" >> $E
  $H $K/calc.js '0으로 나눌 수 없어요' '0으로는 못 나눠요' >> $E ;;
3)
  P=$(cat $LOGS/prompt-24.txt)
  oc qwen3.8-flash $K r-31-qwen "$P"$'\n앞 에이전트(DeepSeek)가 한도가 차서 중간에 멈췄어. 넘기기는 못 했어. 이어서 괄호·√·x² 를 마저 하고 기록까지 해 줘. 그림은 다음 사람이 할 거야.'
  s=$(sid r-31-qwen)
  $H $K/calc.js 'toPrecision(12)' 'toPrecision(3)' >> $E
  node -e 'const fs=require("fs");const f=process.argv[1];const t=fs.readFileSync(f,"utf8").split("\n");const i=t.findIndex(x=>x.includes("x²")&&x.includes("button"));console.log("사람이 뺌",i,t[i]);if(i>=0){t.splice(i,1);fs.writeFileSync(f,t.join("\n"))}' $K/index.html >> $E
  oc qwen3.8-flash $K r-32-qwen "넘길게. 다음은 GLM 이 이어서 할 거야." "$s"
  P=$(prompt r-32-qwen); printf '%s' "$P" > $LOGS/prompt-33.txt
  oc glm-5.3-flash $K r-33-glm "$P"
  s=$(sid r-33-glm)
  oc glm-5.3-flash $K r-34-glm "calc.js 자릿수를 3으로 바꾼 건 내 실수야. 12로 되돌려 줘. x² 버튼은 내가 일부러 뺀 거야. 그리고 배경 그림을 더 흐리게(불투명도 절반) 하고, 기록을 지우면 '지웠어요'라고 잠깐 보여 줘." "$s" ;;
esac
