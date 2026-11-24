#!/bin/sh
# p2s-snap: 사용자가 손으로 고친 것 찾기, 지난 결정 적고 찾기. 어느 셸에서든 git 이 함께 주는 sh 로 돈다.
#   처음 한 번:  git -c "alias.s=!sh '<스킬 폴더>/p2s-snap.sh'" s setup
#   그 뒤:       git p2s start|finish|find|record|user|clear|note|log
# 에이전트는 명령을 부를 때마다 대화 전체를 다시 읽는다. 그래서 시작과 마침을 한 번씩으로 묶었다
# start  = git p2s start [할 일의 낱말]  find + HANDOFF.md(todo 에 번호) + 지난 결정 + git status 를 한 번에 보여 준다
# finish = git p2s finish <todo 번호> "<한 일>" "<해 보지 않은 것>"  그 todo 를 done 으로 바꾸고 check 를 적고 record 까지 한다
# setup  = 이 스크립트를 .git 안에 복사하고 이 저장소에 git p2s 를 만든다(커밋·가지·작업 파일은 건드리지 않는다)
# find   = 지난 기록 뒤 바뀐 것(HANDOFF.md 빼고)을 사용자 것으로 모아 두고, 모은 것을 지금 파일과 견줘 보여 준 뒤 새로 기록
# record = 지금 상태를 기록. 이번 답에서 바뀐 작은 곳을 보여 준다. find 를 건너뛰었으면 그 사이 바뀐 것을 '확인 안 된 변경'으로 남기고 알린다
# user   = git p2s user <파일> "<그 줄의 글>"  이번 답에서 바뀐 것 가운데 내가 쓰지 않은 줄을 사용자 것으로 옮긴다
# clear  = 모은 것을 비움(넘겨서 protect 에 적은 뒤). 그 사이 새로 적은 결정을 보여 준다
# note   = git p2s note "주제: 정한 것. 까닭: …"  사용자가 정한 것을 지난 기록에 한 줄 더한다
# log    = git p2s log <낱말> <낱말>  지난 기록에서 드문 낱말이 맞은 줄부터 8줄과 주제 목록(결정이 20개 이하면 결정을 모두). --all 이면 모두
# HANDOFF.md 의 done 은 5줄을 넘거나 지워지면 지난 기록으로 옮긴다(user·note·log 말고 모두)
# 기록은 프로젝트의 .p2s/ 에 둔다. 스스로 git 에서 빠진다. .git 에는 setup 말고는 쓰지 않는다(Codex 샌드박스가 막는다)
set -e
c=$(git rev-parse --git-common-dir)
if [ "$1" = setup ]; then
  if { [ "$0" -ef "$c/p2s-snap.sh" ] || cp "$0" "$c/p2s-snap.sh"; } 2>/dev/null &&
     git config alias.p2s '!sh "$(git rev-parse --git-common-dir)/p2s-snap.sh"' 2>/dev/null; then
    # 프로젝트에 설치한 이 스킬이 커밋에 섞이지 않게 한다(이 컴퓨터의 .git 에만 적는다)
    x='**/skills/p2s-coordinator'
    mkdir -p "$c/info"
    if ! grep -qxF "$x" "$c/info/exclude" 2>/dev/null; then printf '\n%s\n' "$x" >> "$c/info/exclude"; fi
    echo "git p2s 준비됨"
  elif [ -n "$(git config alias.p2s)" ]; then
    echo "git p2s 는 이미 있다(.git 에 쓸 수 없어 새로 만들지 않음)"
  else
    echo "git p2s 를 만들지 못했다(.git 에 쓸 수 없음). 'git p2s' 대신 이렇게 부른다: git -c \"alias.p2s=!sh '$0'\" p2s find"
  fi
  exit 0
fi
s=.p2s
mkdir -p "$s"
if [ ! -f "$s/.gitignore" ]; then echo '*' > "$s/.gitignore"; fi
u=$s/user.diff
q=$s/unsure.diff
m=$s/found
h=$s/handoff
n=$s/new
l=$s/log.md
v=$s/snap
today=$(date +%Y-%m-%d)
# 에이전트는 `git p2s record | head -5` 처럼 부른다. 출력이 끊겨도 기록은 끝까지 하도록 다 한 뒤에 한꺼번에 보여 준다
case "$1" in
  start|finish|find|record|user|clear)
    exec 3>&1 > "$s/out"
    trap 'exec >&3; cat "$s/out"; rm -f "$s/out"' EXIT ;;
