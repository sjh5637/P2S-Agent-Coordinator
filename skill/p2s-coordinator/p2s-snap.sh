#!/bin/sh
# p2s-snap: 사용자가 손으로 고친 것 찾기, 지난 결정 적고 찾기. 어느 셸에서든 git 이 함께 주는 sh 로 돈다.
#   처음 한 번:  git -c "alias.s=!sh '<스킬 폴더>/p2s-snap.sh'" s setup
#   그 뒤:       git p2s find|record|clear|note|log
# setup  = 이 스크립트를 .git 안에 복사하고 이 저장소에 git p2s 를 만든다(커밋·가지·작업 파일은 건드리지 않는다)
# find   = 지난 기록 뒤 바뀐 것(HANDOFF.md 빼고)을 사용자 것으로 모아 두고, 모은 것을 모두 보여 준 뒤 새로 기록
# record = 지금 상태를 기록. 이번 답에서 find 를 건너뛰었으면 그 사이 바뀐 것을 '확인 안 된 변경'으로 남기고 알린다
# clear  = 모은 것을 비움(넘겨서 protect 에 적은 뒤). 그 사이 새로 적은 결정을 보여 준다
# note   = git p2s note "주제: 정한 것. 까닭: …"  사용자가 정한 것을 지난 기록에 한 줄 더한다
# log    = git p2s log <낱말> <낱말>  지난 기록에서 드문 낱말이 맞은 줄부터 8줄과 주제 목록(결정이 20개 이하면 결정을 모두). --all 이면 모두
# HANDOFF.md 의 done 은 5줄을 넘거나 지워지면 find·record·clear 가 지난 기록으로 옮긴다
set -e
c=$(git rev-parse --git-common-dir)
if [ "$1" = setup ]; then
  if [ ! "$0" -ef "$c/p2s-snap.sh" ]; then cp "$0" "$c/p2s-snap.sh"; fi
  git config alias.p2s '!sh "$(git rev-parse --git-common-dir)/p2s-snap.sh"'
  # 프로젝트에 설치한 이 스킬이 커밋에 섞이지 않게 한다(이 컴퓨터의 .git 에만 적는다)
  x='**/skills/p2s-coordinator'
  mkdir -p "$c/info"
  if ! grep -qxF "$x" "$c/info/exclude" 2>/dev/null; then printf '\n%s\n' "$x" >> "$c/info/exclude"; fi
  echo "git p2s 준비됨"
  exit 0
fi
u=$(git rev-parse --git-path p2s-user.diff)
q=$(git rev-parse --git-path p2s-unsure.diff)
m=$(git rev-parse --git-path p2s-found)
h=$(git rev-parse --git-path p2s-handoff)
n=$(git rev-parse --git-path p2s-new)
l=$(git config p2s.log || echo "$c/p2s-log.md")
today=$(date +%Y-%m-%d)

case "$1" in
  note)
    shift
    s=$(printf '%s ' "$@" | tr '\r\n\t' '   ' | sed 's/  */ /g; s/^ //; s/ $//')
    case "$s" in
      ?*:\ ?*) ;;
      *) echo '적지 않음. 주제를 앞에 쓴다: git p2s note "주제: 정한 것. 까닭: …"'; exit 0 ;;
    esac
    if printf '%s\n' "$s" | grep -qE '[0-9]{2,4}-[0-9]{3,4}-[0-9]{4}|[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[A-Za-z]'; then
      echo "적지 않음. 연락처로 보이는 것이 있다. 빼고 다시 적는다."; exit 0
    fi
    # 원문은 저장하지 않고 어느 대화인지만 남긴다
    if [ -n "$OPENCODE_SESSION_ID" ]; then w=" [opencode $OPENCODE_SESSION_ID]"
    elif [ -n "$CLAUDE_CODE_SESSION_ID" ]; then w=" [claude $(printf %.8s "$CLAUDE_CODE_SESSION_ID")]"
    elif [ -n "$CODEX_THREAD_ID" ]; then w=" [codex $(printf %.13s "$CODEX_THREAD_ID")]"
    else w=""; fi
    mkdir -p "$(dirname "$l")"
    printf '%s\n' "- $today $s$w" >> "$l"
    printf '%s\n' "- $s" >> "$n"
    echo "적음: $s"
    exit 0 ;;
  log)
    shift
    if [ ! -s "$l" ]; then echo "지난 기록 없음"; exit 0; fi
    if [ "$1" = --all ]; then cat "$l"; exit 0; fi
    P2S_Q=$(printf '%s ' "$@" | tr '_/,.()' '      ') awk '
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
      }' "$l"
    exit 0 ;;
  find|record|clear) ;;
  *) echo "usage: git p2s setup|find|record|clear|note|log" >&2; exit 2 ;;
esac

# 지워지거나 묶인 done, 5줄을 넘은 done 을 지난 기록으로 옮긴다
keep_done() {
  mkdir -p "$(dirname "$l")"
  printf '%s\n' "$1" | while IFS= read -r x; do
    if [ -n "$x" ] && ! grep -qF -- " (한 일) $x" "$l" 2>/dev/null; then printf '%s\n' "- $today (한 일) $x" >> "$l"; fi
  done
}
if [ -f HANDOFF.md ]; then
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

if [ "$1" = clear ]; then
  rm -f "$u" "$q"
  if [ -s "$n" ]; then echo "새로 적은 결정 $(wc -l < "$n" | tr -d ' ')개(사용자에게 보여 준다):"; cat "$n"; rm -f "$n"; fi
  exit 0
fi
GIT_INDEX_FILE=$(git rev-parse --git-path p2s-index)
export GIT_INDEX_FILE
# 지난 기록과 견주기. HANDOFF.md 와 이 스킬(설치·갱신된 것)은 사용자 수정으로 보지 않는다
changed() {
  git diff-tree -r -p refs/worktree/p2s-snap "$t" -- . ':(exclude)HANDOFF.md' ':(exclude).p2s' \
    ':(exclude,glob)**/skills/p2s-coordinator/**' ':(exclude)skills-lock.json'
}
git add -A 2>/dev/null
t=$(git write-tree)
have=0
if git rev-parse -q --verify refs/worktree/p2s-snap >/dev/null; then have=1; fi
if [ "$1" = find ]; then
  if [ $have = 1 ]; then
    changed >> "$u"
  fi
  if [ -s "$u" ]; then echo "== 사용자가 고친 것 =="; cat "$u"; else echo "사용자가 고친 것 없음"; fi
  if [ -s "$q" ]; then echo "== 확인 안 된 변경(find 를 건너뛴 답에서 바뀐 것). 내가 한 것이 아니면 사용자 것 =="; cat "$q"; fi
  if [ -s "$l" ]; then echo "지난 기록 $(wc -l < "$l" | tr -d ' ')개: 일을 시작하기 전에 \`git p2s log <할 일의 낱말> <낱말>\` 로 관련된 옛 결정을 본다."; fi
  : > "$m"
else
  if [ $have = 1 ] && [ ! -f "$m" ]; then
    d=$(changed)
    if [ -n "$d" ]; then
      printf '%s\n' "$d" >> "$q"
      echo "!! 이번 답을 시작할 때 find 를 하지 않았다. 지난 기록 뒤 바뀐 것은 아래와 같다. 이 중 내가 이번 답에서 고치지 않은 것은 사용자가 고친 것이다:"
      printf '%s\n' "$d"
    fi
  fi
  rm -f "$m"
  echo "기록함. 다음 답을 시작할 때는 먼저 find 를 한다."
fi
git update-ref refs/worktree/p2s-snap "$t"
