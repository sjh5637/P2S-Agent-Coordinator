"""표시하지 않은 파일을 고친 적이 있나(edit·write 도구만 본다).  python -X utf8 marked.py"""
import glob, json, os, re
R = "C:/work/p2s-calc-3d/busy/"
bad = n = 0
for f in sorted(glob.glob(R + "logs/v2-*.log") + glob.glob(R + "logs/hv2-*.log") + glob.glob(R + "logs/cl-*.log") + glob.glob(R + "logs-same/sv2-*.log") + glob.glob(R + "logs-cases/*.log")):
    if "relay" in f and f.endswith("-A.log"):
        continue
    marked, out = set(), set()
    for line in open(f, encoding="utf-8", errors="replace"):
        try: e = json.loads(line)
        except ValueError: continue
        p = e.get("part") or {}
        if p.get("type") != "tool": continue
        s = p.get("state", {}); i = s.get("input", {})
        for m in re.finditer(r"표시함: ([^\n(]*)\(", str(s.get("output", ""))): marked |= set(m.group(1).split())
        if p.get("tool") in ("edit", "write") and s.get("status") == "completed":
            q = (i.get("filePath") or i.get("path") or "").replace("\\", "/")
            name = os.path.basename(q)
            if "Temp/" in q or "/busy/" not in q and "/" in q: continue
            if not any(name == os.path.basename(x) or (x.endswith("test") and "/test/" in q) for x in marked): out.add(name)
    n += 1
    if out: bad += 1; print(os.path.basename(f), "표시", sorted(marked), "표시 없이 고침", sorted(out))
print(n, "번 가운데", bad)
