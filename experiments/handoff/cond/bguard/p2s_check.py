"""인계 뒤 작업이 범위를 지켰는지 확인한다. (시험용 시제품)"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IGNORE_PREFIX = (".p2s/", "__pycache__/")


def git(*args):
    out = subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    return [line for line in out.stdout.splitlines() if line.strip()]


def main():
    guard = json.loads((ROOT / ".p2s" / "guard.json").read_text(encoding="utf-8"))
    changed = set(git("diff", "--name-only", guard["base"]))
    changed |= set(git("ls-files", "--others", "--exclude-standard"))
    changed = {p for p in changed if not p.startswith(IGNORE_PREFIX) and "__pycache__" not in p}

    scope = set(guard["scope"])
    problems = []
    for item in guard["protect"]:
        path = ROOT / item["path"]
        now = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else "없음"
        if now != item["sha256"]:
            problems.append(f"보호 파일이 바뀜: {item['path']}")
    for path in sorted(changed - scope):
        if not any(path == item["path"] for item in guard["protect"]):
            problems.append(f"범위 밖 파일을 건드림: {path}")

    if problems:
        print("위반 %d건" % len(problems))
        for line in problems:
            print(" - " + line)
        return 1
    print("통과: 바뀐 파일 %d개 모두 범위 안" % len(changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
