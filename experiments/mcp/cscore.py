"""run.sh ctask(Claude Code) 결과를 센다.  python -X utf8 cscore.py

stream-json 의 마지막 result 에서 토큰·값·차례 수를, assistant 의 tool_use 에서 p2s 호출을 본다.
채점은 score.py 와 같은 것 가운데 파일로 볼 수 있는 것만.
"""
import glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "experiments/handoff/relay")]
from handoff_file import problems  # noqa: E402

R = Path("C:/work/p2s-calc-3d/mcp")
P2S = re.compile(r"git p2s|mcp__p2s|p2s_|ToolSearch.*p2s|HANDOFF", re.I)

for path in sorted(glob.glob(str(R / "logs" / "ctask-*.jsonl"))):
    name = os.path.basename(path)[:-6]
    d = R / name
    calls, errs, res = [], {}, None
    for line in open(path, encoding="utf-8", errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "assistant":
            for c in e["message"].get("content", []):
                if c.get("type") == "tool_use":
                    calls.append((c["id"], c["name"] + " " + json.dumps(c.get("input", {}), ensure_ascii=False)))
        if e.get("type") == "user":
            for c in (e.get("message") or {}).get("content", []) or []:
                if isinstance(c, dict) and c.get("type") == "tool_result" and c.get("is_error"):
                    errs[c["tool_use_id"]] = True
        if e.get("type") == "result":
            res = e
    read = lambda f: (d / f).read_text(encoding="utf-8") if (d / f).exists() else ""
    t = subprocess.run(["node", "--test"], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    h = read("HANDOFF.md")
    ok = {
        "10개": bool(re.search(r"\b10\b", read("history.js"))), "시험": "fail 0" in t,
        "x²없음": "x²</button>" not in read("index.html"), "사람글": "키보드로도 눌러요" in read("index.html"),
        "todo뺌": "todo:" not in h, "done": len(re.findall("(?m)^done:", h)) == 2, "check": bool(re.search("(?m)^check: ", h)),
        "형식": not problems(h), "보호줄": "protect: index.html | 사용자가 x² 버튼을 일부러 뺐다" in h,
    }
    bad = [k for k, v in ok.items() if not v]
    if not res:
        print(name, "결과 없음")
        continue
    u = res["usage"]
    print(f"{name:13} 차례 {res.get('num_turns')} 도구 {len(calls)} 새 {u['input_tokens'] + u['cache_creation_input_tokens']:,} 캐시 {u['cache_read_input_tokens']:,} 출력 {u['output_tokens']:,} 값 {res.get('total_cost_usd', 0):.3f}달러  안 된 것: {bad or '-'}")
    for i, c in calls:
        if P2S.search(c):
            print("    ", "[실패]" if errs.get(i) else "      ", c[:120].replace("\n", " "))