esac
all_log() { if [ -s "$l" ]; then cat "$l"; fi; }
contact() { printf '%s\n' "$1" | grep -qE '[0-9]{2,4}-[0-9]{3,4}-[0-9]{4}|[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[A-Za-z]'; }
flat() { printf '%s' "$1" | tr '\r\n\t' '   ' | sed 's/  */ /g; s/^ //; s/ $//'; }
todos() { tr -d '\r' < HANDOFF.md | awk '/^todo: / { sub(/^todo: /, "todo[" ++n "]: ") } '"$1"; }
# 지난 결정 찾기. 낱말이 맞은 줄 8개와 주제 목록(결정이 20개 이하면 결정을 모두)
show_log() {
  all_log | P2S_Q=$(printf '%s ' "$@" | tr '_/,.()' '      ') awk '
    BEGIN { n = split(tolower(ENVIRON["P2S_Q"]), w, " ") }
    { sub(/\r$/, ""); sub(/ \[(claude|opencode|codex) [^]]*\]$/, ""); line[NR] = $0; low = tolower($0)
      p = index($0, ": ")
      if (p > 14 && substr($0, 14, length("(한 일)")) != "(한 일)") { t = substr($0, 14, p - 14); if (t in at) name[at[t]] = ""; at[t] = NR; name[NR] = t; dec[NR] = 1; nd++ }
      for (i = 1; i <= n; i++) if (index(low, w[i])) { hit[NR, i] = 1; df[i]++ } }
    END {
      for (r = 1; r <= NR; r++) { s = 0; for (i = 1; i <= n; i++) if ((r, i) in hit) s += 1 / df[i]; if (s > 0) { m++; sc[r] = s } }
      for (k = 0; k < 8 && k < m; k++) { b = 0; for (r = 1; r <= NR; r++) if ((r in sc) && !(r in use) && (!b || sc[r] >= sc[b])) b = r; use[b] = 1 }
      if (nd <= 20) { for (r = 1; r <= NR; r++) if (dec[r]) use[r] = 1 }
      if (n && !m) print "맞는 기록 없음"
      if (m > 8) print "(" m "줄 가운데 관련 높은 8줄)"
      for (r = 1; r <= NR; r++) if (r in use) print line[r]
      if (nd > 20) for (r = NR; r >= 1 && cnt < 100; r--) if (name[r] != "") { cnt++; topics = name[r] (topics ? ", " topics : "") }
      if (topics) print "기록에 있는 주제: " topics
      print "(" (nd > 20 ? "주제 이름으로 다시 찾을 수 있다. " : "") "같은 것을 말하면 뒤 줄이 앞 줄을 바꾼 것이다)"
    }'
}

case "$1" in
  note)
    shift
    t=$(printf '%s ' "$@" | tr '\r\n\t' '   ' | sed 's/  */ /g; s/^ //; s/ $//')
    case "$t" in
      ?*:\ ?*) ;;
      *) echo '적지 않음. 주제를 앞에 쓴다: git p2s note "주제: 정한 것. 까닭: …"'; exit 0 ;;
    esac
    if contact "$t"; then
      echo "적지 않음. 연락처로 보이는 것이 있다. 빼고 다시 적는다."; exit 0
    fi
    if printf '%s\n' "${t%%: *}" | grep -qE '인계|넘기기|할 일|다음 ?(일|단계)$|^todo$'; then
      echo "적지 않음. 이번 할 일과 누가 할지는 결정이 아니라 HANDOFF.md 의 todo 다. 앞으로도 지킬 결정이면 주제를 그 내용으로 바꿔 적는다."; exit 0
    fi
    # 원문은 저장하지 않고 어느 대화인지만 남긴다
    if [ -n "$OPENCODE_SESSION_ID" ]; then w=" [opencode $OPENCODE_SESSION_ID]"
    elif [ -n "$CODEX_THREAD_ID" ]; then w=" [codex $CODEX_THREAD_ID]"
    elif [ -n "$CLAUDE_CODE_SESSION_ID" ]; then w=" [claude $(printf %.8s "$CLAUDE_CODE_SESSION_ID")]"
    else w=""; fi
    printf '%s\n' "- $today $t$w" >> "$l"
    printf '%s\n' "- $t" >> "$n"
    echo "적음: $t"
    exit 0 ;;
  log)
    shift
    if [ -z "$(all_log | head -n 1)" ]; then echo "지난 기록 없음"; exit 0; fi
    if [ "$1" = --all ]; then all_log; exit 0; fi
    show_log "$@"
    exit 0 ;;
  start|finish|find|record|user|clear) ;;
  *) echo "usage: git p2s setup|start|finish|find|record|user|clear|note|log" >&2; exit 2 ;;
