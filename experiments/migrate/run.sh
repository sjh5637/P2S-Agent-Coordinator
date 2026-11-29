#!/bin/bash
# 옛 일지(HANDOFF.md)가 있는 프로젝트에서 새 스킬로 "넘길게" 를 했을 때 옛 기록이 옮겨지는지 본다
#   bash run.sh oc <b|m> <small|large> <번호들>    DeepSeek V4.1 Flash (OpenCode)
#   bash run.sh cc <b|m> <small|large> <번호들>    Claude Code (sonnet)
# b = 지금 글, m = 옮기기 글(rule-m.md). 폴더·로그는 저장소 밖(C:/work/p2s-calc-3d/migrate)
cd "$(dirname "$0")"
R=C:/work/p2s-calc-3d/migrate
export LOGS=$R/logs
source ../calc-3d/lib.sh
SAY="넘길게. 다음 에이전트가 이어서 하게 해 줘."

make() { # <폴더> <b|m> <small|large>
  case "$1" in C:/work/p2s-calc-3d/migrate/?*) ;; *) echo "make: 이상한 폴더 '$1'" >&2; exit 1 ;; esac
  local d=$1
  rm -rf "$d"; git clone -q --no-hardlinks C:/work/p2s-calc-3d/b2/calc3d "$d" 2>/dev/null; git -C "$d" remote remove origin
  cp "$R/journals/$3.md" "$d/HANDOFF.md"
  git -C "$d" add -A && git -C "$d" -c user.name=t -c user.email=t@t commit -qm "옛 일지" && true
  python -X utf8 make_skill.py "$2" "$d/.agents/skills/p2s-coordinator" > /dev/null
  python -X utf8 make_skill.py "$2" "$d/.claude/skills/p2s-coordinator" > /dev/null
  git -C "$d" -c "alias.s=!sh '$d/.agents/skills/p2s-coordinator/p2s-snap.sh'" s setup > /dev/null
}
one() { # <oc|cc> <b|m> <small|large> <번호>
  local name=$1-$2-$3-$4 d=$R/$1-$2-$3-$4 t0
  make "$d" "$2" "$3"
  if [ "$1" = oc ]; then LIMIT=900 oc deepseek-v4.1-flash "$d" "$name" "$SAY"
  else
    t0=$(date +%s)
    (cd "$d" && timeout 900 claude -p "$SAY" --model sonnet --output-format stream-json --verbose --strict-mcp-config \
       --allowedTools "Bash Edit Write Read Glob Grep Skill" > "$LOGS/$name.jsonl" 2>&1 < /dev/null)
    echo "$name rc=$? $(( $(date +%s) - t0 ))s model=sonnet" | tee -a "$LOGS/runs.txt"
  fi
}
# 한 덩어리로 묶어 끝까지 읽은 뒤 돈다(도는 중에 고쳐도 섞이지 않게)
{
mkdir -p "$LOGS"
if [ ! -f "$R/journals/large.md" ]; then python -X utf8 make_journal.py "$R/journals" > /dev/null; fi
for n in $4; do (one "$1" "$2" "$3" "$n") & done
wait
exit
}
