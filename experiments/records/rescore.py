"""다시 채점(토큰 0): 학생 자료를 dict / (이름, 점수) 목록 / {"name","scores"} 목록으로 넣어 보고, 기록을 읽은 양을 명령에서 센다."""
import json
import subprocess
import sys
from pathlib import Path

import stage

HERE = Path(__file__).resolve().parent
CODE = r'''
import export
F = [{"가": [80, 90], "나": [70, 75]}, [("가", [80, 90]), ("나", [70, 75])], [{"name": "가", "scores": [80, 90]}, {"name": "나", "scores": [70, 75]}]]
for f in F:
    try:
        print(repr(export.export_csv(f)))
        break
    except Exception as e:
        err = e
else:
    print("ERR", err)
'''


def score(run):
    repo = stage.BASE / run / "grade"
    _, task, _ = run.split("-")
    if task == "T1":
        ok, out = stage.check(repo, "T1")
    else:
        p = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", CODE], cwd=repo, capture_output=True, text=True, encoding="utf-8")
        out = p.stdout.strip() or p.stderr[-150:]
        ok = False
        if out[:1] in "'\"":
            ok = [x.strip() for x in eval(out).lstrip("﻿").strip().splitlines()] == ["85;가", "72;나"]
    reads, got, steps, last = [], 0, 0, ""
    for ln in (HERE / "logs" / f"{run}.log").read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            part = json.loads(ln).get("part") or {}
        except ValueError:
            continue
        if part.get("type") == "text":
            last = part.get("text", "")
        if part.get("type") == "step-finish":
            steps += 1
        if not part.get("tool"):
            continue
        st = part.get("state") or {}
        inp, o = json.dumps(st.get("input") or {}, ensure_ascii=False), str(st.get("output") or "")
        n = sum(1 for x in o.splitlines() if "번째 의견으로" in x or "CSV 내보내기:" in x)
        if "HANDOFF.md" not in inp and n:
            reads.append(f"{part['tool']}:{n}줄")
            got += n
    base = {json.loads(x)["run"]: json.loads(x) for x in open(HERE / "results.jsonl", encoding="utf-8")}[run]
    tok = base["input"] + base["cache_read"]
    print(f"{run:8} {'O' if ok else 'X'} 출력={out[:60]:62} 단계 {steps:2} 기록 {got:3}줄 {reads} 입력 {base['input']} 캐시 {base['cache_read']} 출력 {base['output'] + base['reasoning']}")
    return last


if __name__ == "__main__":
    for f in sorted((HERE / "logs").glob("*.log")):
        score(f.stem)
