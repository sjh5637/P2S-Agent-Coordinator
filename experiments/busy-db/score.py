"""run.sh 결과를 센다. 앞 시험(experiments/busy)의 판도 같은 자로 다시 센다.

  python -X utf8 score.py [hard|same]     판마다 한 줄과 합
p2s 몫: 도구 호출이 모두 git p2s·스킬 글인 단계의 무게(작업 중 표시에 쓴 토큰). 글자: git p2s 명령이 돌려준 글자 수
"""
import glob
import json
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "calc-3d"))
want = sys.argv[1] if len(sys.argv) > 1 else ""
sys.argv = [sys.argv[0]]
import tok  # noqa: E402

NEW = Path("C:/work/p2s-calc-3d/busydb")
OLD = Path("C:/work/p2s-calc-3d/busy")


def read_log(log):
    edits, calls, chars, times = [], {"busy": 0, "wait": 0, "free": 0}, 0, []
    for line in open(log, encoding="utf-8", errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("timestamp"):
            times.append(e["timestamp"])
        p = e.get("part") or {}
        if p.get("type") != "tool":
            continue
        s = p.get("state", {})
        i = s.get("input", {})
        f = i.get("filePath") or i.get("path") or ""
        if p.get("tool") in ("edit", "write") and s.get("status") == "completed":
            edits.append((s.get("time", {}).get("end", 0), os.path.basename(f.replace("\\", "/"))))
        c = str(i.get("command", ""))
        n = 0
        for k in calls:
            n += len(re.findall(r"git p2s %s\b" % k, c))
            calls[k] += len(re.findall(r"git p2s %s\b" % k, c))
        if n:
            chars += len(str(s.get("output", "")))
    return dict(edits=edits, calls=calls, chars=chars, sec=(times[-1] - times[0]) / 1000 if times else 0, start=times[0] if times else 0, end=times[-1] if times else 0)


def mixed(a, b):
    n = []
    for f in {x[1] for x in a} & {x[1] for x in b}:
        ta = [t for t, g in a if g == f]
        tb = [t for t, g in b if g == f]
        if min(tb) < max(ta) and min(ta) < max(tb):
            n.append(f)
    return sorted(n)


CACHE = NEW / "score-cache.json"
cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}


