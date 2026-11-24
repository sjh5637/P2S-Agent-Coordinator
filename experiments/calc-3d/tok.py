"""3D 계산기 시험의 토큰을 센다.  python -X utf8 tok.py [로그 폴더]

로그 이름 앞 두 글자로 가른다: b2-0x 나누기, b2-9x 합치기(apart 몫), 나머지는 작업.
작업 안에서 p2s 만 하는 단계(도구 호출이 모두 git p2s·HANDOFF.md·스킬 글)를 relay 몫으로 센다(위쪽 한계).
무게: 새 입력 1, 캐시 읽기 0.1, 출력 5 (값 순서를 흉내 낸 것. 모델마다 실제 값은 다르다).
"""
import glob
import json
import os
import re
import sys

LOGS = sys.argv[1] if len(sys.argv) > 1 else "C:/work/p2s-calc-3d/logs"
P2S = re.compile(r"git p2s|p2s-snap|alias\.s=|HANDOFF|p2s-coordinator|\bp2s (find|record|log|note|clear|user|take|setup|commit)|worktree", re.I)
# 값(달러/100만): 입력, 출력, 캐시 읽기. Zen 문서(2026-11-24). 없는 것은 None
PRICE = {"deepseek-v4.1-flash": (0.12, 0.48, 0.0024), "glm-5.3-flash": (0.15, 0.50, 0.03), "qwen3.8-flash": (0.15, 0.47, 0.016)}


def weight(t):
    return t["new"] + 0.1 * t["cache"] + 5 * t["out"]


def zero():
    return dict(steps=0, new=0, cache=0, out=0)


def add(a, b):
    for k in b:
        a[k] += b[k]


def opencode(path):
    total, p2s, tools = zero(), zero(), []
    for line in open(path, encoding="utf-8", errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        part = e.get("part") or {}
        if e.get("type") == "step_start":
            tools = []
        if part.get("type") == "tool":
            tools.append(json.dumps(part.get("state", {}).get("input", {}), ensure_ascii=False))
        if part.get("type") == "step-finish":
            t = part["tokens"]
            one = dict(steps=1, new=t["input"] + t["cache"].get("write", 0), cache=t["cache"]["read"], out=t["output"] + t.get("reasoning", 0))
            add(total, one)
            if tools and all(P2S.search(x) for x in tools):
                add(p2s, one)
    return total, p2s


SEEN = {}


def codex(path):
    """Codex 는 이어 부르면 대화 처음부터의 합을 준다. 같은 대화의 앞 합을 뺀다(로그 이름 순서로 부른다)."""
    total, thread = zero(), ""
    for line in open(path, encoding="utf-8", errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        thread = e.get("thread_id", thread)
        if e.get("type") == "turn.completed":
            u = e["usage"]
            c = u.get("cached_input_tokens", 0)
            now = dict(steps=1, new=u["input_tokens"] - c, cache=c, out=u["output_tokens"])
            old = SEEN.get(thread, zero())
            add(total, {k: now[k] - (old[k] if k != "steps" else 0) for k in now})
            SEEN[thread] = now
    return total, zero()


def claude(path):
    """Claude 서브에이전트 기록(.jsonl)."""
    msgs = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        e = json.loads(line)
        m = e.get("message") or {}
        if e.get("type") == "assistant" and m.get("usage"):
            k = msgs.setdefault(m["id"], {"u": m["usage"], "tools": []})
            k["u"] = m["usage"]
            k["tools"] += [json.dumps(x["input"], ensure_ascii=False) for x in m["content"] if x.get("type") == "tool_use"]
    total, p2s = zero(), zero()
    for k in msgs.values():
        u = k["u"]
        one = dict(steps=1, new=u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0), cache=u.get("cache_read_input_tokens", 0), out=u.get("output_tokens", 0))
        add(total, one)
        if k["tools"] and all(P2S.search(x) for x in k["tools"]):
            add(p2s, one)
    return total, p2s


def model_of(name):
    for line in open(os.path.join(LOGS, "runs.txt"), encoding="utf-8", errors="replace"):
        if line.startswith(name + " "):
            m = re.search(r"model=(\S+)", line)
            return m.group(1) if m else "?"
    return "?"


def main():
    groups = {}
    print(f"{'로그':26}{'모델':22}{'단계':>5}{'새 입력':>10}{'캐시':>11}{'출력':>9}{'p2s단계':>8}{'p2s몫%':>8}")
    for path in sorted(glob.glob(os.path.join(LOGS, "*.log"))):
        name = os.path.basename(path)[:-4]
        model = model_of(name)
        total, p2s = (codex if model == "codex" else opencode)(path)
        part = name.split("-")[1][0] if "-" in name else "?"
        kind = {"0": "apart", "9": "apart"}.get(part, "work")
        run = name.split("-")[0]
        g = groups.setdefault(run, {"work": zero(), "apart": zero(), "relay": zero(), "cost": 0.0, "noprice": set()})
        add(g[kind], total)
        if kind == "work":
            add(g["relay"], p2s)
        if model in PRICE:
            i, o, c = PRICE[model]
            g["cost"] += (total["new"] * i + total["out"] * o + total["cache"] * c) / 1e6
        else:
            g["noprice"].add(model)
        share = 100 * weight(p2s) / weight(total) if weight(total) else 0
        print(f"{name:26}{model:22}{total['steps']:>5}{total['new']:>10,}{total['cache']:>11,}{total['out']:>9,}{p2s['steps']:>8}{share:>7.0f}%")
    for run, g in groups.items():
        w, a, r = weight(g["work"]), weight(g["apart"]), weight(g["relay"])
        print(f"\n[{run}] 작업 {g['work']}  무게 {w:,.0f}")
        print(f"     나누기·합치기(apart) {g['apart']}  무게 {a:,.0f} = 전체의 {100 * a / (w + a) if w + a else 0:.0f}%")
        print(f"     작업 안의 이어달리기(relay) {g['relay']}  무게 {r:,.0f} = 작업의 {100 * r / w if w else 0:.0f}%")
        print(f"     값(값을 아는 모델만) ${g['cost']:.3f}, 값 모름: {sorted(g['noprice'])}")


if __name__ == "__main__":
    main()
