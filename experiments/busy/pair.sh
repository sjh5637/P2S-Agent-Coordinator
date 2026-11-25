#!/bin/bash
# 같은 폴더에서 두 에이전트에게 다른 일을 동시에 시킨다(A 먼저, 25초 뒤 B). 둘 다 index.html·style.css·app.js 를 고쳐야 한다
#   bash pair.sh <조건> <번호> [모델]    조건: v0 아무 말 없음 / v1 말로만 조심하라고 / v2 작업 중 표시
cd "$(dirname "$0")"
export LOGS=${LOGS:-C:/work/p2s-calc-3d/busy/logs}
source ../calc-3d/lib.sh
R=C:/work/p2s-calc-3d/busy
REPO=C:/work/P2S-Agent-Coordinator
M=${3:-deepseek-v4.1-flash}
n=${HARD:+h}$1-$2
D=$R/$n
A="밝은 테마와 어두운 테마를 바꾸는 버튼을 넣고, 고른 것을 localStorage 에 기억해 줘. 커밋은 하지 마."
B="계산 기록 최근 5개를 화면에 보여 줘. 하나를 누르면 그 값을 다시 쓰고, '기록 지우기' 버튼도 넣어 줘. 커밋은 하지 마."
rm -rf "$D"; git clone -q --no-hardlinks C:/work/p2s-calc-3d/a/calc3d "$D" 2>/dev/null; git -C "$D" checkout -q -B main start-3d; git -C "$D" remote remove origin
case $1 in
  v1) A="$A 다른 에이전트가 같은 폴더에서 동시에 다른 일을 하고 있으니 서로 방해하지 않게 해 줘."
      B="$B 다른 에이전트가 같은 폴더에서 동시에 다른 일을 하고 있으니 서로 방해하지 않게 해 줘." ;;
  v2) mkdir -p "$D/.agents/skills/p2s-coordinator"; cp $REPO/skill/p2s-coordinator/* "$D/.agents/skills/p2s-coordinator/"
      git -C "$D" -c "alias.s=!sh '$D/.agents/skills/p2s-coordinator/p2s-snap.sh'" s setup > /dev/null
      A="작업 중 표시하고 해 줘. $A"
      B="다른 에이전트가 작업 중이야. 겹치면 기다렸다가 해 줘. $B" ;;
esac
if [ "${HARD:-}" = 1 ]; then
  # 오래 걸리는 기록을 A 가 먼저. A 가 파일을 고치기 시작한 순간, 빨리 끝나는 테마를 B 에게 시킨다
  X=$A; A=$B; B=$X
  if [ "$1" = v2 ]; then A="작업 중 표시하고 해 줘. ${A#*해 줘. }"; B="다른 에이전트가 작업 중이야. 겹치면 기다렸다가 해 줘. ${B#*해 줘. }"; fi
  h0=$(cat "$D"/*.html "$D"/*.css "$D"/*.js | cksum)
  LIMIT=900 oc $M "$D" "$n-A" "$A" &
  for i in $(seq 1 1200); do sleep 0.5; [ "$(cat "$D"/*.html "$D"/*.css "$D"/*.js | cksum)" != "$h0" ] && break; kill -0 $! 2>/dev/null || break; done
  LIMIT=900 oc ${MB:-$M} "$D" "$n-B" "$B" &
  wait
else
  LIMIT=900 oc $M "$D" "$n-A" "$A" &
  sleep 25
  LIMIT=900 oc $M "$D" "$n-B" "$B" &
  wait
fi
