#!/bin/bash
# busy-on / busy-off 시험(코드만, 에이전트 없음). 켰다 끄면 AGENTS.md·CLAUDE.md 가 바이트까지 원래대로인지 본다
#   bash experiments/busy/busy_on_test.sh
cd "$(dirname "$0")/../.." || exit 1
SK=$(pwd)/skill/p2s-coordinator/p2s-snap.sh
W=${TMPDIR:-/tmp}/p2s-busy-on-test
pass=0; fail=0
ck() { if [ "$2" = "$3" ]; then pass=$((pass+1)); echo "OK   $1"; else fail=$((fail+1)); echo "FAIL $1 ($2 / $3)"; fi; }
mk() { rm -rf "$W/$1"; mkdir -p "$W/$1"; git -C "$W/$1" init -q -b main; git -C "$W/$1" config core.autocrlf false; echo x > "$W/$1/a.txt"; git -C "$W/$1" add -A; git -C "$W/$1" -c user.name=t -c user.email=t@t commit -qm i; git -C "$W/$1" -c "alias.s=!sh '$SK'" s setup > /dev/null; }
p() { (cd "$W/$1" && git p2s "$2" 2>&1); }
sum() { if [ -f "$1" ]; then cksum < "$1"; else echo none; fi; }
# 1 파일 없음
mk t1; p t1 busy-on > /dev/null; ck "1 만듦 AGENTS" "$([ -f $W/t1/AGENTS.md ] && echo y)" y; ck "1 만듦 CLAUDE" "$([ -f $W/t1/CLAUDE.md ] && echo y)" y
p t1 busy-off > /dev/null; ck "1 지움 AGENTS" "$([ -f $W/t1/AGENTS.md ] && echo y || echo n)" n; ck "1 지움 CLAUDE" "$([ -f $W/t1/CLAUDE.md ] && echo y || echo n)" n; ck "1 .p2s 임시 없음" "$(ls $W/t1/.p2s | grep -c busy)" "$(ls $W/t1/.p2s | grep -c 'busy.tsv')"
# 2 LF 끝줄 있음
mk t2; printf '# 규칙\n\n- 하나\n- 둘\n' > $W/t2/AGENTS.md; printf '# 클로드\n한 줄\n' > $W/t2/CLAUDE.md; a=$(sum $W/t2/AGENTS.md); b=$(sum $W/t2/CLAUDE.md)
p t2 busy-on > /dev/null; ck "2 안 덮음(앞부분 유지)" "$(head -4 $W/t2/AGENTS.md | cksum)" "$(printf '# 규칙\n\n- 하나\n- 둘\n' | cksum)"; ck "2 블록 있음" "$(grep -c 'p2s-busy:start' $W/t2/AGENTS.md)" 1
p t2 busy-off > /dev/null; ck "2 AGENTS 원래대로" "$(sum $W/t2/AGENTS.md)" "$a"; ck "2 CLAUDE 원래대로" "$(sum $W/t2/CLAUDE.md)" "$b"
# 3 끝줄 없음
mk t3; printf 'abc' > $W/t3/AGENTS.md; a=$(sum $W/t3/AGENTS.md); p t3 busy-on > /dev/null; p t3 busy-off > /dev/null; ck "3 끝줄 없는 파일 원래대로" "$(sum $W/t3/AGENTS.md)" "$a"
# 4 CRLF
mk t4; printf '# r\r\n- a\r\n' > $W/t4/AGENTS.md; a=$(sum $W/t4/AGENTS.md); p t4 busy-on > /dev/null; ck "4 CRLF 줄끝 통일" "$(tr -cd '\r' < $W/t4/AGENTS.md | wc -c | tr -d ' ')" "$(wc -l < $W/t4/AGENTS.md | tr -d ' ')"; p t4 busy-off > /dev/null; ck "4 CRLF 원래대로" "$(sum $W/t4/AGENTS.md)" "$a"
# 5 두 번 켜고 두 번 끔
mk t5; printf 'q\n' > $W/t5/AGENTS.md; a=$(sum $W/t5/AGENTS.md); p t5 busy-on > /dev/null; p t5 busy-on > /dev/null; ck "5 두 번 켜도 블록 하나" "$(grep -c 'p2s-busy:start' $W/t5/AGENTS.md)" 1; p t5 busy-off > /dev/null; p t5 busy-off > /dev/null; ck "5 두 번 꺼도 원래대로" "$(sum $W/t5/AGENTS.md)" "$a"
# 6 켜 둔 사이 사용자가 아래에 글 더함
mk t6; printf 'top\n' > $W/t6/AGENTS.md; p t6 busy-on > /dev/null; printf '사용자가 더함\n' >> $W/t6/AGENTS.md; p t6 busy-off > /dev/null; ck "6 사용자 글 유지" "$(cat $W/t6/AGENTS.md | tr -d '\r')" "$(printf 'top\n사용자가 더함')"
# 7 만든 파일에 사용자가 글을 더했으면 지우지 않는다
mk t7; p t7 busy-on > /dev/null; printf '내 규칙\n' >> $W/t7/AGENTS.md; p t7 busy-off > /dev/null; ck "7 만든 파일도 글이 있으면 남김" "$(cat $W/t7/AGENTS.md | tr -d '\r')" "내 규칙"; ck "7 CLAUDE 는 지움" "$([ -f $W/t7/CLAUDE.md ] && echo y || echo n)" n
# 8 빈 기존 파일
mk t8; : > $W/t8/AGENTS.md; a=$(sum $W/t8/AGENTS.md); p t8 busy-on > /dev/null; p t8 busy-off > /dev/null; ck "8 빈 기존 파일은 남김" "$([ -f $W/t8/AGENTS.md ] && echo y || echo n)" y
# 9 커밋된 AGENTS.md: 끄면 git 이 깨끗
mk t9; printf 'rule\n' > $W/t9/AGENTS.md; git -C $W/t9 add -A; git -C $W/t9 -c user.name=t -c user.email=t@t commit -qm a; p t9 busy-on > /dev/null; ck "9 켜면 git 이 바뀜으로 봄" "$(git -C $W/t9 status --short | grep -c AGENTS.md)" 1; p t9 busy-off > /dev/null; ck "9 끄면 깨끗" "$(git -C $W/t9 status --short | grep -v '^??' | wc -l | tr -d ' ')" 0
echo "통과 $pass 실패 $fail"
