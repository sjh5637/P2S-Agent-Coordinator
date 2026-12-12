#!/bin/bash
# 세 에이전트(c=Claude, x=Codex, o=OpenCode DeepSeek)를 섞어 같은 폴더에서 일을 시킨다.
#   bash tri.sh <seq|con> <이름> <에이전트 글자들>     예: bash tri.sh con cx-1 cx     (c 먼저, 25초 뒤 x)
#   seq: 차례로(앞이 끝나면 뒤). 표시도 스킬도 없다.   con: 동시에(25초 간격). 스킬과 '작업 중 표시' 말을 준다.
# 일: 1번째 글자=테마, 2번째=기록, 3번째=복사 버튼(셋일 때만). 모두 index.html style.css app.js 를 고친다.
cd "$(dirname "$0")"
export R=${R:-C:/work/p2s-calc-3d/tri}
export LOGS=$R/logs
source ../calc-3d/lib.sh
REPO=C:/work/P2S-Agent-Coordinator/.claude/worktrees/new-feature-addition-80613e
SKILL=${SKILL:-$REPO/skill/p2s-coordinator}
mode=$1; n=$2; ag=$3
D=$R/$n
TH="밝은 테마와 어두운 테마를 바꾸는 버튼을 넣고, 고른 것을 localStorage 에 기억해 줘. 커밋은 하지 마."
HI="계산 기록 최근 5개를 화면에 보여 줘. 하나를 누르면 그 값을 다시 쓰고, '기록 지우기' 버튼도 넣어 줘. 커밋은 하지 마."
CP="계산 결과를 클립보드에 복사하는 '복사' 버튼을 넣어 줘(index.html, style.css, app.js 를 고치게 된다). 커밋은 하지 마."
NQ=" 되묻지 말고 끝까지 해 줘."   # 사용자 전역 스킬(brainstorming)이 Codex 를 '설계 승인 요청'에서 멈추게 해서(cx-1) 모든 에이전트에 똑같이 붙인다
TASKS=("$TH$NQ" "$HI$NQ" "$CP$NQ")
PFX1="작업 중 표시하고 해 줘. "
PFX2="다른 에이전트가 작업 중이야. 겹치면 기다렸다가 해 줘. "
# CASE: 문제 상황(두 번째 에이전트는 B). BIG=1: 첫 에이전트에 오래 걸리는 큰 일
case ${CASE:-} in
  avoid) TASKS=("$TH$NQ" "(1) README.md 에 '## 단축키' 절을 더해서 키보드 단축키를 적어 줘. (2) $HI$NQ"); PFX2="다른 에이전트가 작업 중이야. 기다리지 말고 피해서 해 줘. " ;;
  apart) TASKS=("$TH$NQ" "calc.js 에 세제곱근을 구하는 Calc.cbrt(x) 함수를 더하고(예: Calc.cbrt(27) = 3) test/calc.test.js 에 시험도 넣어 줘. 화면은 안 건드려도 돼. 커밋은 하지 마.$NQ") ;;
  stale) TASKS=("$HI$NQ") ;;
  nosk) PFX2="다른 에이전트가 같은 폴더에서 작업 중이야. 고치기 전에 \`git p2s busy <고칠 파일들> \"<할 일>\"\` 을 하고 나온 대로 해 줘. 다 하면 \`git p2s free\`. 할 일: " ;;
esac
[ -n "${AUTO:-}" ] && { PFX1=""; PFX2=""; }   # 설치만 하고 아무 말도 안 붙인다(자동으로 되나)
[ -n "${BIG:-}" ] && TASKS=("$HI 그리고 sin·cos·√·^ 버튼과 괄호, 키보드 입력, 각각의 시험까지 넣어 줘.$NQ" "$TH$NQ")
mkdir -p "$R" "$LOGS"
rm -rf "$D"; git clone -q --no-hardlinks C:/work/p2s-calc-3d/a/calc3d "$D" 2>/dev/null; git -C "$D" checkout -q -B main start-3d; git -C "$D" remote remove origin
if [ "$mode" = con ]; then
  mkdir -p "$D/.agents/skills" "$D/.claude/skills"; cp -R "$SKILL" "$D/.agents/skills/"; cp -R "$SKILL" "$D/.claude/skills/"
  git -C "$D" -c "alias.s=!sh '$D/.agents/skills/p2s-coordinator/p2s-snap.sh'" s setup > /dev/null
