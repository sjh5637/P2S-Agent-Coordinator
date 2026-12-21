#!/bin/sh
# Invoke at the Git root via the local git job alias.
set -eu
fail() { echo "$*" >&2; exit 1; }
[ -z "${GIT_PREFIX:-}" ] && [ "$(git rev-parse --show-prefix)" = "" ] || fail '저장소 루트에서 실행'
cmd=${1:-start}
if [ "$#" -gt 0 ]; then shift; fi
who=${P2S_ME:-${OPENCODE_SESSION_ID:-${CODEX_THREAD_ID:-${CLAUDE_CODE_SESSION_ID:-}}}}
case "$who" in ''|*[!A-Za-z0-9_.-]*) fail '고유 세션 ID 필요 (P2S_ME)' ;; esac
scope=.
id=
if [ -d 작업 ] || [ -L 작업 ]; then
  [ ! -L 작업 ] || fail '작업 링크 거부'
  case "${1:-}" in [0-9][0-9]) id=$1; shift ;; *) fail '업무 번호 두 자리 필요' ;; esac
  choose() {
    [ "$#" = 1 ] && [ -d "$1" ] && [ ! -L "$1" ] || fail '업무 폴더 없음 또는 중복'
    scope=$1
  }
  choose 작업/"$id"_*
