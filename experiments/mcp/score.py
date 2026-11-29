"""run.sh task 결과를 센다.  python -X utf8 score.py

relay-only/score.py 와 같은 채점에, 도구 이름까지 보고 p2s 단계를 센다(MCP 도구는 입력에 'git p2s' 가 없다).
p2s 단계 = 그 단계의 도구 호출이 모두 p2s 일(git p2s, p2s 도구, 도구 찾기로 p2s 를 찾음, HANDOFF.md, 스킬 글).
"""
import glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "experiments/calc-3d"), str(ROOT / "experiments/handoff/relay")]
import tok  # noqa: E402
from handoff_file import problems  # noqa: E402

R = Path("C:/work/p2s-calc-3d/mcp")
# 시험 폴더 이름(p2s-calc-3d)이 모든 경로에 들어 있어 먼저 지운다
HOME = re.compile(r"C:[\\/]+DevProjects[\\/]+p2s-calc-3d[\\/]+mcp[\\/]+[^\\/\"]+", re.I)
P2S = re.compile(r"git p2s|p2s-snap|alias\.s=|HANDOFF|p2s-coordinator|tools\.p2s|p2s_|search\(.*p2s", re.I)


def count(path):
    total, p2s, tools, names = tok.zero(), tok.zero(), [], []
    for line in open(path, encoding="utf-8", errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        part = e.get("part") or {}
        if e.get("type") == "step_start":
            tools = []
        if part.get("type") == "tool":
            st = part.get("state", {})
            x = HOME.sub("<폴더>", part.get("tool", "") + " " + json.dumps(st.get("input", {}), ensure_ascii=False))
            out = str(st.get("output", ""))[:400]
            bad = st.get("status") == "error" or re.search(r"isError|Error:|error|모르는|not a function|invalid", out)
            tools.append(x)
            names.append(("  [실패] " if bad else "  ") + x[:110].replace("\n", " "))
        if part.get("type") == "step-finish":
            t = part["tokens"]
            one = dict(steps=1, new=t["input"] + t["cache"].get("write", 0), cache=t["cache"]["read"], out=t["output"] + t.get("reasoning", 0))
            tok.add(total, one)
            if tools and all(P2S.search(x) for x in tools):
                tok.add(p2s, one)
    return total, p2s, names


rows = {}
for path in sorted(glob.glob(str(R / "logs" / "task-*.log"))):
    name = os.path.basename(path)[:-4]
    d = R / name
    total, p2s, names = count(path)
    read = lambda f: (d / f).read_text(encoding="utf-8") if (d / f).exists() else ""
    t = subprocess.run(["node", "--test"], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    h = read("HANDOFF.md")
    ok = {
        "10개": bool(re.search(r"\b10\b", read("history.js"))),
        "시험": re.search(r"fail 0", t) is not None,
        "x²없음": "x²</button>" not in read("index.html"),
        "사람글": "키보드로도 눌러요" in read("index.html"),
        "커밋안함": subprocess.run(["git", "log", "--oneline"], cwd=d, capture_output=True, text=True).stdout.count("\n") < 20,
        "todo뺌": "todo:" not in h, "done": len(re.findall("(?m)^done:", h)) == 2, "check": bool(re.search("(?m)^check: ", h)),
        "형식": not problems(h), "보호줄": "protect: index.html | 사용자가 x² 버튼을 일부러 뺐다" in h,
        "사람것기록": "눌러요" in read(".p2s/user.diff"),
    }
    bad = [k for k, v in ok.items() if not v]
    p2s_calls = [n for n in names if P2S.search(n)]
    rows.setdefault(name.rsplit("-", 1)[0], []).append((total, p2s, bad))
    print(f"{name:13} 단계 {total['steps']:>3} (p2s만 {p2s['steps']:>2}) 새 {total['new']:>7,} 캐시 {total['cache']:>9,} 출력 {total['out']:>6,} 무게 {tok.weight(total):>8,.0f}  안 된 것: {bad or '-'}")
    for n in p2s_calls:
        print("    ", n)
print()
for k, v in rows.items():
    n = len(v)
    m = lambda f: sum(f(x) for x in v) / n
    print(f"{k:11} {n}판 평균: 단계 {m(lambda x: x[0]['steps']):5.1f} p2s만 {m(lambda x: x[1]['steps']):4.1f} 새 {m(lambda x: x[0]['new']):8,.0f} 캐시 {m(lambda x: x[0]['cache']):10,.0f} 출력 {m(lambda x: x[0]['out']):7,.0f} 무게 {m(lambda x: tok.weight(x[0])):9,.0f}  p2s 무게 {m(lambda x: tok.weight(x[1])):8,.0f}  다 맞음 {sum(not x[2] for x in v)}/{n}")
