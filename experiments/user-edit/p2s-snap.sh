#!/bin/sh
# p2s-snap (방식 4 후보): 손으로 고친 것 찾기. 어느 셸에서든 git 이 함께 주는 sh 로 돈다:
#   git -c 'alias.p2s=!sh <스킬 폴더>/p2s-snap.sh' p2s find|record|clear
# find   = 지난 기록 뒤 바뀐 것(HANDOFF.md 빼고)을 사용자 것으로 모아 두고, 모은 것을 모두 보여 준 뒤 새로 기록
# record = 지금 상태를 기록. 이번 답에서 find 를 건너뛰었으면 그 사이 바뀐 것을 '확인 안 된 변경'으로 남기고 알린다
# clear  = 모은 것을 비움(넘겨서 protect 에 적은 뒤)
set -e
GIT_INDEX_FILE=$(git rev-parse --git-path p2s-index)
export GIT_INDEX_FILE
u=$(git rev-parse --git-path p2s-user.diff)
q=$(git rev-parse --git-path p2s-unsure.diff)
m=$(git rev-parse --git-path p2s-found)
case "$1" in
  clear) rm -f "$u" "$q"; exit 0 ;;
  find|record) ;;
  *) echo "usage: p2s-snap find|record|clear" >&2; exit 2 ;;
esac
git add -A 2>/dev/null
t=$(git write-tree)
have=0
if git rev-parse -q --verify refs/worktree/p2s-snap >/dev/null; then have=1; fi
if [ "$1" = find ]; then
  if [ $have = 1 ]; then
    git diff-tree -r -p refs/worktree/p2s-snap "$t" -- . ':(exclude)HANDOFF.md' >> "$u"
  fi
  if [ -s "$u" ]; then echo "== 사용자가 고친 것 =="; cat "$u"; else echo "사용자가 고친 것 없음"; fi
  if [ -s "$q" ]; then echo "== 확인 안 된 변경(find 를 건너뛴 답에서 바뀐 것). 내가 한 것이 아니면 사용자 것 =="; cat "$q"; fi
  : > "$m"
else
  if [ $have = 1 ] && [ ! -f "$m" ]; then
    d=$(git diff-tree -r -p refs/worktree/p2s-snap "$t" -- . ':(exclude)HANDOFF.md')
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
