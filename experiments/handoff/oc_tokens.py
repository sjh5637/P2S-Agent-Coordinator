"""opencode json 로그에서 토큰 합계를 뽑는다."""

import json
import sys
from pathlib import Path

for path in sorted(Path(sys.argv[1]).glob("*-x*.log")):
    total = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    steps = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip().lstrip("﻿")
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except Exception:
            continue
        if ev.get("type") != "step_finish":
            continue
        tok = ev.get("part", {}).get("tokens", {})
        steps += 1
        total["input"] += tok.get("input", 0)
        total["output"] += tok.get("output", 0)
        total["reasoning"] += tok.get("reasoning", 0)
        cache = tok.get("cache", {})
        total["cache_read"] += cache.get("read", 0)
        total["cache_write"] += cache.get("write", 0)
    grand = sum(total.values())
    print(f"{path.stem:9} steps={steps:2} total={grand:7} out={total['output']:5} in={total['input']:6} cache_read={total['cache_read']:7}")