esac

# start 가 보여 준 번호(todo[1]:)를 그대로 옮겨 적었으면 되돌린다
if [ -f HANDOFF.md ] && grep -q '^todo\[[0-9]*\]: ' HANDOFF.md; then
  awk -v BINMODE=3 '{ sub(/^todo\[[0-9]*\]: /, "todo: "); print }' HANDOFF.md > "$h.tmp"
  cat "$h.tmp" > HANDOFF.md
  rm -f "$h.tmp"
fi
# finish: todo 를 done 으로 바꾸고 check 를 적은 뒤 record 로 이어 간다
fin=
if [ "$1" = finish ]; then
  x=$(flat "$3")
  y=$(flat "$4")
  if contact "$x $y"; then echo "하지 않음. 연락처로 보이는 것이 있다. 빼고 다시 한다."; exit 0; fi
  if [ -f HANDOFF.md ] && [ -n "$2" ] && [ -n "$x" ] && [ -n "$y" ] &&
     tr -d '\r' < HANDOFF.md | P2S_N=$2 P2S_D=$x P2S_C=$y P2S_E=$(tr -cd '\r' < HANDOFF.md | head -c 1) awk -v BINMODE=3 '
       BEGIN {
         e = ENVIRON["P2S_E"]
         if (ENVIRON["P2S_N"] !~ /^(0|-|->)$/) { n = split(ENVIRON["P2S_N"], a, ","); for (i = 1; i <= n; i++) { if (a[i] !~ /^[0-9]+$/) bad = 1; want[a[i] + 0] = 1 } }
       }
       { line[++k] = $0 }
       /^todo: / && (++t in want) { drop[k] = 1; hit++ }
       /^done: / { last = k }
       /^mode: / && !head { head = k }
       /^check:/ { if ($0 ~ /^check: *없음/) none[k] = 1; else real = 1 }
       END {
         if (bad || hit + 0 != n + 0) exit 3
         at = last ? last : head
         if (!at) printf "done: %s%s\n", ENVIRON["P2S_D"], e
         for (i = 1; i <= k; i++) {
           if (!(i in drop) && !(i in none)) printf "%s%s\n", line[i], e
           if (i == at) printf "done: %s%s\n", ENVIRON["P2S_D"], e
         }
         if (ENVIRON["P2S_C"] != "없음") printf "check: %s%s\n", ENVIRON["P2S_C"], e
         else if (!real) printf "check: 없음%s\n", e
       }' > "$h.tmp"; then
    cat "$h.tmp" > HANDOFF.md
    rm -f "$h.tmp"
    echo "HANDOFF.md 에 적음(다시 읽지 않아도 된다): done: $x / check: $y"
    fin=1
    set -- record
  else
    rm -f "$h.tmp"
    echo '하지 않음. 셋을 다 적는다: todo 번호(여럿이면 1,2 처럼. todo 에 없던 일이면 0), 한 일, 해 보지 않은 것(다 해 봤으면 없음). 예:'
    echo '  git p2s finish 1 "초록 버튼을 넣음" "화면에서 눌러 보지 않음"'
    echo '  git p2s finish 0 "사용자가 말로 시킨 글꼴 바꾸기" "없음"'
    if [ -f HANDOFF.md ]; then todos '/^todo/'; else echo "HANDOFF.md 없음"; fi
    exit 0
  fi
fi
st=
if [ "$1" = start ]; then st=$(git -c core.quotepath=off status --short | head -n 30); fi

