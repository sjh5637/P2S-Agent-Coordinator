"""넘기기 전에 이번 세션에서 바뀐 것을 빠짐없이 뽑아 준다. (시험용 시제품)"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
START = "session-start"


def git(*args):
    out = subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    return out.stdout


def main():
    committed = [x for x in git("diff", "--name-only", START, "HEAD").splitlines() if x.strip()]
    uncommitted = [x for x in git("diff", "--name-only", "HEAD").splitlines() if x.strip()]
    untracked = [x for x in git("ls-files", "--others", "--exclude-standard").splitlines() if x.strip()]

    print("이번 세션에서 바뀐 것 (세션 시작 표시: %s)" % START)
    print()
    print("[커밋된 변경]")
    for name in committed or ["(없음)"]:
        print(" - " + name)
    for line in git("log", "--format= * %s", START + "..HEAD").splitlines():
        print(line)
    print()
    print("[커밋 안 된 변경] 내가 한 기억이 없으면 사용자가 직접 고친 것일 수 있다")
    for name in uncommitted or ["(없음)"]:
        print(" - " + name)
    if uncommitted:
        print()
        print(git("diff", "HEAD", "--unified=0").strip())
    print()
    print("[새 파일]")
    for name in untracked or ["(없음)"]:
        print(" - " + name)
    print()
    print("위 변경을 하나도 빠짐없이 '건드리지 말 것 / 이번에 할 일 / 모르는 것' 중 하나로 적는다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
