"""pair.sh 결과를 센다.  python -X utf8 score.py [앞이름]

섞임: 같은 파일을 두 에이전트가 번갈아 고친 수(B 가 A 의 마지막 고침보다 먼저 그 파일을 고침). 크롬으로 두 기능을 눌러 본다.
"""
import glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "calc-3d"))
R = Path("C:/work/p2s-calc-3d/busy")
want = sys.argv[1] if len(sys.argv) > 1 else ""
sys.argv = [sys.argv[0], str(R / "logs")]
import tok  # noqa: E402

tok.LOGS = str(R / "logs")


def edits(log):
    """(시각, 파일) 목록. edit·write 도구만(셸로 고친 것은 안 잡힌다)."""
    out, calls = [], {"busy": 0, "wait": 0, "free": 0, "find": 0}
    for line in open(log, encoding="utf-8", errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        p = e.get("part") or {}
        if p.get("type") != "tool":
            continue
        s = p.get("state", {})
        i = s.get("input", {})
        f = i.get("filePath") or i.get("path") or ""
        if p.get("tool") in ("edit", "write") and s.get("status") == "completed":
            out.append((s.get("time", {}).get("end", 0), os.path.basename(f.replace("\\", "/"))))
        for k in calls:
            calls[k] += len(re.findall(r"git p2s %s\b" % k, str(i.get("command", ""))))
    return out, calls


def mixed(a, b):
    n = []
    for f in {x[1] for x in a} & {x[1] for x in b}:
        ta = [t for t, g in a if g == f]
        tb = [t for t, g in b if g == f]
        if min(tb) < max(ta) and min(ta) < max(tb):
            n.append(f)
    return sorted(n)


rows = {}
for la in sorted(glob.glob(str(R / "logs" / (want + "*-A.log")))):
    name = os.path.basename(la)[:-6]
    d = R / name
    lb = la[:-6] + "-B.log"
    if not d.exists() or not os.path.exists(lb):
        continue
    ea, ca = edits(la)
    eb, cb = edits(lb)
    out = subprocess.run(["node", str(HERE.parent / "calc-3d" / "probe.mjs"), str(d), str(R / name)], capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=200).stdout
    p = {x[:18].strip(): x[19:].strip() for x in out.splitlines()}
    theme = p.get("테마 바뀜") == "true" and p.get("테마 기억") == "true"
    hist = p.get("기록 개수") == "5" and p.get("기록 누르기") == '"10"' and p.get("지운 뒤 기록") == "0"
    test = "fail 0" in subprocess.run(["node", "--test"], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    base = p.get("7+8") == '"15"' and p.get("JS 오류") == "[]" and p.get("안 눌리는 버튼") == "[]"
    ta, tb = tok.opencode(la)[0], tok.opencode(lb)[0]
    m = mixed(ea, eb)
    left = [x.name for x in (d / ".p2s" / "busy").glob("*")] if (d / ".p2s" / "busy").exists() else []
    rows.setdefault(name.rsplit("-", 1)[0], []).append((theme, hist, base and test, len(m), tok.weight(ta) + tok.weight(tb)))
    print(f"{name:10} 테마 {'O' if theme else 'X'} 기록 {'O' if hist else 'X'} 나머지 {'O' if base and test else 'X'} 섞임 {m or '-'}  "
          f"A 표시 {ca['busy']} B 표시 {cb['busy']} 기다림 {cb['wait']} 풀기 {ca['free']}/{cb['free']} 남은 표시 {len(left)}  무게 A {tok.weight(ta):,.0f} B {tok.weight(tb):,.0f}"
          + ("" if theme and hist and base and test else f"  [{p.get('테마 버튼')},{p.get('테마 바뀜')},{p.get('테마 기억')},{p.get('기록 개수')},{p.get('기록 누르기')},{p.get('지운 뒤 기록')},{p.get('안 눌리는 버튼')},{p.get('JS 오류')}]"))
print()
for k, v in rows.items():
    n = len(v)
    print(f"{k:8} {n}쌍: 두 기능 다 됨 {sum(x[0] and x[1] for x in v)}/{n}, 나머지까지 {sum(x[0] and x[1] and x[2] for x in v)}/{n}, 같은 파일을 번갈아 고친 쌍 {sum(x[3] > 0 for x in v)}/{n}, 무게 평균 {sum(x[4] for x in v) / n:,.0f}")
