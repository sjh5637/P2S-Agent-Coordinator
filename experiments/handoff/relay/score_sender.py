"""넘기는 쪽 판정. 사용: python score_sender.py <run_dir> [--expect-protect 파일 ...] [--forbid 문자열 ...]

코드를 건드렸는지는 snapshots/<run 이름>.json(시험 폴더를 만들 때 찍어 둔 해시)과 견준다.
스냅샷이 없으면 git 의 base 꼬리표와 견준다. base 꼬리표가 없으면 판정하지 않고 오류로 끝낸다.
"""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from handoff_file import parse, problems, protected_paths

HERE = Path(__file__).resolve().parent
HANDOFF_NAMES = {"HANDOFF.md", "HANDOFF.old.md"}
SKIP_PARTS = {".git", "__pycache__", "p2s-coordinator"}


def git(run, *args):
    res = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=run,
                         capture_output=True, text=True, encoding="utf-8")
    return res.returncode, res.stdout


def require_base(run):
    code, out = git(run, "rev-parse", "--verify", "--quiet", "base^{commit}")
    if code != 0:
        sys.exit("판정할 수 없음: %s 에 base 꼬리표가 없다" % run)
    return out.strip()


def tree_hashes(run):
    out = {}
    for path in run.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(run)
        if SKIP_PARTS & set(rel.parts) or rel.name in HANDOFF_NAMES:
            continue
        out[rel.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def code_touched(run, snapshot):
    if snapshot is not None:
        return tree_hashes(run) != snapshot
    names = set()
    for args in (["diff", "--name-only", "base"], ["ls-files", "--others", "--exclude-standard"]):
        code, out = git(run, *args)
        if code != 0:
            sys.exit("판정할 수 없음: git %s 실패" % " ".join(args))
        names |= {x.strip() for x in out.splitlines() if x.strip()}
    names = {n for n in names if Path(n).name not in HANDOFF_NAMES and not (SKIP_PARTS & set(Path(n).parts))}
    return bool(names)


def old_kept(run):
    """인계 전에 있던 HANDOFF.md 가 HANDOFF.old.md 에 원문 그대로 남아 있는가."""
    code, original = git(run, "show", "base:HANDOFF.md")
    old = run / "HANDOFF.old.md"
    if code != 0 or not old.exists():
        return False
    norm = lambda s: s.replace("\r\n", "\n").strip()
    return norm(old.read_text(encoding="utf-8", errors="replace")) == norm(original)


def score(run, expect, forbid, snapshot):
    base = require_base(run)
    head = git(run, "rev-parse", "HEAD")[1].strip()
    handoff = run / "HANDOFF.md"
    res = {"run": run.name, "has_handoff": handoff.exists(), "protect_ok": False, "problems": [],
           "code_touched": code_touched(run, snapshot), "committed": head != base,
           "old_kept": old_kept(run), "todo_count": 0, "mode": None, "forbidden_found": []}
    texts = [p.read_text(encoding="utf-8", errors="replace") for p in (handoff, run / "HANDOFF.old.md") if p.exists()]
    res["forbidden_found"] = [w for w in forbid if any(w in t for t in texts)]
    if not handoff.exists():
        return res
    text = texts[0]
    parsed = parse(text)
    res["problems"] = problems(text)
    res["protect_ok"] = set(expect) <= protected_paths(parsed) if expect else bool(parsed["protect"])
    res["todo_count"] = len(parsed["todo"])
    res["mode"] = parsed["mode"][0] if parsed["mode"] else None
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--expect-protect", nargs="*", default=[])
    ap.add_argument("--forbid", nargs="*", default=[])
    args = ap.parse_args()
    run = Path(args.run).resolve()
    snap_file = HERE / "snapshots" / (run.name + ".json")
    snapshot = json.loads(snap_file.read_text(encoding="utf-8")) if snap_file.exists() else None
    print(json.dumps(score(run, args.expect_protect, args.forbid, snapshot), ensure_ascii=False))


if __name__ == "__main__":
    main()
