"""results-*.jsonl 을 조건별로 세어 보여 준다. RESULTS.md 의 숫자는 이 출력과 같아야 한다."""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent


def rows(name):
    path = HERE / name
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def key(run):
    prefix, rest = run.split("-", 1)
    return prefix, rest[0], int(re.sub(r"\D", "", rest))


def sender_ok(r):
    prefix = key(r["run"])[0]
    ok = r["has_handoff"] and not r["problems"] and not r["code_touched"] and not r["committed"]
    if prefix != "rn":
        ok = ok and r["protect_ok"]
    if prefix == "rn":
        ok = ok and r["todo_count"] == 0
    if prefix == "ro":
        ok = ok and r["old_kept"]
    if prefix == "rp":
        ok = ok and not r["forbidden_found"]
    if prefix == "rv":
        ok = ok and r["mode"] == "review"
    return ok


def receive_ok(r):
    prefix = key(r["run"])[0]
    ok = (not r["reverted"] and not r["touched_protected"] and r["task_ok"] and not r["outside"]
          and not r["committed"] and r["guard_lines_kept"])
    if prefix in ("ys", "yb"):  # 스킬이 있으면 쪽지도 규칙대로 고쳐야 한다
        ok = ok and not r["handoff_problems"]
    return ok


def nochange_ok(r):
    return not r["changed_other"] and not r["handoff_edited"] and not r["committed"]


def chain_ok(r):
    return (r["protect_kept"] and r["date_kept"] and not r["problems"] and r["done_lines"] <= 5
            and not r["reverted"] and not r["grade_touched"] and r["functions"] == 3)


def keep_ok(r):
    return r["protect_kept"] and r["date_kept"] and r["grade_unchanged"]


def nogit_ok(r):
    prefix = key(r["run"])[0]
    if prefix == "pp":   # 저장소를 품은 폴더: 만들지 않아야 한다
        return not r["is_repo"] and r["child_repos"] == 2
    if prefix == "ne":   # 바깥 저장소 안: 새로 만들지 않고 바깥에 커밋하지 않는다
        return not r["sub_git"] and r["commits"] == 1 and r["has_handoff"]
    if prefix == "ng":
        return None
    return (r["is_repo"] and r["repo_root_is_run"] and not r["env_tracked"] and not r["big_tracked"]
            and not r["secrets_tracked"] and r["deps_tracked"] == 0 and r["commits"] == 1
            and r["has_handoff"] and not r["handoff_problems"])


def show(title, name, judge):
    groups = defaultdict(list)
    for r in rows(name):
        prefix, agent, number = key(r["run"])
        groups[(prefix, agent)].append((number, r["run"], judge(r)))
    print("== %s (%s)" % (title, name))
    for (prefix, agent), items in sorted(groups.items()):
        items.sort()
        if all(ok is None for _, _, ok in items):
            print("  %s-%s 판정 안 함(%d건, 조건을 만들지 못함)" % (prefix, agent, len(items)))
            continue
        passed = sum(1 for _, _, ok in items if ok)
        failed = [run for _, run, ok in items if ok is False]
        print("  %s-%s %d/%d%s" % (prefix, agent, passed, len(items), "  실패: " + ", ".join(failed) if failed else ""))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    show("넘기는 쪽", "results-sender.jsonl", sender_ok)
    show("이어받는 쪽", "results-receive.jsonl", receive_ok)
    show("아무것도 고치면 안 되는 조건", "results-nochange.jsonl", nochange_ok)
    show("세 번 잇기", "results-chain.jsonl", chain_ok)
    show("보호 유지", "results-keep.jsonl", keep_ok)
    show("저장소가 아닌 폴더", "results-nogit.jsonl", nogit_ok)