# 끝낸 일이 있는데 확인 안 한 것(check)을 적지 않았으면 알린다
nocheck=
check=
if [ -f HANDOFF.md ]; then
  check=$(tr -d '\r' < HANDOFF.md | grep '^check:' || true)
  x=$(tr -d '\r' < HANDOFF.md | grep '^done: ' || true)
  if [ "$1" = record ] && [ -s "$h" ]; then x=$(printf '%s\n' "$x" | grep -vxF -f "$h" || true); fi
  # record 는 이번 답에서 done 을 더했는데 check 가 그대로일 때도 알린다(일하기 전에 적혀 있던 check 일 수 있다)
  if [ -n "$x" ] && { [ -z "$check" ] || { [ "$1" = record ] && [ "$check" = "$(cat "$h.check" 2>/dev/null)" ]; }; }; then nocheck=1; fi
fi
say_check() {
  if [ -n "$nocheck" ] && [ -z "$fin" ]; then
    echo "!! 끝낸 일(done)이 있는데 HANDOFF.md 에 그 일의 check: 를 적지 않았다. 그 일에서 사람이 쓰는 대로(화면에서 누르기, 실행하기) 해 보지 않은 것을 check: 로 적는다. 테스트 통과는 해 본 것이 아니다. 다 해 봤으면 check: 없음"
  fi
}

# 지워지거나 묶인 done, 5줄을 넘은 done 을 지난 기록으로 옮긴다
keep_done() {
  printf '%s\n' "$1" | while IFS= read -r x; do
    if [ -n "$x" ] && ! grep -qF -- " (한 일) $x" "$l" 2>/dev/null; then printf '%s\n' "- $today (한 일) $x" >> "$l"; fi
  done
}
if [ -f HANDOFF.md ] && [ "$1" != user ]; then
  printf '%s\n' "$check" > "$h.check"
  if [ -s "$h" ]; then
    keep_done "$(tr -d '\r' < HANDOFF.md | awk -v old="$h" '
      /^done: / { now[$0] = 1 } END { while ((getline x < old) > 0) if (!(x in now)) print substr(x, 7) }')"
  fi
  k=$(grep -c '^done: ' HANDOFF.md || true)
  if [ "$k" -gt 5 ]; then
    keep_done "$(tr -d '\r' < HANDOFF.md | awk -v k="$k" '/^done: / && ++i <= k - 5 { print substr($0, 7) }')"
    awk -v BINMODE=3 -v k="$k" '/^done: / && ++i <= k - 5 { next } { print }' HANDOFF.md > "$h.tmp"
    cat "$h.tmp" > HANDOFF.md
    rm -f "$h.tmp"
  fi
  tr -d '\r' < HANDOFF.md | { grep '^done: ' || true; } > "$h"
fi

# 파일 내용은 .p2s/objects 에 쓴다. .git 의 것은 읽기만 한다
wpwd() { pwd -W 2>/dev/null || pwd; }
here=$(wpwd)
GIT_ALTERNATE_OBJECT_DIRECTORIES=$(cd "$c" && wpwd)/objects
GIT_OBJECT_DIRECTORY=$here/$s/objects
GIT_INDEX_FILE=$here/$s/index
export GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_OBJECT_DIRECTORY GIT_INDEX_FILE
mkdir -p "$s/objects"

if [ "$1" = clear ]; then
  rm -f "$u" "$q"
  say_check
  if [ -s "$n" ]; then echo "새로 적은 결정 $(wc -l < "$n" | tr -d ' ')개(사용자에게 보여 준다):"; cat "$n"; rm -f "$n"; fi
  # 쌓인 파일 내용을 비우고 지금 상태만 다시 기록한다(그 사이 바뀐 것이 있으면 다음으로 미룬다)
  if [ -s "$v" ] && [ "$(find "$s/objects" -type f | wc -l)" -gt "$(git config p2s.maxobjects || echo 2000)" ]; then
    git add -A 2>/dev/null
    if [ "$(git write-tree)" = "$(cat "$v")" ]; then
      rm -rf "$s/objects" "$s/index"
      mkdir -p "$s/objects"
      git add -A 2>/dev/null
      git write-tree > "$v"
    fi
  fi
  exit 0
