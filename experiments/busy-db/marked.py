"""표시하지 않은 파일을 고친 적이 있나, 겹친다고 나온 파일을 그대로 고친 적이 있나(edit·write 도구만 본다).

  python -X utf8 marked.py [판]     판을 주면 그 판만
"""
import glob
import json
import os
import re
import sys

R = "C:/work/p2s-calc-3d/busydb/"
want = sys.argv[1] if len(sys.argv) > 1 else ""
bad, n, looked = {}, {}, {}
for f in sorted(glob.glob(R + "logs/*.log")):
    name = os.path.basename(f)[:-4]
    kind, store = name.split("-")[:2]
    if want and store != want or kind == "relay" and name.endswith("-A") or not os.path.getsize(f):
        continue
    marked, out = set(), set()
    for line in open(f, encoding="utf-8", errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        p = e.get("part") or {}
        if p.get("type") != "tool":
            continue
        s = p.get("state", {})
        i = s.get("input", {})
        for m in re.finditer(r"표시함: ([^\n(]*)\(", str(s.get("output", ""))):
            marked |= set(m.group(1).split())
        # 기다림을 뒤에서 돌리면 '표시함'이 로그에 안 남아서, 부른 명령의 파일도 표시한 것으로 친다
        for m in re.finditer(r"git p2s (?:busy|wait) ([^|;&>]*)", str(i.get("command", ""))):
            marked |= set(m.group(1).replace('"', " ").replace("'", " ").split())
        if "git p2s" not in str(i.get("command", "")) and re.search(r"\.p2s[/\\]busy", str(i.get("command", "")) + str(i.get("filePath", "")) + str(i.get("path", ""))):
            looked.setdefault(store, set()).add(name)
        if p.get("tool") in ("edit", "write") and s.get("status") == "completed":
            q = (i.get("filePath") or i.get("path") or "").replace("\\", "/")
            b = os.path.basename(q)
            if "Temp/" in q or "/busydb/" not in q and "/" in q:
                continue
            if not any(b == os.path.basename(x) or (x.endswith("test") and "/test/" in q) for x in marked):
                out.add(b)
    n[store] = n.get(store, 0) + 1
    if out:
        bad[store] = bad.get(store, 0) + 1
        print(name, "표시", sorted(marked), "표시 없이 고침", sorted(out))
for s in n:
    print(f"{s}: 에이전트 {n[s]}번 가운데 표시 없이 고침 {bad.get(s, 0)}번, 저장 파일을 직접 열어 봄 {len(looked.get(s, ()))}번")
