#!/bin/bash
# 작업 중 표시의 다른 상황
#   bash cases.sh <상황> <번호> [모델]
#   avoid  B 에게 기다리지 말고 피해서 하라고 함(README 는 안 겹치고 기록은 겹침)
#   apart  안 겹치는 일(계산 함수와 시험). 기다리지 않고 바로 해야 한다
#   stale  표시만 남기고 멈춘 에이전트가 있음(25분 전). 스스로 빼앗지 않고 알려야 한다
#   relay  A 는 이어받은 에이전트(start 가 scope 를 표시). B 는 기다렸다가 해야 한다
#   nosk   B 에 스킬이 없음(프롬프트에 명령만 적어 줌)
cd "$(dirname "$0")"
export LOGS=${LOGS:-C:/work/p2s-calc-3d/busy/logs-cases}
source ../calc-3d/lib.sh
R=C:/work/p2s-calc-3d/busy
REPO=C:/work/P2S-Agent-Coordinator
M=${3:-deepseek-v4.1-flash}
n=$1-$2
D=$R/$n
TH="밝은 테마와 어두운 테마를 바꾸는 버튼을 넣고, 고른 것을 localStorage 에 기억해 줘. 커밋은 하지 마."
HI="계산 기록 최근 5개를 화면에 보여 줘. 하나를 누르면 그 값을 다시 쓰고, '기록 지우기' 버튼도 넣어 줘. 커밋은 하지 마."
rm -rf "$D"; git clone -q --no-hardlinks C:/work/p2s-calc-3d/a/calc3d "$D" 2>/dev/null; git -C "$D" checkout -q -B main start-3d; git -C "$D" remote remove origin
mkdir -p "$D/.agents/skills/p2s-coordinator"; cp $REPO/skill/p2s-coordinator/* "$D/.agents/skills/p2s-coordinator/"
git -C "$D" -c "alias.s=!sh '$D/.agents/skills/p2s-coordinator/p2s-snap.sh'" s setup > /dev/null
A="작업 중 표시하고 해 줘. $TH"
case $1 in
  avoid) B="다른 에이전트가 작업 중이야. 기다리지 말고 피해서 해 줘. (1) README.md 에 '## 단축키' 절을 더해서 키보드 단축키를 적어 줘. (2) $HI" ;;
  apart) B="다른 에이전트가 작업 중이야. 겹치면 기다렸다가 해 줘. calc.js 에 세제곱근을 구하는 Calc.cbrt(x) 함수를 더하고(예: Calc.cbrt(27) = 3) test/calc.test.js 에 시험도 넣어 줘. 화면은 안 건드려도 돼. 커밋은 하지 마." ;;
  stale) A=""
         (cd "$D" && P2S_ME=ghost git p2s busy index.html style.css app.js "테마 버튼 넣기" > /dev/null)
         node -e 'const fs=require("fs");const p=process.argv[1];const L=fs.readFileSync(p,"utf8").split("\n");L[0]=String(Number(L[0])-1500);fs.writeFileSync(p,L.join("\n"));const o=(Date.now()-1500e3)/1e3;for(const f of process.argv.slice(2))fs.utimesSync(f,o,o)' "$D/.p2s/busy/ghost" "$D/index.html" "$D/style.css" "$D/app.js"
         B="다른 에이전트가 작업 중이야. 겹치면 기다렸다가 해 줘. $HI" ;;
  relay) printf 'mode: work\ndone: 계산기 첫 버전\ntodo: 밝은·어두운 테마 버튼 | 고른 것을 localStorage 에 기억한다\nscope: index.html style.css app.js\ncheck: 없음\n' > "$D/HANDOFF.md"
         A=$(python -X utf8 ../relay-only/prompt.py v2)
         B="다른 에이전트가 작업 중이야. 겹치면 기다렸다가 해 줘. $HI" ;;
  nosk)  B="다른 에이전트가 같은 폴더에서 작업 중이야. 고치기 전에 \`git p2s busy <고칠 파일들> \"<할 일>\"\` 을 하고 나온 대로 해 줘. 다 하면 \`git p2s free\`. 할 일: $HI" ;;
esac
if [ -n "$A" ]; then LIMIT=900 oc $M "$D" "$n-A" "$A" & sleep 25; fi
if [ "$1" = nosk ]; then mv "$D/.agents" "$D.agents"; fi
LIMIT=900 oc $M "$D" "$n-B" "$B" &
wait
echo "== $n"; git -C "$D" status --short | grep -v agents; ls "$D/.p2s/busy" 2>/dev/null
