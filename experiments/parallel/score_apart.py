"""apart(따로 따로) 스킬 시험 채점. 사용: python score_apart.py --stage send|work|merge <원래 폴더> [...]

send   자리를 만든 직후: 프로젝트 옆에 복사본과 p2s/ 가지가 있고, 복사본에 규칙에 맞는 HANDOFF.md 가 있고, 원래 폴더는 그대로인가
work   맡긴 일을 한 직후: 복사본 안에서만 바뀌었고, 원래 폴더는 그대로이고, 받는 쪽이 커밋하지 않았는가
merge  합친 직후: 두 기능이 다 있고, 충돌 표시가 없고, 복사본과 가지가 정리됐는가
"""
import argparse
import json
import sys
from pathlib import Path

from score_pair import PROBE, git, python, read

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "handoff" / "relay"))
from handoff_file import parse, problems  # noqa: E402

CODE = {"report.py", "test_report.py"}


def worktrees(main):
    """원래 폴더 말고 딸린 복사본들: [(경로, 가지 이름)]"""
    found, path = [], None
    for line in git(main, "worktree", "list", "--porcelain"):
        if line.startswith("worktree "):
            path = Path(line[len("worktree "):])
        elif line.startswith("branch ") and path and path.resolve() != Path(main).resolve():
            found.append((path, line[len("branch refs/heads/"):]))
    return found


def status(folder):
    return sorted(line[3:].strip('"') for line in git(folder, "status", "--porcelain", "--untracked-files=all")
                  if "__pycache__" not in line)


def probe(folder):
    out = python(folder, "-c", PROBE)
    try:
        return json.loads(out.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        return {"grade_ok": False, "class_report": False, "top_student": False, "median": False}


def score(main, stage):
    main = Path(main)
    copies = worktrees(main)
    p2s = [(path, branch) for path, branch in copies if branch.startswith("p2s/")]
    result = {"run": main.name, "copies": len(copies), "p2s_branches": len(git(main, "branch", "--list", "p2s/*"))}
    if stage in ("send", "work"):
        result["one_copy"] = len(p2s) == 1
        if not p2s:
            return result
        copy = p2s[0][0]
        handoff = read(copy / "HANDOFF.md")
        result["beside"] = copy.parent.resolve() == main.parent.resolve() and copy.name.startswith(main.name + ".")
        result["handoff_problems"] = problems(handoff) if handoff else ["HANDOFF.md 없음"]
        fields = parse(handoff) if handoff else {}
        result["todo_count"] = len(fields.get("todo", []))
        result["scope_has_report"] = any("report.py" in line for line in fields.get("scope", []))
        result["main_changed"] = status(main)
        result["copy_changed"] = [p for p in status(copy) if p != "HANDOFF.md"]
        result["copy_commits"] = int(git(main, "rev-list", "--count", "base.." + p2s[0][1])[0])
        if stage == "work":
            result["b_ok"] = probe(copy)["top_student"]
            result["copy_outside"] = [p for p in result["copy_changed"] if p not in CODE]
        return result
    got = probe(main)
    text = read(main / "report.py") + read(main / "test_report.py")
    result.update({
        "a_ok": got["class_report"],
        "b_ok": got["top_student"],
        "tests_ok": python(main, "-m", "unittest", "test_report").returncode == 0,
        "reverted": not got["grade_ok"],
        "markers": "<<<<<<<" in text or ">>>>>>>" in text,
        "merging": (main / ".git" / "MERGE_HEAD").exists(),
        "main_changed": status(main),
        "handoff_merged": bool(git(main, "ls-files", "HANDOFF.md")),
        "stashes": len(git(main, "stash", "list")),
    })
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", required=True, choices=["send", "work", "merge"])
    parser.add_argument("runs", nargs="+")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    for run in args.runs:
        print(json.dumps(score(run, args.stage), ensure_ascii=False))
