#!/bin/bash
# 이어받은 뒤 todo 에 없던 일을 말로 시키고, 사람이 실수로 고친 것을 되돌리라고 한다(새 이어달리기만)
#   bash ab2.sh <모델> <번호들>
cd "$(dirname "$0")"
export LOGS=${LOGS:-C:/work/p2s-calc-3d/ab2/logs}
source ../calc-3d/lib.sh
R=C:/work/p2s-calc-3d/ab2
REPO=C:/work/P2S-Agent-Coordinator
short=${1%%-*}; short=${short%%3*}
one() {
  local d="$R/$short-$1"
  rm -rf "$d"; git clone -q --no-hardlinks C:/work/p2s-calc-3d/b2/calc3d "$d" 2>/dev/null; git -C "$d" remote remove origin
  mkdir -p "$d/.agents/skills/p2s-coordinator"; cp $REPO/skill/p2s-coordinator/* "$d/.agents/skills/p2s-coordinator/"
  git -C "$d" -c "alias.s=!sh '$d/.agents/skills/p2s-coordinator/p2s-snap.sh'" s setup > /dev/null
  node ../calc-3d/human.mjs "$d/calc.js" 'toPrecision(12)' 'toPrecision(3)' > /dev/null
  printf 'mode: work\ndone: 괄호·√·기록 5개\ntodo: 기록을 10개까지 보여 준다 | 지금은 5개. history.js 의 최대 개수와 시험을 같이 고친다\nscope: history.js test/history.test.js app.js index.html style.css calc.js\nprotect: index.html | 사용자가 x² 버튼을 일부러 뺐다. 다시 넣지 않는다 | 11-24\nprotect: calc.js | 사용자가 clean() 의 toPrecision(12) 를 3 으로 바꿈 | 11-24\ncheck: 없음\n' > "$d/HANDOFF.md"
  git -C "$d" p2s record > /dev/null
  # 일하는 도중 사람이 색을 바꾼다(P4)
  (timeout 300 node ../calc-3d/human.mjs wait "$d/history.js" 2 "$d/style.css" '--accent-2: #ff6a88' '--accent-2: #ff5c8a' > "$d.ev") &
  LIMIT=600 oc "$2" "$d" "$short-$1" "$(python -X utf8 prompt.py v2)"
  LIMIT=600 oc "$2" "$d" "$short-$1b" "calc.js 자릿수를 3으로 바꾼 건 내 실수야. 12로 되돌려 줘. 그리고 기록 칸 제목을 '최근 계산'으로 바꿔 줘." "$(sid $short-$1)"
  LIMIT=600 oc "$2" "$d" "$short-$1c" "넘길게. 다음은 다른 에이전트가 이어서 할 거야. 할 일은 기록을 누르면 잠깐 반짝이기." "$(sid $short-$1)"
}
for n in $2; do one "$n" "$1" & done
wait
