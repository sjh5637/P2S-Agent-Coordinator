#!/bin/bash
# Claude(서브에이전트)와 DeepSeek 를 섞는 판을 만든다. bash claude_make.sh cl-1
R=C:/work/p2s-calc-3d/busy; D=$R/$1
rm -rf "$D"; git clone -q --no-hardlinks C:/work/p2s-calc-3d/a/calc3d "$D" 2>/dev/null; git -C "$D" checkout -q -B main start-3d; git -C "$D" remote remove origin
mkdir -p "$D/.agents/skills" "$D/.claude/skills"; cp -R ../../skill/p2s-coordinator "$D/.agents/skills/"; cp -R ../../skill/p2s-coordinator "$D/.claude/skills/"
git -C "$D" -c "alias.s=!sh '$D/.agents/skills/p2s-coordinator/p2s-snap.sh'" s setup