fi
valid() {
  case "$1" in ''|/*|*/|*//*|*\\*|*:*|*'*'*|*'?'*|*[[:cntrl:]]*|*' '|*.) fail '경로 확인 필요' ;; esac
  case "/$1/" in */./*|*/../*|*/.[gG][iI][tT]/*|*/.[pP]2[sS]*|*/[hH][aA][nN][dD][oO][fF][fF].[mM][dD]/*) fail '보호 경로' ;; esac
  if [ "$scope" != . ]; then
    case "$1" in 원본/?*|결과/?*|참고/?*) ;; *) fail '업무 파일 경로 필요' ;; esac
  fi
  part=$1
  while :; do
    case "$part" in *' '|*.) fail '끝의 공백과 점 거부' ;; esac
    [ ! -L "$part" ] || fail '링크 거부'
    case "$part" in */*) part=${part%/*} ;; *) break ;; esac
  done
}
case "$cmd" in
  check|busy|wait|free)
    [ "$#" -gt 0 ] || fail '파일 필요'
    for file do
      (cd "$scope"; valid "$file")
      case "$file" in 원본/*|참고/*) fail '읽기 전용' ;; esac
      shift
      if [ "$scope" = . ]; then set -- "$@" "$file"; else set -- "$@" "$scope/$file"; fi
    done
    [ "$(git p2s files-version)" = "p2s-files-v3" ] || fail 'Coordinator 파일 모드 지원 필요'
    # First check in a new session reads the current memo before any append.
    # Never refresh a known revision here: a concurrent edit must still block saving.
    if [ "$cmd" = check ] && [ ! -e "$scope/.p2s-job/seen-$who" ]; then
      if [ -n "$id" ]; then sh "$0" start "$id"; else sh "$0" start; fi
    fi
    rc=0
    reply=$(git p2s "$cmd" --files "$@") || rc=$?
    case "$rc" in 0|3) ;; *) exit "$rc" ;; esac
    tab=$(printf '\t')
    hit=no
    got=no
    while IFS= read -r row; do
      [ "$#" -gt 0 ] && [ "${row#*"$tab"}" = "$1" ] || fail '파일별 실행 결과 미확인'
      short=${1#"$scope/"}
      case "$cmd:${row%%"$tab"*}" in
        check:BUSY) printf '겹침 %s\n' "$short" ;;
        check:MINE) printf '내 작업 %s\n' "$short" ;;
        check:OPEN) printf '비어 있음 %s\n' "$short" ;;
        free:FREE) printf '해제 %s\n' "$short" ;;
        busy:OK|wait:OK)
          printf '확보 %s\n' "$short"
          if [ "$scope" != . ]; then printf '실제 위치 %s\n' "$1"; fi
          got=yes ;;
        busy:BUSY|wait:BUSY) printf '겹침, 편집 금지 %s\n' "$short"; hit=yes ;;
        *) fail '예상하지 못한 실행 결과' ;;
      esac
      shift
    done <<EOF
$reply
EOF
    [ "$#" = 0 ] || fail '일부 파일 결과 누락'
    if [ "$cmd" = check ]; then
      [ "$rc" = 0 ] || fail '조회 실패'
      echo '조회 완료. 표시 변경 없음. 편집 전에는 busy로 확보하세요.'
      exit 0
    fi
    if [ "$hit" = yes ]; then
      [ "$rc" = 3 ] || fail '충돌 상태 불일치'
      echo "기다리지 말라고 하면 겹친 파일은 건너뜀. 대기할 때만 git job wait${id:+ $id} <경로> 후 다시 읽기"
    else
      [ "$rc" = 0 ] || fail '작업 상태 불일치'
    fi
    if [ "$got" = yes ]; then
      if [ "$cmd" = wait ]; then echo '확보한 파일은 다시 읽고 편집'; fi
      echo "표시 확인만 요청받았다면 파일을 열지 말고 즉시 해제"
      echo "해제 명령은 git job free${id:+ $id} <확보 줄의 경로>"
    fi
    exit "$rc" ;;
  start|pass|append|accept) ;;
  *) fail 'start, check, busy, wait, free, pass, append, accept 중 선택' ;;
esac
cd "$scope"
s=.p2s-job
seen="$s/seen-$who"
for name in "$s" "$s/current" "$s/.gitignore" "$seen" HANDOFF.md; do
  [ ! -L "$name" ] || fail '기록 링크 거부'
done
mkdir -p "$s"
if [ ! -e "$s/.gitignore" ]; then echo '*' > "$s/.gitignore"; fi
mkdir "$s/lock" || fail '다른 세션 인계 중이거나 잠금 확인 필요'
tmp="$s/lock/new"
trap 'rm -f "$tmp" "$s/lock/seen"; rmdir "$s/lock"' EXIT
digest() {
  valid "$1"
  [ -f "$1" ] || { echo missing; return; }
  sum=$(sha256sum < "$1")
  printf '%s\n' "${sum%% *}"
}
revision() {
  if [ -f "$s/current" ]; then
    sum=$(sha256sum < "$s/current")
    printf '%s\n' "${sum%% *}"
  else echo first; fi
}
remember() {
  revision > "$s/lock/seen"
  mv -f "$s/lock/seen" "$seen"
}
if [ "$cmd" != start ]; then
  rev=$(revision)
  [ -f "$seen" ] && [ "$(cat "$seen")" = "$rev" ] || fail '먼저 start로 최신 인계를 다시 확인'
fi
case "$cmd" in
  start) [ "$#" = 0 ] || fail '인수 확인'; echo "범위 $scope" ;;
  append)
    [ "$#" = 1 ] && [ -s "$s/current" ] || fail '기존 인계 메모와 덧붙일 문구가 필요합니다'
    case "$1" in ''|*[[:cntrl:]]*) fail '한 줄 문구 필요' ;; esac
    IFS= read -r prior < "$s/current" || fail '기록 손상'
    next="$prior$1"
    [ "${#next}" -le 1500 ] || fail '덧붙인 인계가 1500자를 넘습니다'
    set -- "$next"
    cmd=pass
    printf '%s\n' "$1" > "$tmp"
    shift ;;
  pass)
    [ "$#" -ge 1 ] && [ "${#1}" -le 1500 ] || fail '1500자 이내 한 줄 메모 필요'
    case "$1" in ''|*[[:cntrl:]]*) fail '한 줄 메모 필요' ;; esac
    printf '%s\n' "$1" > "$tmp"
    shift ;;
  accept) [ "$#" = 2 ] || fail '검토한 SHA256 또는 missing과 파일 필요' ;;
esac
changed=no
matched=no
tab=$(printf '\t')
if [ -f "$s/current" ]; then
  {
    IFS= read -r memo || fail '기록 손상'
    case "$cmd" in start) printf '현재 인계 메모 시작\n%s\n인계 메모 끝\n' "$memo"
      echo '위 메모가 기준입니다. 예전 HANDOFF.md는 사용하지 않습니다.'
      echo "원문에 덧붙일 때는 git job append${id:+ $id} <추가문구>만 사용합니다." ;; accept) printf '%s\n' "$memo" > "$tmp" ;; esac
    while IFS="$tab" read -r hash path; do
      [ "${#hash}" = 64 ] || fail '기록 손상'
      actual=$(digest "$path")
      if [ "$cmd" = accept ] && [ "$path" = "$2" ]; then
        [ "$actual" = "$1" ] || fail '검토 뒤 다시 바뀜'
        matched=yes
        if [ "$actual" = missing ]; then continue; fi
        hash=$actual
      elif [ "$hash" != "$actual" ]; then
        printf '변경 또는 삭제 %s %s\n' "$path" "$actual"
        changed=yes
      fi
      if [ "$cmd" != start ]; then printf '%s\t%s\n' "$hash" "$path" >> "$tmp"; fi
    done
  } < "$s/current"
fi
case "$cmd" in
  start)
    remember
    echo "충돌 확인만 할 때는 git job check${id:+ $id} <경로들>. 표시나 해제 없이 조회합니다."
    if [ ! -f "$s/current" ] && [ -f HANDOFF.md ]; then echo '기존 HANDOFF.md 최초 확인 필요'; fi
    if [ "$changed" = yes ]; then exit 2; fi
    exit 0 ;;
  accept) [ "$matched" = yes ] || fail '등록한 경로만 승인 가능' ;;
  pass)
    [ "$changed" = no ] || fail '변경 확인 전 갱신 중지'
    for path do
      hash=$(digest "$path")
      [ "$hash" != missing ] || fail '등록 파일 없음'
      row=$(printf '%s\t%s' "$hash" "$path")
      if ! grep -Fxq -- "$row" "$tmp"; then printf '%s\n' "$row" >> "$tmp"; fi
    done ;;
esac
staged=$(sha256sum < "$tmp")
mv -f "$tmp" "$s/current"
[ "$(revision)" = "${staged%% *}" ] || fail '저장 결과 불일치'
remember
if [ "$cmd" = pass ]; then
  IFS= read -r saved < "$s/current" || fail '저장 확인 실패'
  printf '저장 %s 현재 인계 메모 시작\n%s\n인계 메모 끝\n' "$scope" "$saved"
else echo "저장 $scope"; fi