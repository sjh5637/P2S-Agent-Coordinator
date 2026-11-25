"""저장 방식 다섯을 기계로 견준다(에이전트 없음).  python -X utf8 bench.py [이름 …]

1 속도: busy(3개)·busy(보기)·free 한 번에 걸리는 시간(가운데값), 다른 에이전트 표시가 0·3·30개 있을 때
2 몰림: 12개 프로세스가 같은 파일을 동시에 표시. 둘이 다 가졌으면 잘못. 아무도 못 가져도 잘못
3 엇갈림: 8개 프로세스가 서로 다른 파일을 동시에 표시하고 풀기. 남의 줄이 사라지면 잘못
4 죽음: busy 하는 도중에 죽인다(30번). 뒤에 다른 에이전트가 막히나, 표가 깨지나
5 말의 길이: 에이전트가 읽는 글자 수
"""
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEYS = ("P2S_ME", "OPENCODE_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID")
ALL = ["text", "table", "sqlite:sqlite3", "sqlite:python", "sqlite:node"]


class Repo:
    def __init__(self, name):
        self.store, _, self.sql = name.partition(":")
        self.d = Path(tempfile.mkdtemp(prefix="p2sbench-"))
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.d)], check=True)
        (self.d / "a.txt").write_text("x\n")
        subprocess.run(["git", "add", "-A"], cwd=self.d, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x"], cwd=self.d, check=True)
        sh = (HERE / "variants" / f"{self.store}.sh").as_posix()
        subprocess.run(["git", "-c", f"alias.s=!sh '{sh}'", "s", "setup"], cwd=self.d, check=True, capture_output=True)

    def go(self, me, *args):
        env = {k: v for k, v in os.environ.items() if k not in KEYS}
        env["P2S_ME"] = me
        if self.sql:
            env["P2S_SQL"] = self.sql
        return subprocess.Popen(["git", "p2s", *args], cwd=self.d, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace")

    def run(self, me, *args):
        return self.go(me, *args).communicate()[0]

    def rows(self):
        p = self.d / ".p2s"
        if self.store == "text":
            return [(f, x.name) for x in (p / "busy").glob("*") if not x.name.startswith("done-")
                    for f in x.read_text(encoding="utf-8").split("\n")[3:] if f] if (p / "busy").exists() else []
        if self.store == "table":
            f = p / "busy.tsv"
            return [tuple(x.split("\t")[:2]) for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []
        import sqlite3
        c = sqlite3.connect(p / "busy.db")
        try:
            return list(c.execute("SELECT path, me FROM busy"))
        finally:
            c.close()

    def close(self):
        shutil.rmtree(self.d, ignore_errors=True)


def took(r, me, *args):
    t = time.time()
    out = r.run(me, *args)
    return time.time() - t, out


def speed(name):
    res = {}
    for others in (0, 3, 30):
        r = Repo(name)
        for i in range(others):
            r.run(f"o{i}", "busy", f"o{i}a.txt", f"o{i}b.txt", f"o{i}c.txt", "남의 일")
        t = {"표시": [], "보기": [], "풀기": []}
        for _ in range(7):
            t["표시"].append(took(r, "me", "busy", "index.html", "style.css", "app.js", "테마 버튼")[0])
            t["보기"].append(took(r, "me", "busy")[0])
            t["풀기"].append(took(r, "me", "free")[0])
        res[others] = {k: round(statistics.median(v), 2) for k, v in t.items()}
        r.close()
    return res


def rush(name, n=12, rounds=5):
    both = none = 0
    longest = 0
    for k in range(rounds):
        r = Repo(name)
        t = time.time()
        ps = [r.go(f"m{i}", "busy", "same.txt", "다른.txt", "몰림") for i in range(n)]
        outs = [p.communicate()[0] for p in ps]
        longest = max(longest, time.time() - t)
        got = sum("표시함: same.txt" in o for o in outs)
        have = len([x for x in r.rows() if x[0] == "same.txt"])
        both += got > 1 or have > 1
        none += got == 0 or have == 0
        r.close()
    return {"판": rounds, "둘 이상이 가짐": both, "아무도 못 가짐": none, "모두 끝나는 데(초)": round(longest, 1)}


def cross(name, n=8, rounds=4):
    lost = left = said = 0
    for k in range(rounds):
        r = Repo(name)
        ps = [r.go(f"m{i}", "busy", f"f{i}a.txt", f"f{i}b.txt", "엇갈림") for i in range(n)]
        outs = [p.communicate()[0] for p in ps]
        said += sum("표시함" not in o for o in outs)
        lost += n * 2 - len(set(r.rows()))
        ps = [r.go(f"m{i}", "free") for i in range(n)]
        [p.communicate() for p in ps]
        left += len(r.rows())
        r.close()
    return {"표시": n * rounds, "못 함": said, "사라진 줄": lost, "풀었는데 남은 줄": left}


def kill(name, n=30):
    r = Repo(name)
    r.run("z", "busy", "keep.txt", "지킬 줄")
    for i in range(n):
        p = r.go(f"k{i}", "busy", f"k{i}.txt", "죽을 일")
        time.sleep(0.12 + 0.03 * i)
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        p.wait()
    t, out = took(r, "me", "busy", "mine.txt", "그 뒤")
    ok = "표시함: mine.txt" in out
    kept = ("keep.txt", "z") in r.rows()
    # 이름만 있고 파일이 없는 반쪽 표시가 남았나
    half = 0
    if r.store == "text":
        half = sum(1 for x in (r.d / ".p2s" / "busy").glob("*") if len([y for y in x.read_text(encoding="utf-8").split("\n") if y]) < 4)
    else:
        half = sum(1 for x in r.rows() if not x[0] or not x[1])
    t2, _ = took(r, "me", "free", "all")
    trash = [x.name for x in (r.d / ".p2s").iterdir() if x.name.startswith("t") and "." in x.name]
    r.close()
    return {"죽인 수": n, "다음 표시 됨": ok, "걸린 시간(초)": round(t, 1), "앞의 줄 남음": kept, "반쪽 표시": half, "임시 파일": len(trash)}


def words(name):
    r = Repo(name)
    out = {"표시": len(r.run("A", "busy", "index.html", "style.css", "app.js", "테마 버튼 넣기")),
           "겹침": len(r.run("B", "busy", "index.html", "app.js", "history.js", "기록 넣기")),
           "보기": len(r.run("C", "busy")),
           "기다림(시간 다 됨)": len(r.run("B", "wait", "index.html", "app.js", "1")),
           "풀기": len(r.run("A", "free")),
           "기다림(됨)": len(r.run("B", "wait", "index.html", "app.js", "1"))}
    out["파일 크기"] = sum(x.stat().st_size for x in (r.d / ".p2s").rglob("busy*") if x.is_file()) + sum(
        x.stat().st_size for x in (r.d / ".p2s" / "busy").glob("*")) if (r.d / ".p2s" / "busy").exists() else sum(
        x.stat().st_size for x in (r.d / ".p2s").glob("busy*") if x.is_file())
    r.close()
    return out


if __name__ == "__main__":
    res = {}
    for name in sys.argv[1:] or ALL:
        res[name] = {}
        for f in (speed, rush, cross, kill, words):
            res[name][f.__name__] = f(name)
            print(name, f.__name__, json.dumps(res[name][f.__name__], ensure_ascii=False), flush=True)
