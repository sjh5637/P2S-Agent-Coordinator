"""어디에 토큰이 샜나: 스킬 글을 읽은 단계, p2s 속을 뒤진 단계, p2s 명령만 부른 단계 수와 무게."""
import glob, json, os, re, sys
import tok
KIND = [("스킬 글 읽기", re.compile(r"p2s-coordinator[\/]+(SKILL|relay|apart|example)")),
        ("스크립트·.p2s 속 뒤지기", re.compile(r"p2s-snap\.sh(?!'\" s setup)|\.p2s[\/]+(objects|index|snap|before|user|unsure)|zlib|GIT_DIR=")),
        ("HANDOFF.md 읽고 쓰기", re.compile(r"HANDOFF\.md")),
        ("git p2s 명령", re.compile(r"git (-C \S+ )?p2s |alias\.s="))]
out = {}
for path in sorted(glob.glob(os.path.join(tok.LOGS, "b2-*.log"))):
    name = os.path.basename(path)[:-4]
    if tok.model_of(name) == "codex":
        continue
    tools = []
    for line in open(path, encoding="utf-8", errors="replace"):
        try: e = json.loads(line)
        except ValueError: continue
        part = e.get("part") or {}
        if e.get("type") == "step_start": tools = []
        if part.get("type") == "tool": tools.append(json.dumps(part.get("state", {}).get("input", {}), ensure_ascii=False))
        if part.get("type") == "step-finish" and tools and all(tok.P2S.search(x) or KIND[1][1].search(x) for x in tools):
            t = part["tokens"]; one = dict(steps=1, new=t["input"], cache=t["cache"]["read"], out=t["output"] + t.get("reasoning", 0))
            j = " ".join(tools)
            for k, r in KIND:
                if r.search(j):
                    d = out.setdefault(("apart" if name[3] in "09" else "work", k), tok.zero()); tok.add(d, one); break
for (g, k), v in sorted(out.items()):
    print(f"{g:6}{k:22}{v['steps']:>4}단계  새 {v['new']:>8,}  캐시 {v['cache']:>10,}  출력 {v['out']:>7,}  무게 {tok.weight(v):>10,.0f}")
