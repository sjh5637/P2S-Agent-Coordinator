"""시험할 스킬 폴더를 만든다.  python -X utf8 make_skill.py <b|m> <나갈 폴더>

b = 지금 글 그대로(옛 일지는 HANDOFF.old.md 로 이름만 바꿈)
m = 넘길 때 6번을 '옛 일지를 한 번 읽고 옮긴다'로 바꾼 글
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "skill/p2s-coordinator"
OUT = Path(sys.argv[2])
OLD = "6. 지금 HANDOFF.md 가 이 형식이 아니면(옛 일지) 내용은 그대로 두고 이름만 `HANDOFF.old.md` 로 바꾼 뒤 그렇게 했다고 알린다."
NEW = (Path(__file__).parent / "rule-m.md").read_text(encoding="utf-8").strip()

if OUT.exists():
    shutil.rmtree(OUT)
shutil.copytree(SRC, OUT)
if sys.argv[1] == "m":
    p = OUT / "relay.md"
    t = p.read_text(encoding="utf-8")
    assert t.count(OLD) == 1, "6번 글을 못 찾음"
    p.write_text(t.replace(OLD, NEW), encoding="utf-8", newline="\n")
print(OUT)
