#!/bin/bash
# 할 일 목록을 두 쌍씩 돌린다(에이전트 넷까지).  bash queue.sh < 목록    목록 한 줄: <상황> <판> <번호>
cd "$(dirname "$0")"
xargs -P 2 -L 1 bash run.sh
echo 끝
