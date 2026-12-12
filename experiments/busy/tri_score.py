"""tri.sh 결과를 센다.  python -X utf8 tri_score.py [이름 앞부분]

한 판마다: 일이 됐나(크롬으로 눌러 봄), 같은 파일을 번갈아 고쳤나, 걸린 시간, 에이전트별 무게, 표시 명령 수.
번갈아 고침: 두 에이전트가 같은 파일을 고친 시간대가 겹침(edit·write 도구만. 셸로 고친 것은 안 잡힌다).
"""
import datetime
import glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "calc-3d"))
R = Path(os.environ.get("R", "C:/work/p2s-calc-3d/tri"))
want = sys.argv[1] if len(sys.argv) > 1 else ""
sys.argv = [sys.argv[0], str(R / "logs")]
import tok  # noqa: E402

WANT = ("edit", "write", "multiedit", "apply_patch")
CMD = re.compile(r"git p2s (busy|wait|free)\b")


def iso(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def edits(kind, log):
    """(시각, 파일 이름) 목록과 표시 명령 수."""
    out, calls = [], {"busy": 0, "wait": 0, "free": 0}
    if kind == "o":
        for line in open(log, encoding="utf-8", errors="replace"):
            try:
                p = json.loads(line).get("part") or {}
            except ValueError:
                continue
            if p.get("type") != "tool":
                continue
            s = p.get("state", {})
            i = s.get("input", {})
            if p.get("tool") in WANT and s.get("status") == "completed":
                f = i.get("filePath") or i.get("path") or ""
                out.append((s.get("time", {}).get("end", 0) / 1000, os.path.basename(f.replace("\\", "/"))))
            for m in CMD.findall(str(i.get("command", ""))):
                calls[m] += 1
    elif kind == "c":
        for line in open(log, encoding="utf-8", errors="replace"):
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get("type") != "assistant":
                continue
            t = iso(e["written_at"]) if e.get("written_at") else 0
            for c in e["message"].get("content", []):
                if c.get("type") != "tool_use":
                    continue
                i = c.get("input", {})
                if c.get("name", "").lower() in WANT:
                    out.append((t, os.path.basename(str(i.get("file_path", "")).replace("\\", "/"))))
                for m in CMD.findall(str(i.get("command", ""))):
                    calls[m] += 1
    else:
        for line in open(log[:-4] + ".ts", encoding="utf-8", errors="replace"):
            t, _, raw = line.partition("\t")
            try:
                e = json.loads(raw)
                t = float(t)
            except ValueError:
                continue
            it = e.get("item") or {}
            if e.get("type") == "item.completed" and it.get("type") == "file_change":
                for ch in it.get("changes", []):
                    out.append((t, os.path.basename(str(ch.get("path", "")).replace("\\", "/"))))
            if e.get("type") == "item.started" and it.get("type") == "command_execution":
                for m in CMD.findall(it.get("command", "")):
                    calls[m] += 1
    return out, calls


def mixed(runs):
    """두 에이전트의 같은 파일 고침 시간대가 겹치는 파일."""
    res = set()
    for a in range(len(runs)):
        for b in range(a + 1, len(runs)):
            for f in {x[1] for x in runs[a]} & {x[1] for x in runs[b]}:
                ta = [t for t, g in runs[a] if g == f]
                tb = [t for t, g in runs[b] if g == f]
                if min(tb) < max(ta) and min(ta) < max(tb):
                    res.add(f)
    return sorted(res)


def tokens(kind, log):
    return {"o": tok.opencode, "c": tok.claude, "x": tok.codex}[kind](log)


def extra_copy(d):
    """셋째 일(복사 버튼)이 코드에 들어갔나. 크롬 시험은 하지 않고 글자로만 본다."""
    txt = "".join((Path(d) / f).read_text(encoding="utf-8", errors="replace") for f in ("index.html", "app.js") if (Path(d) / f).exists())
    return bool(re.search(r"복사", txt)) and bool(re.search(r"clipboard|execCommand", txt, re.I))


rows = []
for meta in sorted(glob.glob(str(R / (want + "*.meta")))):
    n = os.path.basename(meta)[:-5]
    d = R / n
    ag = []
    for line in open(meta, encoding="utf-8"):
        nm, k, t0, t1 = line.split()
        ag.append((nm, k, float(t0), float(t1)))
    ag.sort(key=lambda x: x[0])
    ev, calls, tk, pb = [], {"busy": 0, "wait": 0, "free": 0}, [], []
    for nm, k, t0, t1 in ag:
        log = str(R / "logs" / (nm + ".log"))
        e, c = edits(k, log)
        ev.append(e)
        pb.append(c["busy"])
        for key in calls:
            calls[key] += c[key]
        total, p2s = tokens(k, log)
        tk.append((tok.weight(total), tok.weight(p2s)))
    out = subprocess.run(["node", str(HERE.parent / "calc-3d" / "probe.mjs"), str(d), str(R / n)], capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=200).stdout
    p = {x[:18].strip(): x[19:].strip() for x in out.splitlines()}
    theme = p.get("테마 바뀜") == "true" and p.get("테마 기억") == "true"
    hist = p.get("기록 개수") == "5" and p.get("기록 누르기") == '"10"' and p.get("지운 뒤 기록") == "0"
    test = "fail 0" in subprocess.run(["node", "--test"], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    base = p.get("7+8") == '"15"' and p.get("JS 오류") == "[]" and p.get("안 눌리는 버튼") == "[]"
    cp = extra_copy(d) if len(ag) >= 3 else None
    wall = max(a[3] for a in ag) - min(a[2] for a in ag)
    m = mixed(ev)
    left = len([x for x in (d / ".p2s" / "busy.tsv").read_text(encoding="utf-8").splitlines() if x.strip()]) if (d / ".p2s" / "busy.tsv").exists() else 0
    ok = theme and hist and base and test and (cp is not False)
    rows.append((n, ok, len(m), wall, sum(w for w, _ in tk), sum(q for _, q in tk)))
    per = " ".join(f"{a[1]}:{a[3] - a[2]:.0f}s/{w / 1000:,.0f}k/busy{b}" for a, (w, _), b in zip(ag, tk, pb))
    print(f"{n:10} 테마 {'O' if theme else 'X'} 기록 {'O' if hist else 'X'} 나머지 {'O' if base and test else 'X'}"
          + (f" 복사 {'O' if cp else 'X'}" if cp is not None else "") + f" 섞임 {m or '-'} 전체 {wall:.0f}s 무게 {sum(w for w, _ in tk) / 1000:,.0f}k "
          f"[{per}] 표시 {calls['busy']} 기다림 {calls['wait']} 풀기 {calls['free']} 남은 표시 {left}"
          + ("" if ok else f"  [{p.get('테마 버튼')},{p.get('테마 바뀜')},{p.get('테마 기억')},{p.get('기록 개수')},{p.get('기록 누르기')},{p.get('지운 뒤 기록')},{p.get('안 눌리는 버튼')},{p.get('JS 오류')}]"))
print()
groups = {}
for n, ok, mx, wall, w, q in rows:
    g = re.sub(r"-\d+$", "", n)
    groups.setdefault(g, []).append((ok, mx, wall, w, q))
for g, v in groups.items():
    k = len(v)
    print(f"{g:8} {k}판: 다 됨 {sum(x[0] for x in v)}/{k}, 번갈아 고침 {sum(x[1] > 0 for x in v)}/{k}, 시간 평균 {sum(x[2] for x in v) / k:.0f}s, 무게 평균 {sum(x[3] for x in v) / k / 1000:,.0f}k")
