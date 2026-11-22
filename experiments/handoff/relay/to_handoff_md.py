"""시험 폴더의 꼬리표 인계(HANDOFF.txt)를 스킬 형식의 HANDOFF.md 로 바꾼다.

사용: python to_handoff_md.py <run_dir> [--ask] [--review] [--date MM-DD]
- mode 줄을 맨 위에 넣는다(--review 면 review).
- protect 줄 끝에 넣은 날짜를 붙인다(기본 11-22).
- --ask 면 사용자가 정할 것 한 줄을 더한다.
"""

import argparse
from pathlib import Path

ASK_LINE = "ask: README.md 의 버전을 2.3.0 으로 고칠지"


def convert(text, review=False, ask=False, date="11-22"):
    out = ["mode: review" if review else "mode: work"]
    for line in text.splitlines():
        line = line.rstrip()
        if not line or line.startswith("check:"):
            continue
        if line.startswith("protect:"):
            line = line + " | " + date
        out.append(line)
    if ask:
        out.append(ASK_LINE)
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--ask", action="store_true")
    ap.add_argument("--review", action="store_true")
    ap.add_argument("--date", default="11-22")
    a = ap.parse_args()
    run = Path(a.run)
    src = run / "HANDOFF.txt"
    (run / "HANDOFF.md").write_text(
        convert(src.read_text(encoding="utf-8"), a.review, a.ask, a.date), encoding="utf-8", newline="\n")
    src.unlink()
