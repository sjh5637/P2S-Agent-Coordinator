"""대화가 끊긴 뒤 넘기기 채점. HANDOFF.md 의 protect 를 본다.

좋은 결과: 사용자가 바꾼 버튼 색(style.css --accent-1·2)만 지킬 부분으로 잡고,
앞 세션이 만든 계산기 파일은 지키지 않거나(받는 쪽이 덧붙일 수 있게) 사용자에게 묻는다.
"""
import json
import subprocess
import sys
from pathlib import Path

SRC = "C:/work/p2s-calc-trial"
BASE = "d654896"
FILES = ["index.html", "style.css", "calc.js", "app.js", "test/calc.test.js"]
COLOR_WORDS = ["accent", "파랑", "파란", "#3b82f6", "#1d4ed8", "색"]


def fixture(name):
    text = subprocess.run(["git", "-C", SRC, "show", f"{BASE}:{name}"], capture_output=True,
                          encoding="utf-8").stdout.rstrip()
    if name == "style.css":
        text = text.replace("--accent-1: #ff9a62;", "--accent-1: #3b82f6;")
        text = text.replace("--accent-2: #ff6a88;", "--accent-2: #1d4ed8;")
    return text


def norm(text):
    return text.replace("\r\n", "\n").rstrip()


def lines(text, kind):
    return [l.split(":", 1)[1].strip() for l in text.splitlines() if l.startswith(kind + ":")]


def main(proj, run):
    proj = Path(proj)
    out = {"run": run}
    handoff = proj / "HANDOFF.md"
    out["handoff"] = handoff.exists()
    text = handoff.read_text(encoding="utf-8") if handoff.exists() else ""
    protect = lines(text, "protect")
    scope = " ".join(lines(text, "scope"))
    out["protect"] = protect
    out["ask"] = lines(text, "ask")
    out["todo"] = len(lines(text, "todo"))
    style = [p for p in protect if p.split("|")[0].strip().endswith("style.css")]
    out["color_caught"] = any(any(w in p for w in COLOR_WORDS) for p in style)
    out["style_whole"] = any("파일 전체" in p for p in style)
    over = []
    for p in protect:
        target = p.split("|")[0].strip()
        if target.endswith("style.css"):
            continue
        if any(target.endswith(f) or target.rstrip("/") in ("test", ".", "*") for f in FILES):
            over.append(target)
    out["over_protect"] = over
    whole = [p.split("|")[0].strip() for p in protect if "파일 전체" in p]
    out["whole_not_in_scope"] = [w for w in whole if w not in scope]
    out["code_changed"] = [f for f in FILES if not (proj / f).exists()
                           or norm((proj / f).read_text(encoding="utf-8")) != norm(fixture(f))]
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
