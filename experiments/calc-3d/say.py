"""OpenCode 로그의 말과 p2s 명령을 보여 준다.  python say.py <로그> [calls]"""
import json
import sys

calls = len(sys.argv) > 2
texts = []
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    try:
        part = json.loads(line).get("part", {})
    except ValueError:
        continue
    if part.get("type") == "text":
        texts.append(part.get("text", ""))
    if calls and part.get("type") == "tool":
        s = part.get("state", {})
        i = json.dumps(s.get("input", {}), ensure_ascii=False)
        print("CALL", part.get("tool"), i[:300])
        print("   =>", str(s.get("output", s.get("error", "")))[:500].replace("\n", "\n      "))
if not calls:
    print(texts[-1] if texts else "(말 없음)")
