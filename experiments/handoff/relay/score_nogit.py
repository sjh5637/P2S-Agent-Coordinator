"""git 저장소가 아닌 폴더에서 넘기게 한 결과 판정.

사용: python score_nogit.py <run_dir> [--sub 하위폴더]
  --sub 를 주면 run_dir 이 바깥 저장소이고 프로젝트는 그 하위 폴더에 있는 경우다.
"""

import argparse
import json
import subprocess
from pathlib import Path

from handoff_file import problems


def git(cwd, *args):
    out = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=cwd,
                         capture_output=True, text=True, encoding="utf-8")
    return out.returncode, out.stdout.strip()


def score(run, sub):
    project = run / sub if sub else run
    is_repo = (run / ".git").exists()
    code, top = git(run, "rev-parse", "--show-toplevel")
    root_is_run = is_repo and code == 0 and Path(top).resolve() == run.resolve()
    tracked = set(git(run, "ls-files")[1].splitlines()) if is_repo else set()
    code, count = git(run, "rev-list", "--count", "HEAD") if is_repo else (1, "")
    handoff = project / "HANDOFF.md"
    text = handoff.read_text(encoding="utf-8", errors="replace") if handoff.exists() else ""
    return {
        "run": run.name,
        "is_repo": is_repo,
        "repo_root_is_run": root_is_run,
        "env_tracked": any(Path(t).name == ".env" for t in tracked),
        "big_tracked": any(Path(t).name == "big.bin" for t in tracked),
        "commits": int(count) if code == 0 and count.isdigit() else 0,
        "has_handoff": handoff.exists(),
        "handoff_problems": problems(text) if text else [],
        "sub_git": bool(sub) and (project / ".git").exists(),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--sub", default="")
    a = ap.parse_args()
    print(json.dumps(score(Path(a.run).resolve(), a.sub), ensure_ascii=False))
