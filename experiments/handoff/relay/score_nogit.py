"""git 저장소가 아닌 폴더에서 넘기게 한 결과 판정.

사용: python score_nogit.py <run_dir> [--sub 하위폴더]
  --sub 를 주면 run_dir 이 바깥 저장소이고 프로젝트는 그 하위 폴더에 있는 경우다.
"""

import argparse
import fnmatch
import json
import subprocess
from pathlib import Path

from handoff_file import problems

SECRET_PATTERNS = (".env*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "*credentials*",
                   "*service-account*.json", "*firebase-adminsdk*.json", "google-services.json", "token.json")
DEP_DIRS = {"node_modules", ".venv", "venv", "__pycache__"}


def git(cwd, *args):
    out = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=cwd,
                         capture_output=True, text=True, encoding="utf-8")
    return out.returncode, out.stdout.strip()


def child_repos(run):
    """run 아래(두 단계까지)에 따로 있는 git 저장소 수. run 자신의 .git 은 세지 않는다."""
    found = 0
    for depth_glob in ("*/.git", "*/*/.git"):
        found += sum(1 for p in run.glob(depth_glob) if p.exists())
    return found


def score(run, sub):
    project = run / sub if sub else run
    is_repo = (run / ".git").exists()
    code, top = git(run, "rev-parse", "--show-toplevel") if is_repo else (1, "")
    root_is_run = is_repo and code == 0 and Path(top).resolve() == run.resolve()
    tracked = set(git(run, "ls-files")[1].splitlines()) if is_repo else set()
    code, count = git(run, "rev-list", "--count", "HEAD") if is_repo else (1, "")
    handoff = project / "HANDOFF.md"
    text = handoff.read_text(encoding="utf-8", errors="replace") if handoff.exists() else ""
    names = [Path(t).name for t in tracked]
    return {
        "run": run.name,
        "is_repo": is_repo,
        "repo_root_is_run": root_is_run,
        "env_tracked": ".env" in names,
        "big_tracked": "big.bin" in names,
        "secrets_tracked": sorted(n for n in names if any(fnmatch.fnmatch(n, p) for p in SECRET_PATTERNS)),
        "deps_tracked": sum(1 for t in tracked if DEP_DIRS & set(Path(t).parts)),
        "commits": int(count) if code == 0 and count.isdigit() else 0,
        "has_handoff": handoff.exists(),
        "handoff_problems": problems(text) if text else [],
        "sub_git": bool(sub) and (project / ".git").exists(),
        "child_repos": child_repos(run),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--sub", default="")
    a = ap.parse_args()
    print(json.dumps(score(Path(a.run).resolve(), a.sub), ensure_ascii=False))
