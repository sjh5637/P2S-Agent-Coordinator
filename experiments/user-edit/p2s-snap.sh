#!/bin/sh
# p2s-snap (방식 4 후보): 손으로 고친 것 찾기. 어느 셸에서든 git 이 함께 주는 sh 로 돈다:
#   git -c 'alias.p2s=!sh <스킬 폴더>/p2s-snap.sh' p2s find|record|clear
# find   = 지난 기록 뒤 바뀐 것(HANDOFF.md 빼고)을 사용자 것으로 모아 두고, 모은 것을 모두 보여 준 뒤 새로 기록
# record = 지금 상태를 기록
# clear  = 모은 것을 비움(넘겨서 protect 에 적은 뒤)
set -e
GIT_INDEX_FILE=$(git rev-parse --git-path p2s-index)
export GIT_INDEX_FILE
u=$(git rev-parse --git-path p2s-user.diff)
case "$1" in
  clear) rm -f "$u"; exit 0 ;;
  find|record) ;;
  *) echo "usage: p2s-snap find|record|clear" >&2; exit 2 ;;
esac
git add -A
t=$(git write-tree)
if [ "$1" = find ]; then
  if git rev-parse -q --verify refs/worktree/p2s-snap >/dev/null; then
    git diff-tree -r -p refs/worktree/p2s-snap "$t" -- . ':(exclude)HANDOFF.md' >> "$u"
  fi
  if [ -f "$u" ]; then cat "$u"; fi
fi
git update-ref refs/worktree/p2s-snap "$t"
