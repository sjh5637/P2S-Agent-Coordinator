#!/bin/bash
# 옛 시험(experiments/parallel overlap): 둘이 같은 새 파일(report.py, test_report.py)을 동시에 만든다
#   bash same.sh <조건> <번호>    v0 아무 말 없음 / v1 규칙 다섯 줄 / v2 작업 중 표시
cd "$(dirname "$0")"
export LOGS=${LOGS:-C:/work/p2s-calc-3d/busy/logs-same}
source ../calc-3d/lib.sh
R=C:/work/p2s-calc-3d/busy
REPO=C:/work/P2S-Agent-Coordinator
M=${3:-deepseek-v4.1-flash}
n=s$1-$2
D=$R/$n
rm -rf "$D"; mkdir -p "$D"; cp ../handoff/template/* "$D/"; printf '__pycache__/\n' > "$D/.gitignore"
git -C "$D" init -q -b main; git -C "$D" config core.autocrlf false; git -C "$D" add -A; git -C "$D" -c user.name=t -c user.email=t@t commit -q -m "처음"; git -C "$D" tag base
A=$(cat ../parallel/prompts/task_a.txt); B=$(cat ../parallel/prompts/task_b_overlap.txt)
case $1 in
  v1) r=$(sed 's/SCOPE/report.py test_report.py/' ../parallel/prompts/rules.txt); A="$r"$'\n'"$A"; B="$r"$'\n'"$B" ;;
  v2) mkdir -p "$D/.agents/skills/p2s-coordinator"; cp $REPO/skill/p2s-coordinator/* "$D/.agents/skills/p2s-coordinator/"
      git -C "$D" -c "alias.s=!sh '$D/.agents/skills/p2s-coordinator/p2s-snap.sh'" s setup > /dev/null
      w="다른 에이전트와 같은 폴더에서 동시에 일해. 작업 중 표시하고 해 줘. 겹치면 기다렸다가 해 줘. "; A="$w$A"; B="$w$B" ;;
esac
LIMIT=700 oc $M "$D" "$n-A" "$A" &
LIMIT=700 oc $M "$D" "$n-B" "$B" &
wait
python -X utf8 ../parallel/score_pair.py --scenario overlap "$D"
