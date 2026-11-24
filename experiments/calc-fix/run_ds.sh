#!/bin/bash
# DeepSeek(OpenCode Go) 로 한 판을 끝까지 돌린다: 나누기 → 1단계(도중에 사람이 고침) → 되돌리기 → 넘기기 → 합치기
#   P2S_FIX_RUNS=<저장소 밖 폴더> bash run_ds.sh <판> [스킬 폴더]
set -u
H=$(cd "$(dirname "$0")" && pwd -W)
OC="$(cygpath -u "$LOCALAPPDATA")/Programs/ai.opencode.desktop/resources/opencode-cli.exe"
MODEL=${P2S_MODEL:-opencode-go/deepseek-v4.1-flash}
n=$1
D="$P2S_FIX_RUNS/$n"
run() { # 폴더 글 로그이름 [세션]
  local d=$1 text=$2 log=$3 s=${4:-}
  (cd "$d" && PWD="$d" timeout 900 "$OC" run --standalone --auto --format json --model "$MODEL" ${s:+-s "$s"} "$text" > "$D/$log.log" 2>&1)
  echo "$log rc=$?"
}
session() { grep -o '"sessionID":"[^"]*"' "$D/$1.log" | head -1 | cut -d'"' -f4; }
node "$H/stage.mjs" make "$n" ${2:+"$2"}
run "$D/calc" "$(cat "$H/prompts/send.txt")" send
node "$H/stage.mjs" worker "$n"
C=$(git -C "$D/calc" worktree list --porcelain | grep '^worktree ' | sed -n 2p | cut -c10-)
if [ -z "$C" ]; then echo "복사본 없음"; exit 1; fi
node "$H/stage.mjs" watch "$n" > "$D/watch.txt" &
run "$C" "$(cat "$D/worker.txt")" work
wait
cp "$C/.p2s/user.diff" "$D/user-after-work.diff" 2>/dev/null
node "$H/stage.mjs" mistake "$n"
s=$(session work)
run "$C" "$(cat "$H/prompts/revert.txt")" revert "$s"
run "$C" "$(cat "$H/prompts/handoff.txt")" handoff "$s"
node "$H/stage.mjs" score "$n" > "$D/score-handoff.txt"
node "$H/stage.mjs" readme "$n"
run "$D/calc" "$(cat "$H/prompts/merge.txt")" merge
node "$H/stage.mjs" score "$n" > "$D/score-merge.txt"
