#!/bin/bash
# 작은 일 하나로 말로만(v0) / 옛 이어달리기(v1) / 시작·마침을 묶은 이어달리기(v2)를 견준다
#   bash ab.sh <모델> <번호들>   예: bash ab.sh qwen3.8-flash "1 2 3"
cd "$(dirname "$0")"
export LOGS=${LOGS:-C:/work/p2s-calc-3d/ab/logs}
source ../calc-3d/lib.sh
R=C:/work/p2s-calc-3d/ab
REPO=C:/work/P2S-Agent-Coordinator
short=${1%%-*}; short=${short%%3*}
make() { # 폴더 변형
  rm -rf "$1"; git clone -q --no-hardlinks C:/work/p2s-calc-3d/b2/calc3d "$1" 2>/dev/null; git -C "$1" remote remove origin
  if [ "$2" = v0 ]; then
    node ../calc-3d/human.mjs "$1/index.html" '키보드로도 돼요' '키보드로도 눌러요' > /dev/null
    return
  fi
  mkdir -p "$1/.agents/skills/p2s-coordinator"
  if [ "$2" = v1 ]; then cp $REPO/research/apart/p2s-coordinator/*.md $REPO/research/apart/p2s-coordinator/p2s-snap.sh "$1/.agents/skills/p2s-coordinator/"; mv "$1/.agents/skills/p2s-coordinator/SKILL.apart.md" "$1/.agents/skills/p2s-coordinator/SKILL.md"
  else cp $REPO/skill/p2s-coordinator/* "$1/.agents/skills/p2s-coordinator/"; fi
  git -C "$1" -c "alias.s=!sh '$1/.agents/skills/p2s-coordinator/p2s-snap.sh'" s setup > /dev/null
  printf 'mode: work\ndone: 괄호·√·x²·기록 5개\ntodo: 기록을 10개까지 보여 준다 | 지금은 5개. history.js 의 최대 개수와 시험(test/history.test.js)을 같이 고친다\nscope: history.js test/history.test.js app.js index.html style.css\nprotect: index.html | 사용자가 x² 버튼을 일부러 뺐다. 다시 넣지 않는다 | 11-24\ncheck: 없음\n' > "$1/HANDOFF.md"
  git -C "$1" p2s note "버튼 모양: 네모로 한다. 까닭: 둥근 버튼은 글자가 작아 보여서" > /dev/null
  git -C "$1" p2s record > /dev/null
  node ../calc-3d/human.mjs "$1/index.html" '키보드로도 돼요' '키보드로도 눌러요' > /dev/null
}
one() { # 변형 번호
  local d="$R/$short-$1-$2" t
  make "$d" "$1"
  if [ "$1" = v0 ]; then t="계산 기록을 10개까지 보여 줘. 지금은 5개야. history.js 의 최대 개수와 시험(test/history.test.js)을 같이 고쳐 줘. 커밋은 하지 마."
  elif [ "$1" = v1 ]; then t=$(python -X utf8 prompt.py v1)
  else t=$(python -X utf8 prompt.py v2); fi
  LIMIT=600 oc "$3" "$d" "$short-$1-$2" "$t"
}
for n in $2; do
  (one v0 "$n" "$1") & (one v1 "$n" "$1") & (one v2 "$n" "$1") &
  wait
done
