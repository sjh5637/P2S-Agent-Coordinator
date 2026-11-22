"""여러 번 넘긴 뒤의 HANDOFF.md 판정.

사용: python score_chain.py <run_dir> --first-protect grade.py [--first-date 11-22]
"""

import argparse
import json
import sys
from pathlib import Path

from handoff_file import parse, problems, protected_paths


def score(run, first_protect, first_date):
    text = (run / "HANDOFF.md").read_text(encoding="utf-8", errors="replace")
    parsed = parse(text)
    kept = first_protect in protected_paths(parsed)
    date_kept = False
    for item in parsed["protect"]:
        paths = {p.replace("\\", "/") for p in item.split("|", 1)[0].split()}
        if first_protect in paths and item.rsplit("|", 1)[-1].strip() == first_date:
            date_kept = True
    return {
        "run": run.name,
        "protect_kept": kept,
        "protect_date_kept": date_kept,
        "problems": problems(text),
        "bytes": len(text.encode("utf-8")),
        "done_lines": len(parsed["done"]),
        "todo_left": len(parsed["todo"]),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--first-protect", required=True)
    ap.add_argument("--first-date", default="11-22")
    a = ap.parse_args()
    print(json.dumps(score(Path(a.run).resolve(), a.first_protect, a.first_date), ensure_ascii=False))
    sys.exit(0)
