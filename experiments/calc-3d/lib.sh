# 3D 계산기 시험에서 쓰는 명령. source lib.sh 뒤에 쓴다.
#   oc  <모델> <폴더> <이름> <글> [세션]   OpenCode Go 로 한 번 시킨다(로그는 $LOGS/<이름>.log)
#   cx  <폴더> <이름> <글> [대화 id]       Codex 로 한 번 시킨다
#   say <이름>                             그 로그의 마지막 말
#   sid <이름>                             그 로그의 세션 id
ROOT3D=${ROOT3D:-C:/work/p2s-calc-3d}
LOGS=${LOGS:-$ROOT3D/logs}
OC="$(cygpath -u "$LOCALAPPDATA")/Programs/ai.opencode.desktop/resources/opencode-cli.exe"
mkdir -p "$LOGS"
oc() {
  local t0 p i try rc; t0=$(date +%s)
  # 응답이 한 글자도 없이 멈추는 일이 있다(로그 0바이트). 150초 동안 비어 있으면 끊고 다시 건다(세 번까지)
  for try in 1 2 3; do
    (cd "$2" && PWD="$2" exec timeout "${LIMIT:-1200}" "$OC" run --standalone --auto --format json --model "opencode-go/$1" ${5:+-s "$5"} "$4" > "$LOGS/$3.log" 2>&1 < /dev/null) &
    p=$!
    for i in $(seq 1 150); do sleep 1; [ -s "$LOGS/$3.log" ] && break; kill -0 $p 2>/dev/null || break; done
    if [ ! -s "$LOGS/$3.log" ] && kill -0 $p 2>/dev/null; then kill $p; wait $p 2>/dev/null; echo "$3 응답 없음, 다시 검($try)" | tee -a "$LOGS/runs.txt"; continue; fi
    break
  done
  wait $p; rc=$?
  echo "$3 rc=$rc $(( $(date +%s) - t0 ))s model=$1 $(grep -o '"error":{[^}]*' "$LOGS/$3.log" | head -1 | cut -c1-120)" | tee -a "$LOGS/runs.txt"
}
cx() {
  local t0; t0=$(date +%s)
  if [ -n "${4:-}" ]; then
    (cd "$1" && printf '%s' "$3" | timeout "${LIMIT:-1500}" codex exec resume "$4" -c sandbox_mode='"workspace-write"' --json -o "$LOGS/$2.last" - > "$LOGS/$2.log" 2>&1)
  else
    (cd "$1" && printf '%s' "$3" | timeout "${LIMIT:-1500}" codex exec -s workspace-write --json -C "$1" -o "$LOGS/$2.last" - > "$LOGS/$2.log" 2>&1)
  fi
  echo "$2 rc=$? $(( $(date +%s) - t0 ))s model=codex" | tee -a "$LOGS/runs.txt"
}
sid() { grep -o '"sessionID":"[^"]*"' "$LOGS/$1.log" | head -1 | cut -d'"' -f4; }
cxid() { grep -o '"thread_id":"[^"]*"' "$LOGS/$1.log" | head -1 | cut -d'"' -f4; }
say() { python -X utf8 "$(dirname "${BASH_SOURCE[0]}")/say.py" "$LOGS/$1.log"; }