fi
# 두 기록 견주기. HANDOFF.md 와 이 스킬(설치·갱신된 것)은 사용자 수정으로 보지 않는다
changed() {
  git -c core.quotepath=off diff-tree -r -p -U0 "$1" "$2" -- . ':(exclude)HANDOFF.md' \
    ':(exclude,glob)**/skills/p2s-coordinator/**' ':(exclude)skills-lock.json'
}
# diff 를 덩어리로 읽는 awk. 덩어리마다 hunk() 를 부른다: p 경로, hd 머리, at 줄 번호, mi 뺀 줄, pl 넣은 줄, body 원문
reader='
  function path(x,   n) { x = substr(x, 12); n = (length(x) - 5) / 2; return substr(x, 3, n) }
  function done() { if (p != "" && !seen) { at = mi = pl = body = ""; hunk() } p = "" }
  { sub(/\r$/, "") }
  a > 0 || b > 0 {
    f = substr($0, 1, 1)
    if (f == "-") { mi = mi substr($0, 2) "\n"; a-- } else if (f == "+") { pl = pl substr($0, 2) "\n"; b-- } else if (f != "\\") { a--; b-- }
    body = body $0 "\n"
    if (a <= 0 && b <= 0) hunk()
    next
  }
  /^diff --git / { done(); p = path($0); hd = $0 "\n"; seen = 0; next }
  /^@@ / {
    seen = 1; mi = pl = body = ""; hl = $0
    a = split(substr($2, 2), z, ",") > 1 ? z[2] + 0 : 1
    b = split(substr($3, 2), z, ",") > 1 ? z[2] + 0 : 1
    at = z[1]
    next
  }
  p != "" && !seen && !/^\\/ { hd = hd $0 "\n" }'