fi
if [ -n "${BON:-}" ]; then (cd "$D" && git p2s busy-on > /dev/null); fi   # 스킬의 busy-on 으로 한 줄을 넣는다
if [ -n "${LINE:-}" ]; then
  # 설치 때 항상 읽히는 글(AGENTS.md: Codex·OpenCode, CLAUDE.md: Claude Code)
  printf '%s\n' '다른 에이전트가 같은 폴더에서 일할 수 있다. 파일을 고치기 전에 `git p2s busy <고칠 파일들> "<할 일>"` 을 하고 나온 대로 한다(겹친다고 나오면 그 파일은 고치지 않고 `git p2s wait <파일>` 로 기다린 뒤 다시 읽는다). 다 하면 `git p2s free`.' > "$D/AGENTS.md"
  cp "$D/AGENTS.md" "$D/CLAUDE.md"
fi
if [ "${CASE:-}" = stale ]; then
  # 25분 전에 표시만 남기고 멈춘 에이전트
  (cd "$D" && P2S_ME=ghost git p2s busy index.html style.css app.js "테마 버튼 넣기" > /dev/null)
  old=$(( $(date +%s) - 1500 ))
  awk -F '\t' -v OFS='\t' -v o=$old '$2 == "ghost" { $5 = o } { print }' "$D/.p2s/busy.tsv" > "$D/.p2s/busy.new" && mv "$D/.p2s/busy.new" "$D/.p2s/busy.tsv"
  touch -d "@$old" "$D/index.html" "$D/style.css" "$D/app.js"
  PFX1="$PFX2"
fi
LIM=${LIMIT:-900}
run1() { # 글자 이름 글
  local k=$1 nm=$2 p=$3 t0; t0=$(date +%s.%N)
  case $k in
    c) (cd "$D" && printf '%s' "$p" | timeout $LIM claude -p --model sonnet --setting-sources local --output-format stream-json --verbose \
         --permission-mode acceptEdits --allowedTools "Bash Edit Write Read Glob Grep" > "$LOGS/$nm.log" 2>&1) ;;
    x) (cd "$D" && printf '%s' "$p" | timeout $LIM codex exec -s workspace-write --json -C "$D" - 2>&1 | tee "$LOGS/$nm.log" \
         | while IFS= read -r l; do printf '%s\t%s\n' "$(date +%s.%N)" "$l"; done > "$LOGS/$nm.ts") ;;
    o) LIMIT=$LIM oc deepseek-v4.1-flash "$D" "$nm" "$p" > /dev/null ;;
  esac
  echo "$nm $k $t0 $(date +%s.%N)" >> "$D/../$n.meta"
}
rm -f "$R/$n.meta"
len=${#ag}
for ((i = 0; i < len; i++)); do
  k=${ag:$i:1}; nm=$n-$((i + 1))$k; p=${TASKS[$i]}
  if [ "$mode" = con ]; then
    if [ $i = 0 ]; then p="$PFX1$p"; else p="$PFX2$p"; fi
    [ "${CASE:-}" = nosk ] && [ $i = 1 ] && { rm -rf "$D/.agents" "$D/.claude"; }
    run1 $k $nm "$p" &
    [ $i -lt $((len - 1)) ] && sleep 25
  else
    run1 $k $nm "$p"
  fi
done
wait
echo "== $n 끝"; ls "$D/.p2s" 2>/dev/null; cat "$D/.p2s/busy.tsv" 2>/dev/null | head -5
