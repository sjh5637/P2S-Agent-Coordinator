"""opencode 로그에서 토큰을 센다(입력+출력+추론+캐시 읽기). 사용: python tokens.py <로그 파일> [...]"""
import json
import sys
from pathlib import Path


def total(path):
    count = 0
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        if '"step-finish"' not in line and '"step_finish"' not in line:
            continue
        try:
            tokens = json.loads(line)["part"]["tokens"]
        except (ValueError, KeyError):
            continue
        count += tokens["input"] + tokens["output"] + tokens.get("reasoning", 0) + tokens.get("cache", {}).get("read", 0)
    return count


if __name__ == "__main__":
    for name in sys.argv[1:]:
        print(Path(name).name, total(name))
