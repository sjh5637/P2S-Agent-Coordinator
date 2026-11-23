#!/bin/sh
# p2s-snap: 사용자가 손으로 고친 것 찾기. 어느 셸에서든 git 이 함께 주는 sh 로 돈다.
#   처음 한 번:  git -c "alias.s=!sh '<스킬 폴더>/p2s-snap.sh'" s setup
#   그 뒤:       git p2s find|record|clear
# setup  = 이 스크립트를 .git 안에 복사하고 이 저장소에 git p2s 를 만든다(커밋·가지·작업 파일은 건드리지 않는다)
# find   = 지난 기록 뒤 바뀐 것(HANDOFF.md 빼고)을 사용자 것으로 모아 두고, 모은 것을 모두 보여 준 뒤 새로 기록
# record = 지금 상태를 기록. 이번 답에서 find 를 건너뛰었으면 그 사이 바뀐 것을 '확인 안 된 변경'으로 남기고 알린다
# clear  = 모은 것을 비움(넘겨서 protect 에 적은 뒤)
set -e
if [ "$1" = setup ]; then
  d=$(git rev-parse --git-common-dir)
  if [ ! "$0" -ef "$d/p2s-snap.sh" ]; then cp "$0" "$d/p2s-snap.sh"; fi
  git config alias.p2s '!sh "$(git rev-parse --git-common-dir)/p2s-snap.sh"'
  # 프로젝트에 설치한 이 스킬이 커밋에 섞이지 않게 한다(이 컴퓨터의 .git 에만 적는다)
  x='**/skills/p2s-coordinator'
  mkdir -p "$d/info"
  if ! grep -qxF "$x" "$d/info/exclude" 2>/dev/null; then printf '\n%s\n' "$x" >> "$d/info/exclude"; fi
  echo "git p2s 준비됨"
  exit 0
fi
GIT_INDEX_FILE=$(git rev-parse --git-path p2s-index)
export GIT_INDEX_FILE
u=$(git rev-parse --git-path p2s-user.diff)
q=$(git rev-parse --git-path p2s-unsure.diff)
m=$(git rev-parse --git-path p2s-found)
case "$1" in
  clear) rm -f "$u" "$q"; exit 0 ;;
  find|record) ;;
  *) echo "usage: p2s-snap setup|find|record|clear" >&2; exit 2 ;;
esac
# 지난 기록과 견주기. HANDOFF.md 와 이 스킬(설치·갱신된 것)은 사용자 수정으로 보지 않는다
changed() {
  git diff-tree -r -p refs/worktree/p2s-snap "$t" -- . ':(exclude)HANDOFF.md' \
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
