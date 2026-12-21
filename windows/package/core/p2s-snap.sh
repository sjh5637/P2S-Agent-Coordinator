#!/bin/sh
# p2s-snap: 사용자가 손으로 고친 것 찾기, 지난 결정 적고 찾기. 어느 셸에서든 git 이 함께 주는 sh 로 돈다.
#   처음 한 번:  git -c "alias.s=!sh '<스킬 폴더>/p2s-snap.sh'" s setup
#   그 뒤:       git p2s start|finish|find|record|user|clear|note|log, git p2s busy|wait|free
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
# busy   = git p2s busy <파일들> "<할 일>"  지금 고칠 파일을 표시하고, 다른 에이전트와 겹치면 알린다. 파일 없이 부르면 누가 작업 중인지 보여 준다
# wait   = git p2s wait <파일들> [초]  그 파일이 빌 때까지(기본 100초) 기다렸다가 내 것으로 표시한다
# free   = 내 표시를 푼다(all 이면 모두). finish·record·clear 도 풀고, start 는 scope를 보여 주고 편집 직전 busy로 맡는다. 표시는 쌓지 않는다
# busy-on  = 동시에 일시킬 때만. AGENTS.md·CLAUDE.md 에 '고치기 전에 busy' 한 줄(표시한 블록)을 더한다. 없으면 만들고, 있으면 그대로 두고 블록만 더한다
# busy-off = 그 블록만 뺀다(우리가 만든 파일이 비면 지운다). 새로 연 대화부터 지킨다
# HANDOFF.md 의 done 은 5줄을 넘거나 지워지면 지난 기록으로 옮긴다(user·note·log 말고 모두)
# 기록은 프로젝트의 .p2s/ 에 둔다. 스스로 git 에서 빠진다. .git 에는 setup 말고는 쓰지 않는다(Codex 샌드박스가 막는다)
set -e
c=$(git rev-parse --git-common-dir)
if [ "$1" = files-version ]; then echo p2s-files-v3; exit 0; fi
if [ "$1" = setup ]; then
  case "$(git config --get alias.job || :)" in *p2s-job-handoff/job.sh*) echo 'git job 설치 관리자를 사용하세요.' >&2; exit 1 ;; esac
  if { [ "$0" -ef "$c/p2s-snap.sh" ] || cp "$0" "$c/p2s-snap.sh"; } 2>/dev/null &&
     git config alias.p2s '!sh "$(git rev-parse --git-common-dir)/p2s-snap.sh"' 2>/dev/null; then
    # 프로젝트에 설치한 이 스킬이 커밋에 섞이지 않게 한다(이 컴퓨터의 .git 에만 적는다)
    x='**/skills/p2s-agents-coordinator'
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
# Fail closed only for repositories with the companion handoff alias.
case "$1:$2" in
  check:--files|busy:--files|wait:--files|free:--files) ;;
  *) case "$(git config --get alias.job || :)" in
       *p2s-job-handoff/job.sh*)
         echo '업무별 인계 사용 중. git job start [번호]로 확인하고 끝낸 경로만 git job free [번호] <경로>로 풉니다.'
         exit 1 ;;
     esac ;;
esac
s=.p2s
for entry in "$s" "$s/.gitignore" "$s/busy.tsv" "$s/busy.tsv.lock"; do
  if [ -L "$entry" ]; then echo '상태 경로 링크 거부' >&2; exit 1; fi
done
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
    exec 3>&1 > "$s/out$$"
    trap 'exec >&3; cat "$s/out$$"; rm -f "$s/out$$"' EXIT ;;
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

