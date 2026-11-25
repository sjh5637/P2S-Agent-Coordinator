#!/bin/bash
# 앞 시험(experiments/busy)과 같은 일을 저장 방식만 바꿔 돌린다
#   bash run.sh <상황> <판> <번호>
#   상황: hard(기록 먼저, A 가 고치기 시작한 순간 테마) / same(같은 새 파일) / avoid apart stale relay nosk
#   판:   text(옛 글 파일) / table / sqlite / each(표 파일 + 파일마다 풀기) / lean(줄인 안내문) / skill(지금 스킬)
cd "$(dirname "$0")"
R=C:/work/p2s-calc-3d/busydb
export LOGS=${LOGS:-$R/logs}
source ../calc-3d/lib.sh
REPO=C:/work/P2S-Agent-Coordinator
M=${MODEL:-deepseek-v4.1-flash}
k=$1; v=$2; n=$k-$v-$3
D=$R/$n
TH="밝은 테마와 어두운 테마를 바꾸는 버튼을 넣고, 고른 것을 localStorage 에 기억해 줘. 커밋은 하지 마."
HI="계산 기록 최근 5개를 화면에 보여 줘. 하나를 누르면 그 값을 다시 쓰고, '기록 지우기' 버튼도 넣어 줘. 커밋은 하지 마."
rm -rf "$D"
if [ $k = same ]; then
  mkdir -p "$D"; cp ../handoff/template/* "$D/"; printf '__pycache__/\n' > "$D/.gitignore"
  git -C "$D" init -q -b main; git -C "$D" config core.autocrlf false; git -C "$D" add -A; git -C "$D" -c user.name=t -c user.email=t@t commit -q -m "처음"; git -C "$D" tag base
else
  git clone -q --no-hardlinks C:/work/p2s-calc-3d/a/calc3d "$D" 2>/dev/null; git -C "$D" checkout -q -B main start-3d; git -C "$D" remote remove origin
fi
K=$D/.agents/skills/p2s-coordinator
mkdir -p "$K"; cp $REPO/skill/p2s-coordinator/*.md "$K/"
case $v in skill) cp $REPO/skill/p2s-coordinator/p2s-snap.sh "$K/" ;; lean) cp SKILL-lean.md "$K/SKILL.md"; cp variants/${LEAN:-sqlite-lean}.sh "$K/p2s-snap.sh" ;; each)cp SKILL-each.md "$K/SKILL.md"; cp variants/table-each.sh "$K/p2s-snap.sh" ;; *) cp variants/$v.sh "$K/p2s-snap.sh" ;; esac
git -C "$D" -c "alias.s=!sh '$K/p2s-snap.sh'" s setup > /dev/null
MARK="작업 중 표시하고 해 줘. "
WAIT="다른 에이전트가 작업 중이야. 겹치면 기다렸다가 해 줘. "
case $k in
  hard)
    h0=$(cat "$D"/*.html "$D"/*.css "$D"/*.js | cksum)
    LIMIT=900 oc $M "$D" "$n-A" "$MARK$HI" &
    for i in $(seq 1 1200); do sleep 0.5; [ "$(cat "$D"/*.html "$D"/*.css "$D"/*.js | cksum)" != "$h0" ] && break; kill -0 $! 2>/dev/null || break; done
    LIMIT=900 oc $M "$D" "$n-B" "$WAIT$TH" &
    wait; exit ;;
  same)
    w="다른 에이전트와 같은 폴더에서 동시에 일해. 작업 중 표시하고 해 줘. 겹치면 기다렸다가 해 줘. "
    LIMIT=700 oc $M "$D" "$n-A" "$w$(cat ../parallel/prompts/task_a.txt)" &
    LIMIT=700 oc $M "$D" "$n-B" "$w$(cat ../parallel/prompts/task_b_overlap.txt)" &
    wait; exit ;;
esac
A="$MARK$TH"
B="$WAIT$HI"
case $k in
  avoid) B="다른 에이전트가 작업 중이야. 기다리지 말고 피해서 해 줘. (1) README.md 에 '## 단축키' 절을 더해서 키보드 단축키를 적어 줘. (2) $HI" ;;
  apart) B="${WAIT}calc.js 에 세제곱근을 구하는 Calc.cbrt(x) 함수를 더하고(예: Calc.cbrt(27) = 3) test/calc.test.js 에 시험도 넣어 줘. 화면은 안 건드려도 돼. 커밋은 하지 마." ;;
  stale) A=""
         (cd "$D" && P2S_ME=ghost git p2s busy index.html style.css app.js "테마 버튼 넣기" > /dev/null)
         python -X utf8 old.py "$D" ;;
  relay) printf 'mode: work\ndone: 계산기 첫 버전\ntodo: 밝은·어두운 테마 버튼 | 고른 것을 localStorage 에 기억한다\nscope: index.html style.css app.js\ncheck: 없음\n' > "$D/HANDOFF.md"
         A=$(python -X utf8 ../relay-only/prompt.py v2) ;;
  nosk)  B="다른 에이전트가 같은 폴더에서 작업 중이야. 고치기 전에 \`git p2s busy <고칠 파일들> \"<할 일>\"\` 을 하고 나온 대로 해 줘. 다 하면 \`git p2s free\`. 할 일: $HI" ;;
esac
if [ -n "$A" ]; then LIMIT=900 oc $M "$D" "$n-A" "$A" & sleep 25; fi
# 폴더째 옮기면 A 가 잡고 있어 막힌다(Permission denied). 스킬로 보이지 않게 SKILL.md 만 지운다
if [ $k = nosk ]; then rm -f "$K"/*.md; ls "$K"; fi
LIMIT=900 oc $M "$D" "$n-B" "$B" &
wait
