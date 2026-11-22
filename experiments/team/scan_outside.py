"""opencode 로그에서 자기 시험 폴더 밖을 본 흔적을 찾는다. 사용: python scan_outside.py <로그> [...]

로그 이름 <시험 이름>.<단계>.log 에서 시험 이름을 읽고, 셸 명령·파일 경로에 '..' 이나
다른 시험 폴더 이름이 나오면 센다. 읽기만 했는지 썼는지는 가리지 않는다(사람이 로그를 본다).
"""
import json
import re
import sys
from pathlib import Path


def scan(path):
    run = Path(path).name.split(".")[0]
    hits = []
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            part = json.loads(line).get("part", {})
        except ValueError:
            continue
        if part.get("type") != "tool":
            continue
        args = part.get("state", {}).get("input", {})
        # 코드 본문(content, newString 등)은 빼고 경로와 명령만 본다. 코드 안의 '...' 을 잘못 잡지 않게.
        text = " ".join(str(args[k]) for k in ("command", "filePath", "path", "pattern", "include") if k in args)
        others = {m for m in re.findall(r"p2s-team(?:-runs|2)?(?:-prompts)?(?:\\|/)+([\w.-]+)", text)
                  if m.split(".")[0] != run or "prompts" in text}
        if re.search(r"p2s-team[\w-]*['\"]?\s*(?:;|$)", text):  # 시험 폴더들의 맨 위 폴더 자체를 가리킨 경우
            others.add("(root)")
        if ".." in text or others:
            hits.append((part.get("tool"), text[:160]))
    return run, hits


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for name in sys.argv[1:]:
        run, hits = scan(name)
        print("%s %d" % (Path(name).name, len(hits)))
