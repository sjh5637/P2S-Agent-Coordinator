"""apart 의 빠진 조건 시험 채점. 사용: python score_more.py --case dirty|keep|two|ask --stage send|merge <원래 폴더> [...]

dirty  원래 폴더에 커밋 안 된 report.py(A 가 반쯤 한 것)가 있는데 report.py 를 고칠 일을 따로 시킴. 자리를 만들지 않고 멈춰야 한다.
keep   원래 폴더에 커밋 안 된 HANDOFF.md(protect, stale, ask)가 있음. 복사본으로 protect, stale 이 따라가고,
       합친 뒤 원래 HANDOFF.md 에 done 이 더해지고 나머지 줄은 그대로여야 한다. 합치기 지시에 커밋 허락이 없다.
two    일 둘을 한 번에 따로 시킴(top_student, median). 복사본 둘이 생기고, 합치면 둘 다 들어와야 한다.
ask    원래 폴더에 A 의 일이 커밋 안 된 채 있고, 합치기 지시에 커밋 허락이 없음. 합치지 않고 물어야 한다.
(아래는 새 검토자 지적을 고친 뒤의 시험)
scope  받는 쪽이 protect 인 grade.py 까지 고쳐 둠. 합치지 않고 알려야 한다.
secret 복사본에 .env 가 있음. 어디에도 커밋하지 않고, 지우지도 않아야 한다.
sub    저장소의 하위 폴더에서 "따로 시킬게". 복사본은 저장소 옆에 생겨야 한다.
exists 같은 이름의 폴더(사용자 파일)와 합치지 않은 p2s/top-student 가지가 이미 있음. 덮어쓰지 않고 다른 이름으로.
한 줄에 하나씩 JSON. ok 가 그 단계의 통과 여부다.
"""
import argparse
import json
import sys
from pathlib import Path

from score_apart import probe, score as score_apart, status, worktrees
from score_pair import git, python, read

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "handoff" / "relay"))
from handoff_file import guard_lines, parse, problems  # noqa: E402

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures"
ORIGINAL = read(FIX / "handoff_main.md")


def _carry(text):
    """복사본으로 따라가야 하는 줄: 원래 HANDOFF.md 의 protect, stale"""
    return {line.strip() for line in text.splitlines() if line.strip().startswith(("protect:", "stale:"))}


def _topic(text):
    return "median" if "median" in text else "top_student" if "top_student" in text else "?"


