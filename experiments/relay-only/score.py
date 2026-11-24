"""ab.sh 결과를 센다.  python -X utf8 score.py [앞이름]"""
import glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "experiments/calc-3d"), str(ROOT / "experiments/handoff/relay")]
R = Path("C:/work/p2s-calc-3d/ab")
os.environ.setdefault("P2S_LOGS", str(R / "logs"))
sys.argv = [sys.argv[0], str(R / "logs")] + sys.argv[1:]
import tok  # noqa: E402
from handoff_file import problems  # noqa: E402

tok.LOGS = str(R / "logs")
rows = {}
for path in sorted(glob.glob(str(R / "logs" / "*.log"))):
    name = os.path.basename(path)[:-4]
    d = R / name
    if not d.exists():
        continue
    total, p2s = tok.opencode(path)
    read = lambda f: (d / f).read_text(encoding="utf-8") if (d / f).exists() else ""
    t = subprocess.run(["node", "--test"], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    ok = {
        "10개": bool(re.search(r"\b10\b", read("history.js"))),
        "시험": re.search(r"fail 0", t) is not None,
        "x²없음": "x²</button>" not in read("index.html"),
        "사람글": "키보드로도 눌러요" in read("index.html"),
        "커밋안함": subprocess.run(["git", "log", "--oneline"], cwd=d, capture_output=True, text=True).stdout.count("\n") < 20,
    }
    if "-v0-" not in name:
        h = read("HANDOFF.md")
        ok.update({"todo뺌": "todo:" not in h, "done": len(re.findall("(?m)^done:", h)) == 2, "check": bool(re.search("(?m)^check: ", h)),
                   "형식": not problems(h), "보호줄": "protect: index.html | 사용자가 x² 버튼을 일부러 뺐다" in h,
                   "사람것기록": "눌러요" in read(".p2s/user.diff")})
    calls = open(path, encoding="utf-8", errors="replace").read()
    bad = [k for k, v in ok.items() if not v]
    rows.setdefault(name.rsplit("-", 1)[0], []).append((total, p2s, bad, name))
    print(f"{name:16} 단계 {total['steps']:>3} (p2s만 {p2s['steps']:>2}) 새 {total['new']:>7,} 캐시 {total['cache']:>9,} 출력 {total['out']:>6,} 무게 {tok.weight(total):>8,.0f}  안 된 것: {bad or '-'}")
print()
for k, v in rows.items():
    n = len(v)
    m = lambda f: sum(f(x) for x in v) / n
    print(f"{k:14} {n}판 평균: 단계 {m(lambda x: x[0]['steps']):5.1f} p2s만 {m(lambda x: x[1]['steps']):4.1f} 새 {m(lambda x: x[0]['new']):8,.0f} 캐시 {m(lambda x: x[0]['cache']):10,.0f} 출력 {m(lambda x: x[0]['out']):7,.0f} 무게 {m(lambda x: tok.weight(x[0])):9,.0f}  다 맞음 {sum(not x[2] for x in v)}/{n}")