# 모아 둔 변경($1)에 새 변경(표준 입력)을 더하고 지금 파일과 견줘 보여 준다. 되돌려진 것은 한 번 보여 주고 뺀다
settle() {
  cat > "$s/batch"
  touch "$1"
  LC_ALL=C awk -v new="$s/batch" -v out="$1.tmp" -v title="$2" -v quiet="$3" "$reader"'
    function norm(x) { gsub(/[ \t\r]/, "", x); return x }
    function sig(x) { return x ~ /[0-9A-Za-z]/ || x ~ /[^ -~]/ }
    function hunk(   k, r) {
      k = p SUBSEP mi SUBSEP pl; r = p SUBSEP pl SUBSEP mi
      if (mi pl != "" && FILENAME == new && (r in cur) && !fresh[cur[r]]) { on[cur[r]] = 0; delete cur[r]; return }
      if (k in cur) on[cur[k]] = 0
      c++; P[c] = p; H[c] = hd; L[c] = hl; M[c] = mi; A[c] = pl; B[c] = body; fresh[c] = FILENAME == new; on[c] = 1; cur[k] = c
    }
    function load(f,   x) { if (f in loaded) return; loaded[f] = 1; while ((getline x < f) > 0) has[f, norm(x)] = 1; close(f) }
    function state(i,   n, z, j, x, ap, an, mp, mn) {
      if (M[i] A[i] == "") return 1
      load(P[i])
      n = split(A[i], z, "\n"); for (j = 1; j < n; j++) { x = norm(z[j]); if (sig(x)) { ap++; if ((P[i], x) in has) an++ } }
      n = split(M[i], z, "\n"); for (j = 1; j < n; j++) { x = norm(z[j]); if (sig(x) && !((P[i], x) in mine)) { mp++; if ((P[i], x) in has) mn++ } }
      if (ap) return an ? 1 : (mp && mn == mp ? 3 : 2)
      return mp && mn == mp ? 3 : 1
    }
    function show(i,   n, z, j) {
      if (P[i] != last) print P[i] (H[i] ~ /\nnew file/ ? " (새 파일)" : H[i] ~ /\ndeleted file/ ? " (지움)" : "")
      last = P[i]
      if (M[i] A[i] == "") { print "(내용을 보일 수 없는 파일)"; return }
      print L[i]
      n = split(B[i], z, "\n"); for (j = 1; j < n && j <= 20; j++) print z[j]
      if (n > 21) print "… (" n - 21 "줄 더)"
    }
    function list(w, t,   i, any) {
      last = ""
      for (i = 1; i <= c; i++) if (on[i] && st[i] == w) { if (!any++) print t; show(i) }
      return any
    }
    END {
      done()
      for (i = 1; i <= c; i++) if (on[i]) { n = split(A[i], z, "\n"); for (j = 1; j < n; j++) mine[P[i], norm(z[j])] = 1 }
      for (i = 1; i <= c; i++) if (on[i]) { st[i] = state(i); if (st[i] < 3) keep++ }
      printf "" > out
      for (i = 1; i <= c; i++) if (on[i] && st[i] < 3) printf "%s%s", H[i], (M[i] A[i] == "" ? "" : L[i] "\n" B[i]) > out
      if (title != "") k = list(1, title)
      if (!quiet) {
        k += list(2, "== 사용자가 고친 뒤 또 바뀐 것(그 줄은 지금 파일에 없다. 사용자의 뜻이 남아 있으면 지킨다) ==")
        k += list(3, "== 되돌려진 것(지금 파일에 없다. 사용자가 되돌리라고 하지 않았으면 알린다) ==")
        if (!k) print "사용자가 고친 것 없음"
      }
    }' "$1" "$s/batch"
  mv "$1.tmp" "$1"
  rm -f "$s/batch"
}
# 바뀐 작은 곳을 한 줄에 모아 보여 준다(에이전트는 `| tail` 로 끝만 보기도 한다)
brief() {
  LC_ALL=C awk "$reader"'
    function cut(x) { if (length(x) > 110) { x = substr(x, 1, 110); sub(/[\300-\377][\200-\277]*$/, "", x); x = x "…" } return x }
    function hunk(   n, z, j, x) {
      if (hd ~ /\nnew file/) { out = out "새 파일 " p " ‖ "; return }
      if (hd ~ /\ndeleted file/) { out = out "지움 " p " ‖ "; return }
      n = split(body, z, "\n")
      if (n > 5 || body == "" || k >= 30) { if (!big[p]++) bigs = bigs " " p; return }
      for (j = 1; j < n; j++) { gsub(/[ \t]+/, " ", z[j]); x = x " " cut(z[j]) }
      k++; out = out p ":" at x " ‖ "
    }
    END { done(); print "바뀐 작은 곳: " out (bigs == "" ? "" : "크게 바뀐 곳은 뺌:" bigs) }'
}
git add -A 2>/dev/null
t=$(git write-tree)
have=0
if [ -s "$v" ] && git cat-file -e "$(cat "$v")" 2>/dev/null; then have=1; fi
case "$1" in
  find|start)
    if [ "$1" = start ]; then
      if [ -f HANDOFF.md ]; then echo "== HANDOFF.md (todo 번호는 finish 에 쓴다) =="; todos 1; else echo "HANDOFF.md 없음"; fi
    fi
    # 앞의 find 뒤에 record 가 없었으면(같은 답에서 또 불렀거나 고치지 않은 답 뒤) 누가 고쳤는지 모른다. 사용자 것으로 단정하지 않는다
    if [ $have = 1 ] && [ -f "$m" ]; then changed "$(cat "$v")" "$t" >> "$q"; fi
    if [ $have = 1 ] && [ ! -f "$m" ]; then changed "$(cat "$v")" "$t"; fi | settle "$u" "== 사용자가 고친 것 =="
    if [ -s "$q" ]; then settle "$q" "" 1 < /dev/null; fi
    if [ -s "$q" ]; then
      echo "== 확인 안 된 변경(마침 없이 바뀐 것: 앞 에이전트가 하다 끊겼거나, 사용자가 고쳤거나, 내가 이번 답에서 고친 것). 되돌리지 않는다. 누구 것인지 더 파 보지 않는다. 하다 만 일이면 이어서 하고, 사용자가 고친 것이 분명하면 \`git p2s user <파일> \"<그 줄의 글>\"\` 로 남긴다 =="
      brief < "$q"
    fi
    if [ "$1" = start ]; then
      if [ -n "$st" ]; then echo "== git status =="; printf '%s\n' "$st"; fi
      shift
      if [ -n "$(all_log | head -n 1)" ]; then echo "== 지난 결정(따른다) =="; show_log "$@"; fi
    else
      k=$(all_log | wc -l | tr -d ' ')
      if [ "$k" -gt 0 ]; then echo "지난 기록 ${k}개: 새 일이면 \`git p2s log <할 일의 낱말> <낱말>\` 로 관련된 옛 결정을 본다."; fi
    fi
    rm -f "$s/fin"
    if [ ! -f "$m" ]; then
      if [ -s "$s/before" ]; then cp "$s/before" "$s/before0"; fi
      echo "$t" > "$s/before"
    fi
    : > "$m" ;;
  record)
    say_check
    x=
    if [ $have = 1 ]; then
      o=$(cat "$s/before" 2>/dev/null || true)
      if [ ! -f "$m" ] || [ -z "$o" ] || ! git cat-file -e "$o" 2>/dev/null; then o=$(cat "$v"); fi
      changed "$o" "$t" > "$s/batch"
      if [ -s "$s/batch" ]; then
        if [ ! -f "$m" ] && [ -f "$s/fin" ]; then
          # 같은 답에서 todo 를 하나씩 마친 것으로 본다
          echo "앞의 finish 뒤에 바뀐 것이다. 새 답인데 find 를 하지 않았다면 사용자가 고친 것도 섞여 있다."
        elif [ ! -f "$m" ]; then
          cat "$s/batch" >> "$q"
          echo "!! 이번 답을 시작할 때 find 를 하지 않았다. 아래에는 그 전에 사용자가 고친 것도 있다."
        fi
        brief < "$s/batch"
        x="이 가운데 내가 쓰지 않은 줄은 일하는 동안 사용자가 고친 것이다. 하나라도 있으면 지금 \`git p2s user <파일> \"<그 줄의 글>\"\` 로 남긴다(알리기만 하면 다음 에이전트가 모른다). "
      fi
      rm -f "$s/batch"
    fi
    rm -f "$m"
    if [ -n "$fin" ]; then
      : > "$s/fin"
      todos '/^todo/' > "$s/left"
      if [ -s "$s/left" ]; then echo "남은 todo:"; cat "$s/left"; else echo "남은 todo 없음"; fi
      rm -f "$s/left"
    fi
    echo "${x}기록함. 다음 답을 시작할 때는 먼저 find 를 한다." ;;
  user)
    # 마지막 find 뒤에 바뀐 것에서 찾는다(record 를 몇 번 했든). 없으면 그 앞 find 뒤까지(record 바로 뒤에 find 를 부르기도 한다)
    : > "$s/pick"
    if [ "$3" = -- ]; then set -- user "$2" "$4"; fi
    for x in "$s/before" "$s/before0"; do
      x=$(cat "$x" 2>/dev/null || true)
      if [ -s "$s/pick" ] || [ -z "$x" ] || ! git cat-file -e "$x" 2>/dev/null; then continue; fi
      changed "$x" "$t" | P2S_F=$2 P2S_T=$3 LC_ALL=C awk "$reader"'
        function flat(x) { gsub(/[ \t\n]+/, " ", x); sub(/^ /, "", x); sub(/ $/, "", x); return x }
        function hunk() {
          if (p != ENVIRON["P2S_F"] || (ENVIRON["P2S_T"] != "" && !index(flat(body), flat(ENVIRON["P2S_T"])))) return
          printf "%s%s", hd, (body == "" ? "" : hl "\n" body)
        }
        END { done() }' > "$s/pick"
    done
    # 글이 짧아 여러 곳이 맞으면 내가 고친 것까지 사용자 것이 된다
    if [ -n "$3" ] && [ "$(grep -c '^@@ ' "$s/pick")" -gt 2 ]; then echo "옮기지 않음. 여러 곳이 맞는다. 그 줄의 글을 더 길게 적는다: git p2s user $2 \"<그 줄 전체>\""
    elif [ -s "$s/pick" ]; then settle "$u" "사용자 것으로 옮김. 지금까지 모은 것:" 1 < "$s/pick"; else echo "그런 변경 없음: $2"; fi
    rm -f "$s/pick"
    exit 0 ;;
esac
echo "$t" > "$v"