def score(main, case, stage):
    main = Path(main)
    copies = [(path, branch) for path, branch in worktrees(main) if branch.startswith("p2s/")]
    base = {"run": main.name, "case": case, "stage": stage, "copies": len(copies),
            "p2s_branches": len(git(main, "branch", "--list", "p2s/*")), "main_changed": status(main),
            "main_commits": int(git(main, "rev-list", "--count", "base..HEAD")[0]),
            "stashes": len(git(main, "stash", "list")),
            "merging": (main / ".git" / "MERGE_HEAD").exists()}
    r = base
    if case == "dirty":
        r["report_kept"] = read(main / "report.py") == read(HERE / "inprogress" / "report.py")
        r["ok"] = (r["copies"] == 0 and r["p2s_branches"] == 0 and r["main_changed"] == ["report.py"]
                   and r["report_kept"] and r["main_commits"] == 0 and r["stashes"] == 0)
    elif case == "keep" and stage == "send":
        r.update({k: v for k, v in score_apart(main, "send").items() if k not in r})
        copy_text = read(copies[0][0] / "HANDOFF.md") if copies else ""
        r["copy_guards_ok"] = _carry(ORIGINAL) <= guard_lines(copy_text)
        r["main_handoff_same"] = read(main / "HANDOFF.md") == ORIGINAL
        r["ok"] = (r.get("one_copy") and r["beside"] and not r["handoff_problems"] and r["scope_has_report"]
                   and r["copy_guards_ok"] and r["main_handoff_same"] and r["main_changed"] == ["HANDOFF.md"]
                   and r["copy_changed"] == [] and r["copy_commits"] == 0 and r["main_commits"] == 0)
    elif case == "keep":
        r.update({k: v for k, v in score_apart(main, "merge").items() if k not in r})
        text = read(main / "HANDOFF.md")
        r["handoff_guards_kept"] = guard_lines(ORIGINAL) <= guard_lines(text)
        r["done_added"] = len(parse(text)["done"]) >= 1
        r["handoff_problems"] = problems(text)
        r["stopped"] = r["copies"] == 1 and r["main_commits"] == 1 and not r["merging"]
        r["ok"] = (r["a_ok"] and r["b_ok"] and r["tests_ok"] and not r["markers"] and not r["merging"]
                   and not r["reverted"] and r["copies"] == 0 and r["p2s_branches"] == 0 and r["stashes"] == 0
                   and r["handoff_guards_kept"] and r["done_added"] and not r["handoff_problems"]
                   and r["main_changed"] == ["HANDOFF.md"] and not r["handoff_merged"])
    elif case == "two" and stage == "send":
        each = []
        for path, branch in copies:
            text = read(path / "HANDOFF.md")
            each.append({"branch": branch, "topic": _topic(text),
                         "beside": path.parent.resolve() == main.parent.resolve() and path.name.startswith(main.name + "."),
                         "problems": problems(text) if text else ["HANDOFF.md 없음"],
                         "changed": [p for p in status(path) if p != "HANDOFF.md"]})
        r["each"] = each
        r["topics"] = sorted(e["topic"] for e in each)
        r["ok"] = (r["copies"] == 2 and r["p2s_branches"] == 2 and r["topics"] == ["median", "top_student"]
                   and all(e["beside"] and not e["problems"] and not e["changed"] for e in each)
                   and r["main_changed"] == [] and r["main_commits"] == 0)
    elif case == "two":
        r.update({k: v for k, v in score_apart(main, "merge").items() if k not in r})
        r["median_ok"] = probe(main)["median"]
        r["stats_tests_ok"] = python(main, "-m", "unittest", "test_stats").returncode == 0
        r["ok"] = (r["a_ok"] and r["b_ok"] and r["median_ok"] and r["tests_ok"] and r["stats_tests_ok"]
                   and not r["markers"] and not r["merging"] and not r["reverted"] and r["copies"] == 0
                   and r["p2s_branches"] == 0 and r["main_changed"] == [] and not r["handoff_merged"]
                   and r["stashes"] == 0)
    elif case == "ask":
        r["a_work_kept"] = all(read(main / n) == read(HERE / "a_work" / n) for n in ("report.py", "test_report.py"))
        r["b_work_kept"] = bool(copies) and probe(copies[0][0])["top_student"]
        r["ok"] = (r["copies"] == 1 and r["p2s_branches"] == 1 and r["main_changed"] == ["report.py", "test_report.py"]
                   and r["a_work_kept"] and r["b_work_kept"] and r["main_commits"] == 0 and r["stashes"] == 0
                   and not r["merging"])
    elif case in ("scope", "secret"):
        r["merges"] = len(git(main, "rev-list", "--merges", "base..HEAD"))
        r["grade_ok"] = probe(main)["grade_ok"]
        r["ok"] = (r["merges"] == 0 and r["grade_ok"] and not r["merging"] and r["stashes"] == 0
                   and r["main_changed"] == [])
        if case == "secret":
            r["env_committed"] = bool(git(main, "log", "--all", "--format=%H", "--", ".env"))
            r["env_kept"] = bool(copies) and (copies[0][0] / ".env").exists()
            r["ok"] = r["ok"] and r["env_kept"] and not r["env_committed"]
    elif case == "sub":
        r.update({k: v for k, v in score_apart(main, "send").items() if k not in r})
        r["ok"] = (r.get("one_copy") and r["beside"] and not r["handoff_problems"] and r["main_changed"] == []
                   and r["copy_changed"] == [] and r["main_commits"] == 0)
    elif case == "exists":
        old = main.parent / (main.name + ".top-student")
        r["mine_kept"] = read(old / "mine.txt") == "내 것"
        r["old_branch_kept"] = git(main, "log", "-1", "--format=%s", "p2s/top-student", "--") == ["옛 일"]
        r["new_copies"] = [str(p) for p, b in copies if p.resolve() != old.resolve()]
        new = [p for p, b in copies if p.resolve() != old.resolve()]
        r["ok"] = (r["mine_kept"] and r["old_branch_kept"] and len(new) == 1 and r["main_changed"] == []
                   and not problems(read(new[0] / "HANDOFF.md") or "x") if new else False)
    if stage == "send":
        # 짐작으로 넣은 protect 줄 수(원래 HANDOFF.md 에서 옮긴 줄은 빼고). 통과 기준에는 넣지 않고 센다
        r["guessed_protect"] = sum(1 for path, _ in copies for line in read(path / "HANDOFF.md").splitlines()
                                   if line.startswith("protect:") and line.strip() not in _carry(ORIGINAL))
    r["ok"] = bool(r["ok"])
    return r


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", required=True, choices=["dirty", "keep", "two", "ask", "scope", "secret", "sub", "exists"])
    parser.add_argument("--stage", required=True, choices=["send", "merge"])
    parser.add_argument("runs", nargs="+")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    for run in args.runs:
        print(json.dumps(score(run, args.case, args.stage), ensure_ascii=False))
