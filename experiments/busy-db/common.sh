# 작업 중 표시. 한 줄(행)이 파일 하나의 상태다: 파일, 누가, 이름, 할 일, 시각, 상태(work 고치는 중 / done 끝났지만 다음 기록까지 남김)
# 고치기 시작하면 쓰고 끝나면 지운다
T=$s/t$$
wpwd() { pwd -W 2>/dev/null || pwd; }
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
#STORE#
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
  if fresh "$1"; then echo; else echo "(멈춘 것 같다. 15분 넘게 고친 것이 없다. 스스로 풀지 말고 사용자에게 묻는다. 물을 수 없으면 건드리지 않고 알린다)"; fi
}
# 끝난 파일은, 이어달리기를 쓰는 곳에서만 잠깐 남겨 다음 find 가 그 일을 사용자 것으로 보지 않게 한다
keep() { if [ -s "$v" ]; then echo done; fi; }
free() { del mine "$(keep)"; }
skips() { dump | awk -F '\t' -v me="$mf" '$2 != me { print $1 }'; }

case "$1" in
  busy|wait)
    cmd=$1
    shift
    t=
    sec=100
    : > "$T.want"
    for a in "$@"; do
      f=$(rel "$a")
      case "$a" in
        --) ;;
        *[!0-9]*|'')
          if [ -e "$f" ]; then printf '%s\n' "$f" >> "$T.want"
          else case "$f" in *[[:space:]]*) t=$(flat "$a") ;; *[./*]*) printf '%s\n' "$f" >> "$T.want" ;; *) t=$(flat "$a") ;; esac; fi ;;
        *) if [ $cmd = wait ]; then sec=$a; else printf '%s\n' "$f" >> "$T.want"; fi ;;
      esac
    done
    if [ -s "$T.want" ]; then
      i0=$now
      while :; do
        claim "$t"
        now=$(date +%s)
        if [ $cmd = busy ] || [ ! -s "$T.hit" ]; then break; fi
        if [ -n "$EACH" ] && [ -s "$T.got" ]; then break; fi
        live=
        sort -u "$T.hitby" > "$T.by"
        while IFS= read -r o; do if fresh "$o" 2>/dev/null; then live=1; fi; done < "$T.by"
        if [ -z "$live" ] || [ $((now - i0)) -ge "$sec" ]; then break; fi
        cp "$T.hit" "$T.want"
        sleep 3
      done
      paths "$mf" > "$T.mine"
      if [ -s "$T.mine" ] && { [ -s "$T.got" ] || [ $cmd = wait ]; }; then
        if [ $cmd = wait ] && [ ! -s "$T.hit" ]; then echo "비었다. 다른 에이전트가 고쳤을 수 있으니 다시 읽고 고친다."
        elif [ $cmd = wait ] && [ -n "$EACH" ] && [ -s "$T.got" ]; then echo "먼저 빈 것: $(tr '\n' ' ' < "$T.got")다시 읽고 고친다. 나머지는 그다음에 다시 기다린다."; fi
        echo "표시함: $(tr '\n' ' ' < "$T.mine")(여기 없는 파일을 고치게 되면 먼저 다시 git p2s busy <파일>. 시험 파일도. 끝나면 git p2s free)"
      fi
      if [ -s "$T.hit" ]; then
        x=$(tr '\n' ' ' < "$T.hit")
        if [ $cmd = wait ]; then echo "아직 작업 중: $x"; else echo "겹침. 지금 고치지 않는다: $x"; fi
        sort -u "$T.hitby" | while IFS= read -r o; do tell "$o"; done
        if [ $cmd = busy ]; then echo "겹치지 않는 일을 먼저 한다. 그다음 \`git p2s wait ${x% }\` 로 기다린다(비면 내 것으로 표시된다). 사용자가 기다리지 말고 피하라고 했으면 그 부분은 하지 않고 알린다."
        elif [ -n "$EACH" ] && [ -s "$T.got" ]; then :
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
    if [ "$2" = all ]; then del all "$(keep)"; echo "작업 중 표시를 모두 풂"
    elif [ -n "$EACH" ] && [ -n "$2" ]; then
      shift
      for a in "$@"; do rel "$a"; done > "$T.want"
      del some "$(keep)"
      dump > "$T.db"
      paths "$mf" > "$T.mine"
      if [ -s "$T.mine" ]; then echo "지움. 아직 내 것: $(tr '\n' ' ' < "$T.mine")"; else echo "지움. 내 표시가 모두 없다"; fi
    else free; echo "내 작업 중 표시를 풂"; fi
    rm -f "$T".*
    exit 0 ;;