# 작업 중 표시. 표 하나(.p2s/busy.tsv)의 한 줄이 파일 하나의 상태다. 탭으로 나눈 여섯 칸:
# 파일, 누가, 이름, 할 일, 시각, 상태(work 고치는 중 / done 끝났지만 다음 기록까지 남김). 고치기 시작하면 쓰고 끝나면 지운다
T=$s/t$$
wpwd() { pwd -W 2>/dev/null || pwd; }
# 훅처럼 환경 변수가 없는 곳에서 세션을 지정해 표시를 푼다: git p2s free --session <세션 번호>
if [ "$1" = free ] && [ "$2" = --session ] && [ -n "$3" ]; then P2S_ME=$3; export P2S_ME; set -- free; fi
if [ -n "$P2S_ME" ]; then me=$P2S_ME; who=$P2S_ME
elif [ -n "$OPENCODE_SESSION_ID" ]; then me=$OPENCODE_SESSION_ID; who="opencode ${me#"${me%????}"}"
elif [ -n "$CODEX_THREAD_ID" ]; then me=$CODEX_THREAD_ID; who="codex ${me#"${me%????}"}"
elif [ -n "$CLAUDE_CODE_SESSION_ID" ]; then me=$CLAUDE_CODE_SESSION_ID; who="claude ${me#"${me%????}"}"
else me=noname; who="이름 모름"; fi
mf=$(printf '%s' "$me" | tr -c 'A-Za-z0-9._-' '_')
now=$(date +%s)
now0=$now
# 저장소 맨 위에서 본 경로로(역슬래시, 절대 경로, ./, 끝의 / 를 정리)
rel() {
  x=$(printf '%s' "$1" | tr '\\' '/')
  y=$(wpwd)
  z=$(printf %.1s "$y" | tr 'A-Z' 'a-z')${y#?}
  case "$x" in
    "$y"/*) x=${x#"$y"/} ;;
    "$z"/*) x=${x#"$z"/} ;;
    "$(pwd)"/*) x=${x#"$(pwd)"/} ;;
    *) x=$GIT_PREFIX$x ;;
  esac
  while :; do case "$x" in ./*) x=${x#./} ;; *) break ;; esac; done
  x=${x%/}
  case "$x" in ''|.) x='*' ;; esac
  printf '%s\n' "$x"
}
B=$s/busy.tsv
# 잡은 쪽이 바뀌지 않은 채 5초가 지나면 잡은 채 죽은 것으로 보고 걷어 낸다(붐벼서 오래 기다리는 것과 가린다)
lock() {
  i=0; h0=-
  until mkdir "$B.lock" 2>/dev/null; do
    h=
    read -r h 2>/dev/null < "$B.lock/by" || true
    if [ "$h" = "$h0" ]; then i=$((i + 1)); else i=0; h0=$h; fi
    if [ $i -gt 50 ]; then
      if [ "$strict" = yes ] || [ "$2" = --files ] || [ "$filemode" = yes ]; then echo '잠금 확인 필요' >&2; exit 1; fi
      rm -rf "$B.lock"; i=0
    fi
    sleep 0.1
  done
  echo "$$ $now" > "$B.lock/by"
}
unlock() { rm -rf "$B.lock"; }
dump() { cat "$B" 2>/dev/null || true; }
# $T.want 의 파일 가운데 남과 안 겹치는 것을 쓰고($T.got), 겹치는 것을 $T.hit·$T.hitby 에 적는다. 바뀐 표는 $T.db
claim() {
  lock
  source_table=$B
  if [ ! -e "$B" ]; then source_table=/dev/null; fi
  : > "$T.got"; : > "$T.hit"; : > "$T.hitby"; : > "$T.db"
  P2S_CHECK=$cmd P2S_T=$1 P2S_W=$who awk -v BINMODE=3 -F '\t' -v me="$mf" -v now="$(date +%s)" -v base="$T" '
    function glob(p, x,   n, z, i, k) {
      if (!index(p, "*")) return 0
      n = split(p, z, "[*]")
      if (substr(x, 1, length(z[1])) != z[1]) return 0
      x = substr(x, length(z[1]) + 1)
      for (i = 2; i < n; i++) if (z[i] != "") { k = index(x, z[i]); if (!k) return 0; x = substr(x, k + length(z[i])) }
      return length(x) >= length(z[n]) && substr(x, length(x) - length(z[n]) + 1) == z[n]
    }
    function same(a, b) { if (ENVIRON["OS"] == "Windows_NT") { a=tolower(a); b=tolower(b) } return a == b || index(a, b "/") == 1 || index(b, a "/") == 1 || glob(a, b) || glob(b, a) }
    BEGIN { OFS = "\t" }
    FILENAME == ARGV[1] { row[++n] = $0; p[n] = $1; m[n] = $2; at[n] = $5; st[n] = $6; if ($2 == me && $6 == "work") task = $4; next }
    !dup[$0]++ {
      by = ""
      for (i = 1; i <= n; i++) if (m[i] != me && st[i] == "work" && same($0, p[i])) by = m[i]
      if (ENVIRON["P2S_CHECK"] == "check") {
        state="OPEN"
        for (i = 1; i <= n; i++) if (m[i] == me && st[i]=="work" && same($0,p[i])) state="MINE"
        preview[$0]=(by!="" ? "BUSY" : state)
      }
      if (by != "") { print $0 > (base ".hit"); print by > (base ".hitby") }
      else { print $0 > (base ".got"); mine[$0] = 1; add[++k] = $0 }
    }
    ENVIRON["P2S_CHECK"]=="check" {print preview[$0], $0}
    END {
      if (ENVIRON["P2S_CHECK"]=="check") exit
      if (ENVIRON["P2S_T"] != "") task = ENVIRON["P2S_T"]
      for (i = 1; i <= n; i++) {
        $0 = row[i]
        if (m[i] == me && st[i] == "work" && $4 != task) $4 = task
        if (m[i] == me && (p[i] in mine)) { $0 = p[i] "\t" me "\t" ENVIRON["P2S_W"] "\t" task "\t" (st[i] == "work" ? at[i] : now) "\twork"; delete mine[p[i]] }
        print > (base ".db")
      }
      for (i = 1; i <= k; i++) if (add[i] in mine) print add[i], me, ENVIRON["P2S_W"], task, now, "work" > (base ".db")
    }' "$source_table" "$T.want"
  if [ "$cmd" = check ]; then unlock; return; fi
  cp "$T.db" "$T.new"
  mv -f "$T.new" "$B"
  unlock
}
# del mine|all [done]: 줄을 지운다. done 이면 done 으로 바꿔 남긴다. 두 시간 지난 done 과, 도중에 죽은 명령이 남긴 임시 파일도 지운다
del() {
  find "$s" -maxdepth 1 -name 't[0-9]*.*' -mmin +120 -exec rm -f {} + 2>/dev/null || true
  if [ ! -s "$B" ]; then return 0; fi
  lock
  awk -v BINMODE=3 -F '\t' -v me="$mf" -v now="$(date +%s)" -v w="$1" -v keep="$2" '
    BEGIN { OFS = "\t" }
    $6 == "done" && now - $5 > 7200 { next }
    $6 == "work" && (w == "all" || $2 == me) { if (keep == "") next; $6 = "done"; $5 = now }
    { print }' "$B" > "$T.new"
  mv -f "$T.new" "$B"
  unlock
}
tidy() { if grep -q 'done$' "$B" 2>/dev/null; then lock; awk -v BINMODE=3 -F '\t' '$6 != "done"' "$B" > "$T.new"; mv -f "$T.new" "$B"; unlock; fi; }
paths() { awk -F '\t' -v me="$1" '$2 == me && $6 == "work" { print $1 }' "$T.db"; }
others() { dump > "$T.db"; awk -F '\t' -v me="$mf" '$2 != me && $6 == "work" && !s[$2]++ { print $2 }' "$T.db"; }
# 15분 안에 표시했거나 그 파일이 바뀌었으면 일하는 중이다
fresh() {
  x=$(awk -F '\t' -v me="$1" '$2 == me && $6 == "work" && $5 > t { t = $5 } END { print t + 0 }' "$T.db")
  if [ $((now - x)) -lt 900 ]; then return 0; fi
  paths "$1" | while IFS= read -r f; do
    case "$f" in '*') set -- . ;; *'*'*) set -- $f ;; *) set -- "$f" ;; esac
    find "$@" '(' -name .git -o -name .p2s -o -name node_modules ')' -prune -o -type f -mmin -15 -print 2>/dev/null | head -n 1
  done | grep -q .
}
tell() {
  awk -F '\t' -v me="$1" -v now="$now" '$2 == me && $6 == "work" { w = $3; k = $4; if (!t || $5 < t) t = $5; p = p $1 " " }
    END { printf "- %s \"%s\" %d분 전 표시: %s", w, k, (now - t) / 60, p }' "$T.db"
  if fresh "$1"; then echo; else echo "(멈춘 것 같다. 15분 넘게 고친 것이 없다. 스스로 풀지 말고 사용자에게 묻는다(주인이 허락하면 git p2s free --session $1 로 푼다). 물을 수 없으면 건드리지 않고 알린다)"; fi
}
# 끝난 파일은, 이어달리기를 쓰는 곳에서만 잠깐 남겨 다음 find 가 그 일을 사용자 것으로 보지 않게 한다
keep() { if [ -s "$v" ]; then echo done; fi; }
free() { del mine "$(keep)"; }
skips() { dump | awk -F '\t' -v me="$mf" '$2 != me { print $1 }'; }

case "$1" in
  check|busy|wait)
    cmd=$1
    if [ "$cmd" = check ] && [ "$2" != --files ]; then exit 1; fi
    shift
    t=
    strict=no
    sec=100
    if [ "$1" = --files ]; then
      strict=yes
      shift
      if [ "$me" = noname ] || [ "$#" -eq 0 ]; then echo "세션 ID와 파일 필요" >&2; exit 1; fi
      if [ "$cmd" = wait ]; then sec=${P2S_WAIT_SECONDS:-100}; case "$sec" in *[!0-9]*) exit 1 ;; esac; fi
    fi
    : > "$T.want"
    for a in "$@"; do
      f=$(rel "$a")
      if [ "$strict" = yes ]; then
        printf '%s\n' "$f" >> "$T.want"
        continue
      fi
      case "$a" in
        --) ;;
        *[!0-9]*|'')
          # wait에는 설명이 없다. 새 파일의 경로와 확장자는 공백보다 먼저 판단한다.
          if [ -e "$f" ] || [ "$cmd" = wait ] || printf '%s\n' "$a" | grep -Eq '^[^[:space:]]*[/\\]|\.[[:alnum:]_-]+$'; then printf '%s\n' "$f" >> "$T.want"
          else case "$f" in *[[:space:]]*) t=$(flat "$a") ;; *[./*]*) printf '%s\n' "$f" >> "$T.want" ;; *) t=$(flat "$a") ;; esac; fi ;;
        *) if [ $cmd = wait ]; then sec=$a; else printf '%s\n' "$f" >> "$T.want"; fi ;;
      esac
    done
    if [ -s "$T.want" ]; then
      if [ "$strict" = yes ]; then cp "$T.want" "$T.request"; fi
      i0=$now
      while :; do
        claim "$t"
        if [ "$cmd" = check ]; then rm -f "$T".*; exit 0; fi
        now=$(date +%s)
        if [ $cmd = busy ] || [ ! -s "$T.hit" ]; then break; fi
        live=
        sort -u "$T.hitby" > "$T.by"
        while IFS= read -r o; do if fresh "$o" 2>/dev/null; then live=1; fi; done < "$T.by"
        if [ -z "$live" ] || [ $((now - i0)) -ge "$sec" ]; then break; fi
        cp "$T.hit" "$T.want"
        sleep 3
      done
      if [ "$strict" = yes ]; then
        # Only report requested files, including earlier successes in a multi-file wait.
        paths "$mf" > "$T.mine"
        rc=0
        if [ -s "$T.hit" ]; then rc=3; fi
        awk 'FILENAME==ARGV[1] {mine[$0]=1; next}
             FILENAME==ARGV[2] {hit[$0]=1; next}
             ($0 in hit) {print "BUSY\t" $0; next}
             ($0 in mine) {print "OK\t" $0; next}
             {exit 1}' "$T.mine" "$T.hit" "$T.request"
        rm -f "$T".*
        exit "$rc"
      fi
      paths "$mf" > "$T.mine"
      if [ -s "$T.mine" ] && { [ -s "$T.got" ] || [ $cmd = wait ]; }; then
        if [ $cmd = wait ] && [ ! -s "$T.hit" ]; then echo "비었다. 다른 에이전트가 고쳤을 수 있으니 다시 읽고 고친다."; fi
        echo "표시함: $(tr '\n' ' ' < "$T.mine")(여기 없는 파일을 고치게 되면 먼저 다시 git p2s busy <파일>. 시험 파일도. 끝나면 git p2s free)"
      fi
      if [ -s "$T.hit" ]; then
        x=$(tr '\n' ' ' < "$T.hit")
        if [ $cmd = wait ]; then echo "아직 작업 중: $x"; else echo "겹침. 지금 고치지 않는다: $x"; fi
        sort -u "$T.hitby" | while IFS= read -r o; do tell "$o"; done
        args=$(awk '{if ($0 ~ /[^a-zA-Z0-9_.\/-]/) {if ($0 ~ /\047/) {print "<파일 경로>"; next}; print "\047" $0 "\047"} else print}' "$T.hit" | tr '\n' ' ')
        if [ $cmd = busy ]; then echo "겹치지 않는 일을 먼저 한다. 그다음 \`git p2s wait ${args% }\` 로 기다린다(비면 내 것으로 표시된다). 사용자가 기다리지 말고 피하라고 했으면 그 부분은 하지 않고 알린다."
        elif [ -z "$live" ]; then echo "멈춘 것 같아 더 기다리지 않는다. 그 파일은 고치지 않고 사용자에게 알린다(사용자가 풀라고 하면 git p2s free all)."
        else echo "더 기다리려면 같은 명령을 다시 부른다(모두 20분까지). 그래도 안 비면 그 파일은 고치지 않고 사용자에게 알린다."; fi
      fi
    else
      others > "$T.others"
      paths "$mf" > "$T.mine"
      if [ -s "$T.mine" ]; then echo "내가 표시한 것: $(tr '\n' ' ' < "$T.mine")"; fi
      if [ -s "$T.others" ]; then echo "== 다른 에이전트가 작업 중 =="; while IFS= read -r o; do tell "$o"; done < "$T.others"
        echo "고치기 전에 내 것을 표시한다: git p2s busy <고칠 파일들> \"<할 일>\". 겹치는 파일은 git p2s wait <파일들> 로 기다리면 비는 대로 내 것으로 표시된다."
      else echo "작업 중인 에이전트 없음"; fi
    fi

    if [ $cmd = busy ]; then
      # 표시를 안 하는 에이전트도 있다(지금 막 내가 표시한 파일은 표시 전에 바뀌었으면 알린다)
      touch "$T.got"
      awk -F '\t' -v me="$mf" -v i0="$now0" 'FILENAME == ARGV[1] { got[$0] = 1; next } !($2 == me && ($1 in got) && $5 >= i0) { print $1 }' "$T.got" "$T.db" > "$T.known"
      git -c core.quotepath=off ls-files -mo --exclude-standard | head -n 200 | while IFS= read -r f; do
        if [ "$f" != HANDOFF.md ] && ! grep -qxF -- "$f" "$T.known" && [ -n "$(find "$f" -mmin -10 2>/dev/null)" ]; then printf '%s ' "$f"; fi
      done > "$T.recent"
      if [ -s "$T.recent" ]; then echo "표시 없이 10분 안에 바뀐 파일(내가 고친 것이 아니면 누가 고치는 중일 수 있다): $(cat "$T.recent")"; fi
    fi
    rm -f "$T".*
    exit 0 ;;
  free)
    if [ "$2" = --files ]; then
      filemode=yes
      shift 2
      if [ "$me" = noname ] || [ "$#" -eq 0 ]; then exit 1; fi
      for a do rel "$a"; done > "$T.want"
      lock
      touch "$B"
      rc=0
      awk -F '\t' -v me="$mf" '
        NR==FNR {drop[$0]=1; next}
        $2==me && $6=="work" && ($1 in drop) {seen[$1]=1; next}
        {print}
        END {for (p in drop) if (!(p in seen)) exit 4}
      ' "$T.want" "$B" > "$T.new" || rc=$?
      if [ "$rc" = 0 ]; then mv -f "$T.new" "$B" || rc=1; fi
      unlock
      if [ "$rc" = 0 ]; then awk '{print "FREE\t" $0}' "$T.want"
      else echo '해제 실패. 내 작업 표시와 경로를 확인하세요.' >&2; fi
      rm -f "$T.want" "$T.new"
      [ "$rc" = 0 ] || exit "$rc"
      exit 0
    fi
    if [ "$2" = all ]; then del all "$(keep)"; echo "작업 중 표시를 모두 풂"
    else free; echo "내 작업 중 표시를 풂"; fi
    rm -f "$T".*
    exit 0 ;;
  busy-on)
    # 동시에 일시킬 때만: AGENTS.md(Codex·OpenCode)와 CLAUDE.md(Claude Code)에 한 줄을 더한다. 이미 있는 글은 그대로 두고 표시한 블록만 더한다
    BS='<!-- p2s-busy:start -->'; BE='<!-- p2s-busy:end -->'
    bl='다른 에이전트가 같은 폴더에서 일할 수 있다. 파일을 고치기 전에 `git p2s busy <고칠 파일들> "<할 일>"` 을 하고 나온 대로 한다(겹친다고 나오면 그 파일은 고치지 않고 `git p2s wait <파일>` 로 기다린 뒤 다시 읽는다). 다 하면 `git p2s free`.'
    for f in AGENTS.md CLAUDE.md; do
      if [ -L "$f" ]; then echo "건너뜀: $f 는 바로가기라 건드리지 않는다"; continue; fi
      if [ ! -f "$f" ]; then
        printf '%s\n%s\n%s\n' "$BS" "$bl" "$BE" > "$f"; echo "$f" >> "$s/busyfiles"; echo "만듦: $f"; continue
      fi
      if grep -qF "$BS" "$f"; then echo "이미 있음: $f"; continue; fi
      e=$(printf '\n_'); e=${e%_}; if [ "$(tr -cd '\r' < "$f" | wc -c)" -gt 0 ]; then e=$(printf '\r\n_'); e=${e%_}; fi
      if [ -s "$f" ] && [ -n "$(tail -c 1 "$f" | tr -d '\n')" ]; then printf '%s' "$e" >> "$f"; echo "$f" >> "$s/busynl"; fi
      { printf '%s' "$e"; printf '%s%s' "$BS" "$e"; printf '%s%s' "$bl" "$e"; printf '%s%s' "$BE" "$e"; } >> "$f"
      echo "더함: $f"
    done
    echo "켬. 이미 열려 있는 대화는 AGENTS.md·CLAUDE.md 를 다시 읽지 않으니 새로 연 대화부터 지킨다. 이 두 파일의 이 블록은 커밋하지 않는다. 끝나면 git p2s busy-off"
    exit 0 ;;
  busy-off)
    BS='<!-- p2s-busy:start -->'; BE='<!-- p2s-busy:end -->'
    for f in AGENTS.md CLAUDE.md; do
      if [ -L "$f" ] || [ ! -f "$f" ] || ! grep -qF "$BS" "$f"; then continue; fi
      awk -v BINMODE=3 -v S="$BS" -v E="$BE" '
        index($0, S) { skip = 1; if (n > 0 && out[n] ~ /^\r?$/) n--; next }
        skip && index($0, E) { skip = 0; next }
        !skip { out[++n] = $0 }
        END { for (i = 1; i <= n; i++) print out[i] }' "$f" > "$s/busy.tmp"
      if grep -qxF "$f" "$s/busynl" 2>/dev/null; then
        z=$(wc -c < "$s/busy.tmp"); head -c $((z - 1)) "$s/busy.tmp" > "$s/busy.tmp2"; mv "$s/busy.tmp2" "$s/busy.tmp"
      fi
      if grep -qxF "$f" "$s/busyfiles" 2>/dev/null && [ -z "$(tr -d ' \r\n\t' < "$s/busy.tmp")" ]; then rm -f "$f"; echo "지움: $f(우리가 만든 것)"
      else cat "$s/busy.tmp" > "$f"; echo "블록만 뺌: $f"; fi
    done
    rm -f "$s/busy.tmp" "$s/busy.tmp2" "$s/busyfiles" "$s/busynl"
    echo "껐다. 열려 있는 대화는 이미 읽었으니 그 대화에서는 계속 지킬 수 있다"
    exit 0 ;;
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
    if [ "$1" = --done ]; then
      shift
      if [ ! -s "$s/done.tsv" ]; then echo "끝낸 일 누계 없음"; exit 0; fi
      if [ -n "$1" ]; then r=$(grep -iF -- "$1" "$s/done.tsv" || true); if [ -n "$r" ]; then echo "$r" | tail -n 10; else echo "맞는 끝낸 일 없음"; fi
      else tail -n 10 "$s/done.tsv"; fi
      exit 0
    fi
    if [ -z "$(all_log | head -n 1)" ]; then echo "지난 기록 없음"; exit 0; fi
    if [ "$1" = --all ]; then all_log; exit 0; fi
    show_log "$@"
    exit 0 ;;
  start|finish|find|record|user|clear|handoff|feedback|end|pass) ;;
  *) echo "usage: git p2s setup|start|finish|find|record|user|clear|handoff|feedback|end|pass|note|log|busy|wait|free|busy-on|busy-off" >&2; exit 2 ;;
esac

# start 가 보여 준 번호(todo[1]:)를 그대로 옮겨 적었으면 되돌린다
if [ -f HANDOFF.md ] && grep -q '^todo\[[0-9]*\]: ' HANDOFF.md; then
  awk -v BINMODE=3 '{ sub(/^todo\[[0-9]*\]: /, "todo: "); print }' HANDOFF.md > "$h.tmp"
  cat "$h.tmp" > HANDOFF.md
  rm -f "$h.tmp"
fi

# 개선 기록: 막힌 일, 틀린 일, 고친 일을 .p2s/feedback.tsv 에 한 줄씩 쌓는다(날짜, 세션, 내용). 개선점 검토는 이 파일만 읽으면 된다
fb() { printf '%s\t%s\t%s\n' "$(date +%Y-%m-%d)" "$who" "$1" >> "$s/feedback.tsv"; }
# 끝낸 일 누계: HANDOFF 에서 밀려났거나 끝낸 todo 를 날짜·누가·종류(done|todo)·내용 한 줄로 쌓는다. 시작할 때는 줄 수만 보여 준다
rec() { printf '%s\t%s\t%s\t%s\n' "$(date +%Y-%m-%d)" "$who" "$1" "$2" >> "$s/done.tsv"; }
if [ "$1" = feedback ]; then
  if [ -z "$2" ]; then if [ -s "$s/feedback.tsv" ]; then cat "$s/feedback.tsv"; else echo "개선 기록 없음"; fi; exit 0; fi
  shift
  x=$(flat "$*")
  if contact "$x"; then echo "하지 않음. 연락처로 보이는 것이 있다. 빼고 다시 한다."; exit 0; fi
  fb "$x"; echo "개선 기록함"; exit 0
fi

# pass: 다음 사람에게 할 일을 직접 적어 넘긴다. 내 작업 표시를 풀고, todo 한 줄과 scope 파일을 HANDOFF.md 에 적는다(done 은 옛 판 그대로)
#   git p2s pass "<다음 할 일 | 사양>" [고칠 수 있는 파일 ...]
if [ "$1" = pass ]; then
  t=$(flat "$2")
  if [ -z "$t" ]; then echo "usage: git p2s pass \"<다음 할 일 | 사양>\" [고칠 수 있는 파일 ...]" >&2; exit 2; fi
  shift 2
  sc=$(flat "$*")
  free
  echo "작업 중 표시를 풀었다"
  if contact "$t $sc"; then echo "할 일이나 파일 이름에 연락처로 보이는 것이 있다. HANDOFF.md 는 쓰지 않았다."; exit 0; fi
  if [ ! -f HANDOFF.md ] || ! head -n 1 HANDOFF.md | tr -d '\r' | grep -q '^mode: '; then echo "HANDOFF.md 가 없거나 옛 형식이라 쓰지 않았다. relay 6번 뒤에 다시 한다."; exit 0; fi
  tr -d '\r' < HANDOFF.md > "$s/pass.old"
  {
    grep '^mode: ' "$s/pass.old" | head -n 1 || true
    if [ -n "$sc" ]; then printf 'scope: %s\n' "$sc"; else grep '^scope: ' "$s/pass.old" || true; fi
    grep '^done: ' "$s/pass.old" || true
    printf 'todo: %s\n' "$t"
  } > "$s/pass.draft"
  rm -f "$s/pass.old"
  set -- handoff "$s/pass.draft"
fi

# end: 끝낼 때 한 번. 내 작업 표시를 풀고, 한 일 한 줄을 HANDOFF.md 의 done 에 넣어 handoff 로 넘긴다
#   git p2s end "<한 일 한 줄>"
if [ "$1" = end ]; then
  x=$(flat "$2")
  free
  echo "작업 중 표시를 풀었다"
  if [ -z "$x" ]; then echo "한 일을 적지 않아 HANDOFF.md 는 그대로 둔다. 다음에는 git p2s end \"<한 일 한 줄>\" 로 한다."; exit 0; fi
  if contact "$x"; then echo "한 일 줄에 연락처로 보이는 것이 있다. HANDOFF.md 는 쓰지 않았다."; exit 0; fi
  if [ ! -f HANDOFF.md ] || ! head -n 1 HANDOFF.md | tr -d '\r' | grep -q '^mode: '; then echo "HANDOFF.md 가 없거나 옛 형식이라 쓰지 않았다. relay 6번 뒤에 다시 한다."; exit 0; fi
  # git p2s end "<한 일>" --finish 1 2 : start 가 보여 준 todo 번호 중 끝낸 것. 번호가 없으면 todo 는 그대로 둔다
  : > "$s/end.finish"
  if [ $# -ge 2 ]; then shift 2; fi
  for a in "$@"; do case "$a" in ''|*[!0-9]*) ;; *) echo "$a" >> "$s/end.finish" ;; esac; done
  tr -d '\r' < HANDOFF.md > "$s/end.old"
  {
    grep '^mode: ' "$s/end.old" | head -n 1 || true
    grep '^scope: ' "$s/end.old" || true
    grep '^done: ' "$s/end.old" || true
    printf 'done: %s\n' "$x"
  } > "$s/end.draft"
  rm -f "$s/end.old"
  if [ -s "$s/end.finish" ]; then mv "$s/end.finish" "$s/todo.skip"; else rm -f "$s/end.finish"; fi
  set -- handoff "$s/end.draft"
fi

# handoff: 넘기기 기록은 코드가 쓴다. 에이전트는 새 줄만 든 초안 파일을 준다
#   git p2s handoff <초안 파일>
# 초안: mode done todo scope (+ 새 protect stale ask check). 기존 protect stale ask check todo 는 코드가 옮긴다.
# done 은 초안의 최근 5줄만 남긴다. 60줄 4KB 를 넘으면 쓰지 않고 멈춘다. 옛 일지 형식이면 멈춘다.
if [ "$1" = handoff ]; then
  d="$2"
  if [ -z "$d" ] || [ ! -f "$d" ]; then echo "usage: git p2s handoff <초안 파일>" >&2; exit 2; fi
  # end 가 끝낸 todo 번호를 todo.skip 에 남겼으면 이번 넘기기에서만 쓰고 바로 지운다(거부돼도 남지 않게)
  sk=" $( { cat "$s/todo.skip" 2>/dev/null || true; } | tr '\n' ' ')"; rm -f "$s/todo.skip"
  tr -d '\r' < "$d" > "$s/handoff.draft"
  if grep -qvE '^(mode|done|todo|scope|protect|stale|ask|check): |^$' "$s/handoff.draft"; then
    echo "초안에 허용되지 않은 줄이 있다(mode done todo scope protect stale ask check 만 쓴다). 고쳐서 다시 한다."; fb "넘기기 거부: 허용되지 않은 줄"; rm -f "$s/handoff.draft"; exit 3
  fi
  if ! grep -q '^mode: ' "$s/handoff.draft"; then echo "초안에 mode: 줄이 없다."; rm -f "$s/handoff.draft"; exit 3; fi
  if contact "$(cat "$s/handoff.draft")"; then echo "하지 않음. 연락처로 보이는 것이 있다. 빼고 다시 한다."; rm -f "$s/handoff.draft"; exit 0; fi
  : > "$s/handoff.old"
  if [ -f HANDOFF.md ]; then
    if ! head -n 1 HANDOFF.md | tr -d '\r' | grep -q '^mode: '; then echo "HANDOFF.md 가 옛 일지 형식이다. relay 6번으로 옮긴 뒤 다시 한다."; fb "넘기기 거부: 옛 일지 형식"; rm -f "$s/handoff.draft"; exit 3; fi
    cp HANDOFF.md "$s/handoff.prev"
    tr -d '\r' < HANDOFF.md > "$s/handoff.old"
  fi
  {
    # set -e 가 켜져 있어서, 맞는 줄이 없는 grep 마다 || true 를 붙인다
    grep '^mode: ' "$s/handoff.draft" | head -n 1 || true
    grep '^scope: ' "$s/handoff.draft" || true
    grep '^done: ' "$s/handoff.draft" | tail -n 5 || true
    grep '^todo: ' "$s/handoff.draft" || true
    awk -v sk="$sk" '/^todo: / { n++; if (!index(sk, " " n " ")) print }' "$s/handoff.old" || true
    grep -E '^(protect|stale|ask): ' "$s/handoff.draft" || true
    grep -E '^(protect|stale|ask): ' "$s/handoff.old" || true
    grep -E '^check: ' "$s/handoff.draft" || true
    grep -E '^check: ' "$s/handoff.old" | grep -v '^check: *없음' || true
  } | awk '!seen[$0]++' > "$s/handoff.body"
  if ! grep -q '^check: ' "$s/handoff.body"; then echo 'check: 없음' >> "$s/handoff.body"; fi
  # "큰 데이터" 절은 줄 종류가 없으므로 옛 판에서 그 줄부터 끝까지 그대로 옮긴다(P2S 가 기록하지 않는다는 안내를 잃지 않게)
  if grep -q '^큰 데이터' "$s/handoff.old"; then
    printf '\n' >> "$s/handoff.body"
    awk 'f || /^큰 데이터/ { f = 1; print }' "$s/handoff.old" >> "$s/handoff.body"
  fi
  n=$(wc -l < "$s/handoff.body"); b=$(wc -c < "$s/handoff.body")
  if [ "$n" -gt 60 ] || [ "$b" -gt 4096 ]; then echo "넘는다: ${n}줄 ${b}바이트(60줄 4KB 이하). 초안의 done 을 줄이거나 todo 를 나눈다. 보호·확인 줄은 줄이지 않는다. 쓰지 않았다."; fb "넘기기 거부: ${n}줄 ${b}바이트 초과"; rm -f "$s/handoff.draft" "$s/handoff.old" "$s/handoff.body"; exit 3; fi
  cat "$s/handoff.body" > HANDOFF.md
  # 밀려난 done(초안의 최근 5줄 밖, 또는 초안에 빠진 옛 done)과 끝낸 todo 를 누계에 옮긴다
  grep '^done: ' "$s/handoff.draft" | sed 's/^done: //' > "$s/done.new" || true
  grep '^done: ' "$s/handoff.old" | sed 's/^done: //' > "$s/done.oldl" || true
  { awk '{ a[NR] = $0 } END { for (i = 1; i <= NR - 5; i++) print a[i] }' "$s/done.new"; while IFS= read -r l; do if ! grep -qxF -- "$l" "$s/done.new"; then printf '%s\n' "$l"; fi; done < "$s/done.oldl"; } | while IFS= read -r l; do if [ -n "$l" ]; then rec done "$l"; fi; done
  awk -v sk="$sk" '/^todo: / { n++; if (index(sk, " " n " ")) print substr($0, 7) }' "$s/handoff.old" | while IFS= read -r l; do if [ -n "$l" ]; then rec todo "$l"; fi; done
  if [ -n "$(echo $sk)" ]; then echo "끝낸 todo 를 누계로 옮겼다(번호: $(echo $sk))"; fi
  rm -f "$s/handoff.draft" "$s/handoff.old" "$s/handoff.body" "$s/done.new" "$s/done.oldl"
  echo "HANDOFF.md 를 적었다: ${n}줄 ${b}바이트. 보호·낡음·확인·결정 줄은 코드가 옮겼다. 이전 판: .p2s/handoff.prev"
  exit 0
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
here=$(wpwd)
GIT_ALTERNATE_OBJECT_DIRECTORIES=$(cd "$c" && wpwd)/objects
GIT_OBJECT_DIRECTORY=$here/$s/objects
GIT_INDEX_FILE=$here/$s/index
export GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_OBJECT_DIRECTORY GIT_INDEX_FILE
mkdir -p "$s/objects"

if [ "$1" = clear ]; then
  free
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
  if [ ! -f "$T.skip" ]; then
    skips > "$T.skip"
  fi
  x=$1
  y=$2
  set -- . ':(exclude)HANDOFF.md' ':(exclude,glob)**/skills/p2s-agents-coordinator/**' ':(exclude)skills-lock.json'
  while IFS= read -r f; do set -- "$@" ":(exclude)$f"; done < "$T.skip"
  # busy-on 이 더한 블록만 바뀐 AGENTS.md·CLAUDE.md 는 사용자 수정이 아니다(블록 밖이 바뀌었으면 그대로 보여 준다)
  git -c core.quotepath=off diff-tree -r -p -U0 "$x" "$y" -- "$@" | awk -v BINMODE=3 '
    function flush() { if (n > 0 && !(sec && !other)) printf "%s", buf; buf = ""; n = 0 }
    /^diff --git / { flush(); n = 1; buf = $0 "\n"; sec = ($0 ~ / b\/(AGENTS|CLAUDE)\.md\r?$/); other = 0; next }
    { buf = buf $0 "\n"; n++; l = $0; sub(/\r$/, "", l)
      if (sec && l ~ /^[+-]/ && l !~ /^(\+\+\+|---)/) { t = substr(l, 2); if (t !~ /^[ \t]*$/ && t !~ /p2s-busy:(start|end)/ && t !~ /git p2s busy <고칠 파일들>/) other = 1 } }
    END { flush() }'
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
      if [ -f HANDOFF.md ]; then echo "== HANDOFF.md (todo 번호는 end --finish 에 쓴다) =="; todos 1; else echo "HANDOFF.md 없음. 처음 시작이면 이 일의 인계 초안을 적어 git p2s handoff <초안 파일> 로 만든다(mode, scope, done, todo 줄만 쓴다)."; fi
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
      others > "$T.others"
      if [ -s "$T.others" ]; then
        echo "== 다른 에이전트가 작업 중. 이 파일들은 지금 고치지 않는다(\`git p2s wait <파일>\` 로 기다리거나, 피해서 하고 알린다) =="
        while IFS= read -r o; do tell "$o"; done < "$T.others"
        # 주인이 끄고 나갔는지 묻는다. 표시가 10분 안이면 동시작업 가능성, 넘으면 끈 것일 수 있다. 푸는 것은 주인이 '아니요'라고 답한 뒤에만 한다
        while IFS= read -r o; do
          ot=$(awk -F '\t' -v me="$o" '$2 == me && $6 == "work" { if (!ot || $5 < ot) ot = $5 } END { print ot + 0 }' "$T.db")
          if [ $((now - ot)) -lt 600 ]; then
            printf '%s\n' "== 사용자에게 묻는다($o, 표시 10분 안): '혹시 동시작업 중인가요?' 네 → 이 파일들은 건드리지 않고 다른 일을 하거나 나중에 다시 start 한다. 아니요 → 아래 아니요 절차로 옛 표시를 풀고 이어 간다. =="
          else
            printf '%s\n' "== 사용자에게 묻는다($o, 표시 10분 넘음): '작업 중인가요?' 아니요 → 아래 아니요 절차. 네 → 한 번 더 묻는다: '지금 다른 에이전트가 켜져 있나요, 아니면 다른 에이전트에서 이어서 하나요?' 켜져 있음/이어서 함 → 이 파일들은 건드리지 않고 그쪽이 끝난 뒤 다시 start. 둘 다 아님/모름 → 아무것도 바꾸지 않고 멈춰 주인에게 묻는다. 질문은 두 번까지. =="
          fi
          printf '%s\n' "  아니요 절차($o): 사용자가 아니라고 답한 뒤에만 git p2s free --session $o 로 옛 표시를 푼다. 그다음 git status 와 HANDOFF scope 를 대조해, 사용자가 고친 것이 분명하면 git p2s user <파일> '<그 줄 글>' 로 남기고 이어 간다."
        done < "$T.others"
      fi
      # 고칠 수 있는 파일(scope)은 보여 주기만 한다. 작업 표시는 고치기 직전에 busy 로 직접 붙인다(start 가 자동으로 붙이지 않는다)
      if [ -f HANDOFF.md ] && grep -q '^mode: work' HANDOFF.md; then
        sc=$(tr -d '\r' < HANDOFF.md | sed -n 's/^scope: *//p' | tr '\n' ' ')
        if [ -n "$sc" ]; then echo "== 고칠 수 있는 파일(scope) =="; echo "$sc"; echo "고치기 전에 git p2s busy <파일> \"<할 일>\" 로 표시한다."; fi
      fi
      if [ -n "$st" ]; then echo "== git status =="; printf '%s\n' "$st"; fi
      shift
      if [ -n "$(all_log | head -n 1)" ]; then echo "== 지난 결정(따른다) =="; show_log "$@"; fi
      if [ -s "$s/done.tsv" ]; then echo "끝낸 일 누계 $(wc -l < "$s/done.tsv" | tr -d ' ')줄: git p2s log --done <낱말> 로 찾는다"; fi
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
    if [ -s "$T.skip" ]; then echo "다른 에이전트가 고치는 파일은 뺌: $(sort -u "$T.skip" | tr '\n' ' ')"; fi
    free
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
tidy
rm -f "$T".*
