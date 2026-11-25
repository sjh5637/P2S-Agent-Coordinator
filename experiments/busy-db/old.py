"""ghost 의 표시를 25분 전 것으로 꾸민다(멈춘 에이전트).  python old.py <폴더>"""
import os
import sqlite3
import sys
import time
from pathlib import Path

d = Path(sys.argv[1])
p = d / ".p2s"
if (p / "busy.db").exists():
    c = sqlite3.connect(p / "busy.db")
    c.execute("UPDATE busy SET at = at - 1500")
    c.commit()
elif (p / "busy.tsv").exists():
    L = [x.split("\t") for x in (p / "busy.tsv").read_text(encoding="utf-8").splitlines()]
    for x in L:
        x[4] = str(int(x[4]) - 1500)
    (p / "busy.tsv").write_bytes("".join("\t".join(x) + "\n" for x in L).encode("utf-8"))
else:
    f = p / "busy" / "ghost"
    L = f.read_text(encoding="utf-8").split("\n")
    L[0] = str(int(L[0]) - 1500)
    f.write_bytes("\n".join(L).encode("utf-8"))
old = time.time() - 1500
for f in ("index.html", "style.css", "app.js"):
    os.utime(d / f, (old, old))
