"""읽기와 쓰기를 한꺼번에(에이전트 없음).  python -X utf8 stress.py [스크립트]

  쓰는 쪽 6개가 저마다 제 파일을 표시하고 풀기를 되풀이하는 동안 보는 쪽 6개가 계속 본다.
  잘못: 명령이 0 이 아닌 값으로 끝남, 알 수 없는 말, 반쪽 줄을 봄, 다 푼 뒤 남은 줄·잠금·임시 파일
"""
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import bench

if len(sys.argv) > 1:
    script = Path(sys.argv[1]).resolve()
    out = Path(tempfile.mkdtemp()) / "x"
    bench.HERE = out
    (out / "variants").mkdir(parents=True)
    (out / "variants" / "table.sh").write_bytes(script.read_bytes())

r = bench.Repo("table")
end = time.time() + float(os.environ.get("SEC", "60"))
bad, n, waits = [], {"쓰기": 0, "보기": 0}, []
GOOD = re.compile(r"표시함: |작업 중 표시를 풂|작업 중인 에이전트 없음|== 다른 에이전트가|^- |고치기 전에|내가 표시한 것")


def call(me, *args):
    t = time.time()
    p = r.go(me, *args)
    o = p.communicate()[0]
    waits.append(time.time() - t)
    if p.returncode or any(x and not GOOD.search(x) for x in o.splitlines()):
        bad.append((me, args, p.returncode, o[:300]))
    for m in re.finditer(r'^- (\S+) "([^"]*)" \d+분 전 표시: (.*)$', o, re.M):
        if not re.fullmatch(r"w\d", m[1]) or m[2] != "쓰기 일" or not set(m[3].split()) <= {f"{m[1]}{c}.txt" for c in "abc"}:
            bad.append(("반쪽", m[0]))
    return o


def writer(i):
    while time.time() < end:
        o = call(f"w{i}", "busy", f"w{i}a.txt", f"w{i}b.txt", f"w{i}c.txt", "쓰기 일")
        if f"표시함: w{i}a.txt w{i}b.txt w{i}c.txt" not in o:
            bad.append(("못 가짐", i, o[:200]))
        call(f"w{i}", "free")
        n["쓰기"] += 2


def reader(i):
    while time.time() < end:
        call(f"r{i}", "busy")
        n["보기"] += 1


ts = [threading.Thread(target=f, args=(i,)) for f in (writer, reader) for i in range(6)]
[t.start() for t in ts]
[t.join() for t in ts]
left = r.rows()
junk = [x.name for x in (r.d / ".p2s").iterdir() if re.match(r"t\d|busy\.tsv\.lock", x.name)]
print(n, "잘못", len(bad), "남은 줄", len(left), "남은 것", junk, "가장 오래 걸린 명령 %.1f초" % max(waits))
for x in bad[:8]:
    print("  ", x)
r.close()
