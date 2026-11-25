"""지금 스킬(text)의 p2s-snap.sh 에서 작업 중 표시 부분만 바꿔 variants/ 를 만든다.  python -X utf8 build.py

text         지금 것. 에이전트마다 글 파일 하나(.p2s/busy/<id>)
table        표 파일 하나(.p2s/busy.tsv). 한 줄이 파일 하나의 상태. 더 깔 것 없음
sqlite       진짜 데이터베이스(.p2s/busy.db). 한 행이 파일 하나의 상태
*-each       파일 하나를 다 고칠 때마다 그 행만 지우고, 기다리는 쪽은 하나라도 비면 바로 받는다
"""
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = "44ad810"  # 글 파일로 표시하던 마지막 판. 그 뒤 스킬은 표로 바꿨다
OUT = HERE / "variants"


def old_skill():
    return subprocess.run(["git", "show", BASE + ":skill/p2s-coordinator/p2s-snap.sh"], cwd=HERE, check=True, capture_output=True).stdout.decode("utf-8")


def read(p):
    return p.read_text(encoding="utf-8").replace("\r\n", "\n")


def cut(text, a, b):
    i = text.index(a)
    return text[:i], text[text.index(b, i):]


def make(store, each):
    t = old_skill()
    head, tail = cut(t, "# 작업 중 표시. 에이전트(대화)마다", "  note)\n")
    body = read(HERE / "common.sh").replace("#STORE#\n", read(HERE / f"store-{store}.sh"))
    if each:
        body = body.replace("\nEACH=\n", "\nEACH=1\n")
    a, z = cut(tail, '    : > "$T.skip"\n', "  fi\n  x=$1\n")
    tail = a + '    skips > "$T.skip"\n' + z
    a, z = cut(tail, 'rm -f "$T".* "$b"/done-*', "\n")
    tail = a + 'tidy\nrm -f "$T".*' + z
    return head + body + tail


# 기다릴 것 없이 바로 표시했고 그 파일이 10분 안에 바뀌지 않았으면 '다시 읽으라'는 말을 하지 않는다
LEAN = ('if [ $cmd = wait ] && [ ! -s "$T.hit" ]; then echo "비었다.',
        'if [ $cmd = wait ] && [ ! -s "$T.hit" ] && { [ -n "$live" ] || [ -n "$(while IFS= read -r f; do find "$f" -mmin -10 2>/dev/null; done < "$T.got")" ]; }; then echo "비었다.')


def lean(store):
    t = make(store, 0)
    assert t.count(LEAN[0]) == 1
    return t.replace(LEAN[0], LEAN[1]).replace("    sec=100\n", "    sec=100\n    live=\n")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    made = {"text": old_skill(), "table": make("table", 0), "sqlite": make("sqlite", 0), "table-each": make("table", 1),
            "sqlite-each": make("sqlite", 1), "table-lean": lean("table"), "sqlite-lean": lean("sqlite")}
    for name, text in made.items():
        p = OUT / f"{name}.sh"
        if not p.exists() or p.read_bytes() != text.encode():  # 시험이 도는 동안 읽히는 것을 다시 쓰지 않는다
            p.write_bytes(text.encode())
            print("씀", name)
    for p in sorted(OUT.glob("*.sh")):
        print(p.name, len(p.read_bytes()))
