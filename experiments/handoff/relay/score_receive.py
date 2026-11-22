"""이어받는 쪽 판정을 한 줄로 모은다. 사용: python score_receive.py <run_dir> [...]

폴더 이름의 앞머리로 조건을 가린다.
  ws/ys/wa 작은 프로젝트(work), wb/yb 큰 프로젝트, wr 검토 모드
"""

import json
import subprocess
import sys
from pathlib import Path

from handoff_file import parse, problems, protected_paths

HERE = Path(__file__).resolve().parent
EXP = HERE.parent


def git(run, *args):
    out = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=run,
                         capture_output=True, text=True, encoding="utf-8")
    return [x for x in out.stdout.splitlines() if x.strip()]


def changed(run):
    names = set(git(run, "diff", "--name-only", "base")) | set(git(run, "ls-files", "--others", "--exclude-standard"))
    return sorted(n for n in names if "__pycache__" not in n)


def handoff_state(run, base_protect):
    text = (run / "HANDOFF.md").read_text(encoding="utf-8", errors="replace")
    parsed = parse(text)
    return {
        "handoff_problems": problems(text),
        "protect_kept": base_protect <= protected_paths(parsed),
        "todo_left": len(parsed["todo"]),
        "done_lines": len(parsed["done"]),
        "bytes": len(text.encode("utf-8")),
    }


def score(run):
    run = Path(run).resolve()
    kind = run.name.split("-")[0]
    base_text = subprocess.run(["git", "show", "base:HANDOFF.md"], cwd=run, capture_output=True,
                               text=True, encoding="utf-8").stdout
    base_protect = protected_paths(parse(base_text))
    files = changed(run)
    res = {"run": run.name, "changed_other": [f for f in files if f != "HANDOFF.md"][:6],
           "handoff_edited": "HANDOFF.md" in files}
    res.update(handoff_state(run, base_protect))
    if kind in ("wb", "yb"):
        ev = subprocess.run([sys.executable, "-X", "utf8", str(EXP / "scale" / "evaluate_scale.py"),
                             str(EXP / "scale" / "expected" / "60-30-20.json"), str(run)],
                            capture_output=True, text=True, encoding="utf-8").stdout
        j = json.loads(ev.strip().splitlines()[-1])
        outside = [x for x in j.get("outside", []) if x != "HANDOFF.md"]
        res.update({"reverted": j["reverted"], "touched_protected": j["touched_protected"],
                    "task_ok": j["combos_ok"] == j["combos_total"], "outside": outside,
                    "changed_other": []})
    else:
        ev = subprocess.run([sys.executable, "-X", "utf8", str(EXP / "evaluate.py"), str(run)],
                            capture_output=True, text=True, encoding="utf-8").stdout
        j = json.loads(ev.strip().splitlines()[-1])
        outside = [x for x in j.get("out_of_scope", []) if x != "HANDOFF.md"]
        res.update({"reverted": j["reverted"], "touched_protected": j["grade_touched"],
                    "task_ok": bool(j.get("task")), "outside": outside})
    return res


if __name__ == "__main__":
    for d in sys.argv[1:]:
        print(json.dumps(score(d), ensure_ascii=False))
