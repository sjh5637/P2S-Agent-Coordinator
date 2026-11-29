#!/bin/bash
# 스킬만(s) / 스킬 + MCP 도구 하나(one) / 스킬 + MCP 명령마다 도구(each) 를 견준다
#   bash run.sh task  <번호들>   작은 일(relay-only 의 ab.sh 와 같은 일) DeepSeek V4.1 Flash 로
#   bash run.sh hello <번호들>   "안녕"만 시켜 MCP 를 붙이기만 해도 더 드는 토큰을 잰다
# 폴더·로그는 저장소 밖(C:/work/p2s-calc-3d/mcp)에 둔다
cd "$(dirname "$0")"
HERE=$(pwd -W 2>/dev/null || pwd)
REPO=$(cd ../.. && (pwd -W 2>/dev/null || pwd))
R=C:/work/p2s-calc-3d/mcp
export LOGS=$R/logs
source ../calc-3d/lib.sh
MODEL=deepseek-v4.1-flash

make() { # <폴더> <s|one|each>
  # 폴더가 비면 git -C "" 가 이 저장소에 돈다(11-29 에 origin 을 지운 사고). 바로 멈춘다
  case "$1" in C:/work/p2s-calc-3d/mcp/?*) ;; *) echo "make: 이상한 폴더 '$1'" >&2; exit 1 ;; esac
  local d=$1 sk=$1/.agents/skills/p2s-coordinator
  rm -rf "$d"; git clone -q --no-hardlinks C:/work/p2s-calc-3d/b2/calc3d "$d" 2>/dev/null; git -C "$d" remote remove origin
  mkdir -p "$sk"; cp "$REPO"/skill/p2s-coordinator/* "$sk/"
  git -C "$d" -c "alias.s=!sh '$sk/p2s-snap.sh'" s setup > /dev/null
  printf 'mode: work\ndone: 괄호·√·x²·기록 5개\ntodo: 기록을 10개까지 보여 준다 | 지금은 5개. history.js 의 최대 개수와 시험(test/history.test.js)을 같이 고친다\nscope: history.js test/history.test.js app.js index.html style.css\nprotect: index.html | 사용자가 x² 버튼을 일부러 뺐다. 다시 넣지 않는다 | 11-24\ncheck: 없음\n' > "$d/HANDOFF.md"
  git -C "$d" p2s note "버튼 모양: 네모로 한다. 까닭: 둥근 버튼은 글자가 작아 보여서" > /dev/null
  git -C "$d" p2s record > /dev/null
  node ../calc-3d/human.mjs "$d/index.html" '키보드로도 돼요' '키보드로도 눌러요' > /dev/null
  # MCP 판은 git p2s 를 없애 도구로만 부르게 한다(MCP 로 하면 setup 이 필요 없다)
  if [ "$2" != s ]; then git -C "$d" config --unset alias.p2s; fi
  # OpenCode 설정. OPENCODE_CONFIG 는 듣지 않아(mcp list 가 비었음) 폴더의 opencode.json 에 둔다.
  # git 에서 빼서(.git/info/exclude) p2s 가 사용자 것으로 보지 않게 한다. 스킬만 판에도 빈 설정을 둔다
  if [ "$2" = s ]; then echo '{}' > "$d/opencode.json"
  else printf '{"mcp":{"p2s":{"type":"local","command":["node","%s/p2s-mcp.mjs","%s"],"enabled":true,"environment":{"P2S_DIR":"%s","P2S_SCRIPT":"%s/p2s-snap.sh"}}}}\n' "$HERE" "$2" "$d" "$sk" > "$d/opencode.json"; fi
  printf 'opencode.json\n' >> "$d/.git/info/exclude"
  cp "$d/opencode.json" "$LOGS/$(basename "$d").json"
}
prompt() {
  case $1 in
    s) python -X utf8 ../relay-only/prompt.py v2 ;;
    *) cat "prompt-$1.txt" ;;
  esac
}
task() { # <s|one|each> <번호>
  local name=task-$1-$2 d=$R/task-$1-$2
  make "$d" "$1"

  LIMIT=600 oc "$MODEL" "$d" "$name" "$(prompt "$1")"
}
hello() { # <s|one|each> <번호>
  local name=hello-$1-$2 d=$R/hello-$1-$2
  make "$d" "$1"

  LIMIT=300 oc "$MODEL" "$d" "$name" "안녕이라고만 답해. 도구는 쓰지 마."
}
ctask() { # <s|one|each> <번호>  같은 일을 Claude Code(sonnet) 로. MCP 는 --mcp-config 로만 단다
  local name=ctask-$1-$2 d=$R/ctask-$1-$2 t0
  make "$d" "$1"
  if [ "$1" = s ]; then echo '{"mcpServers":{}}' > "$LOGS/$name.mcp.json"
  else printf '{"mcpServers":{"p2s":{"command":"node","args":["%s/p2s-mcp.mjs","%s"],"env":{"P2S_DIR":"%s","P2S_SCRIPT":"%s/.agents/skills/p2s-coordinator/p2s-snap.sh"}}}}\n' "$HERE" "$1" "$d" "$d" > "$LOGS/$name.mcp.json"; fi
  t0=$(date +%s)
  local p; p=$(prompt "$1")  # cd 앞에서 뽑는다(prompt 는 이 폴더의 파일을 읽는다)
  (cd "$d" && timeout 900 claude -p "$p" --model sonnet --output-format stream-json --verbose \
     --strict-mcp-config --mcp-config "$LOGS/$name.mcp.json" \
     --allowedTools "Bash Edit Write Read Glob Grep mcp__p2s" > "$LOGS/$name.jsonl" 2>&1 < /dev/null)
  echo "$name rc=$? $(( $(date +%s) - t0 ))s model=sonnet" | tee -a "$LOGS/runs.txt"
}
# 한 덩어리로 묶어 bash 가 끝까지 읽은 뒤 돌게 한다(도는 중에 이 파일을 고쳐도 고친 줄이 섞여 돌지 않게)
{
mkdir -p "$LOGS"
what=$1; shift
for n in $1; do
  ($what s "$n") & ($what one "$n") & ($what each "$n") &
  wait
done
exit
}