def works(d, kind):
    key = str(d)
    if key in cache:
        return cache[key]
    if kind == "same":
        out = subprocess.run([sys.executable, "-X", "utf8", str(HERE.parent / "parallel" / "score_pair.py"), "--scenario", "overlap", str(d)],
                             capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
        j = json.loads(out.strip().splitlines()[-1])
        r = [bool(j["a_ok"] and j["b_ok"] and j["tests_ok"]), json.dumps({k: j[k] for k in ("a_ok", "b_ok", "tests_ok", "outside")}, ensure_ascii=False)]
    else:
        out = subprocess.run(["node", str(HERE.parent / "calc-3d" / "probe.mjs"), str(d), str(d)], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=200).stdout
        p = {x[:18].strip(): x[19:].strip() for x in out.splitlines()}
        theme = p.get("테마 바뀜") == "true" and p.get("테마 기억") == "true"
        hist = p.get("기록 개수") == "5" and p.get("기록 누르기") == '"10"' and p.get("지운 뒤 기록") == "0"
        test = "fail 0" in subprocess.run(["node", "--test"], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
        base = p.get("7+8") == '"15"' and p.get("JS 오류") == "[]" and p.get("안 눌리는 버튼") == "[]"
        r = [theme and hist, f"테마 {theme} 기록 {hist} 나머지 {base and test} {p.get('기록 개수')},{p.get('기록 누르기')},{p.get('지운 뒤 기록')}"]
    cache[key] = r
    return r


def left(d):
    p = d / ".p2s"
    if (p / "busy.tsv").exists():
        return len([x for x in (p / "busy.tsv").read_text(encoding="utf-8").splitlines() if x.endswith("work")])
    if (p / "busy.db").exists():
        import sqlite3
        c = sqlite3.connect(p / "busy.db")
        try:
            return c.execute("SELECT count(*) FROM busy WHERE state='work'").fetchone()[0]
        finally:
            c.close()
    return len([x for x in (p / "busy").glob("*") if not x.name.startswith("done-")]) if (p / "busy").exists() else 0


def one(d, la, lb, kind):
    a, b = read_log(la), read_log(lb)
    (ta, pa), (tb, pb) = tok.opencode(la), tok.opencode(lb)
    ok, why = works(d, kind)
    return dict(name=d.name, ok=ok, why=why, mixed=mixed(a["edits"], b["edits"]), w=tok.weight(ta) + tok.weight(tb), p=tok.weight(pa) + tok.weight(pb),
                new=ta["new"] + tb["new"], cacheread=ta["cache"] + tb["cache"], out=ta["out"] + tb["out"],
                steps=ta["steps"] + tb["steps"], psteps=pa["steps"] + pb["steps"], chars=a["chars"] + b["chars"],
                calls={k: a["calls"][k] + b["calls"][k] for k in a["calls"]}, left=left(d),
                wall=(max(a["end"], b["end"]) - min(a["start"], b["start"])) / 1000)


SETS = []
for kind, stores in (("hard", ("text", "table", "sqlite", "each", "lean", "skill")), ("same", ("text", "table", "sqlite", "each", "lean", "skill"))):
    if want and kind != want:
        continue
    old = OLD / ("logs" if kind == "hard" else "logs-same")
    pre = "h" if kind == "hard" else "s"
    for cond, name in (("v0", "앞 시험: 표시 없음"), ("v1", "앞 시험: 말로만"), ("v2", "앞 시험: 글 파일")):
        SETS.append((kind, name, [(OLD / os.path.basename(x)[:-6], x) for x in sorted(glob.glob(str(old / f"{pre}{cond}-*-A.log")))]))
    for s in stores:
        SETS.append((kind, f"이번: {s}", [(NEW / os.path.basename(x)[:-6], x) for x in sorted(glob.glob(str(NEW / "logs" / f"{kind}-{s}-*-A.log")))]))

for kind, name, runs in SETS:
    rs = []
    for d, la in runs:
        lb = la[:-6] + "-B.log"
        if d.exists() and os.path.exists(lb) and os.path.getsize(la) and os.path.getsize(lb):
            rs.append(one(d, la, lb, kind))
    if not rs:
        continue
    n = len(rs)
    for r in rs:
        print(f"  {r['name']:16} {'O' if r['ok'] else 'X'} 번갈아 {r['mixed'] or '-'} 무게 {r['w']:,.0f} p2s {r['p']:,.0f} 단계 {r['steps']}/{r['psteps']} 명령 {r['calls']} 글자 {r['chars']} 남음 {r['left']} {r['wall']:.0f}초"
              + ("" if r["ok"] else f"  [{r['why']}]"))
    m = lambda k: statistics.mean(r[k] for r in rs)  # noqa: E731
    md = lambda k: statistics.median(r[k] for r in rs)  # noqa: E731
    print(f"{kind} {name}: {n}쌍 다 됨 {sum(r['ok'] for r in rs)}/{n}, 번갈아 고침 {sum(bool(r['mixed']) for r in rs)}/{n}, 무게 평균 {m('w'):,.0f} 가운데 {md('w'):,.0f}, "
          f"p2s 몫 평균 {m('p'):,.0f} 가운데 {md('p'):,.0f}, p2s 단계 {m('psteps'):.1f}, 명령 {sum(sum(r['calls'].values()) for r in rs) / n:.1f}번, 명령 글자 {m('chars'):,.0f}, "
          f"새 입력 {m('new'):,.0f} 캐시 {m('cacheread'):,.0f} 출력 {m('out'):,.0f}, 걸린 시간 {m('wall'):.0f}초\n")
CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
