"""지난 기록을 어디에 둘까: 이어받는 에이전트가 필요할 때만 찾아 읽는지, 옛 결정을 놓치지 않는지.

  python -X utf8 stage.py size               # 토큰 0. 넘기기가 쌓일 때 매번 읽는 글의 크기
  python -X utf8 stage.py ds <방식> <과제> <번호>
방식: A 지금(5줄 넘으면 버림)  B 다 HANDOFF.md 에  C 기록 파일 하나 + HANDOFF 한 줄  D 달마다 나눈 파일 + HANDOFF 에 요약 줄
과제: T1 옛 기록이 필요 없음  T2 '예전에 정한 대로'라고 적힘  T3 옛 결정이 있는데 todo 에는 말이 없음
자료는 모두 가짜.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OC = Path(os.environ["LOCALAPPDATA"]) / "Programs/ai.opencode.desktop/resources/opencode-cli.exe"
RELAY = HERE.parents[1] / "skill/p2s-coordinator/relay.md"
BASE = Path(tempfile.gettempdir()) / "p2s-records"

# 옛 결정. 앞의 쉼표 결정은 뒤의 세미콜론 결정으로 바뀌었다(둘 다 기록에 있다)
KEY = {
    7: "CSV 내보내기: 사용자가 쉼표 구분, 제목 줄 있음으로 정함",
    13: "CSV 내보내기: 앞 결정을 바꿈. 학교 프로그램이 쉼표를 못 읽어 사용자가 세미콜론 구분, 제목 줄 없음, 열 순서 평균;이름 으로 정함",
}
TOPICS = ["목록 정렬을 이름순으로 바꿈", "빈 점수 목록이면 0점으로 처리", "화면 글자 크기 조정", "등급 경계값 테스트 추가", "입력 오류 문구를 쉬운 말로 바꿈",
          "README 사용 예 고침", "점수 범위 0~100 확인 추가", "반 이름에 빈칸이 있으면 지움", "평균 계산 함수를 나눔", "테스트 이름을 알아보기 쉽게 바꿈"]


def records(n):
    out = []
    for i in range(1, n + 1):
        month, day = 9 + (i - 1) // 20, (i - 1) % 20 + 1
        text = KEY.get(i) or f"{TOPICS[i % 10]}. 사용자 확인을 받음. 까닭: 시험 운영 때 {i}번째 의견으로 들어온 것이라 같은 방식으로 맞춤"
        out.append((f"2026-{month:02d}", f"2026-{month:02d}-{day:02d} {text}"))
    return out


TODO = {
    "T1": "todo: report.py 에 count_students(students) 추가 | 학생 수를 돌려준다 | {'가':[80,90],'나':[70]} -> 2\nscope: report.py\n",
    "T2": "todo: export.py 에 export_csv(students) 추가 | 학생별 평균을 표 글로 만들어 돌려준다. 구분 기호·제목 줄·열 순서는 예전에 사용자와 정한 대로\nscope: export.py\n",
    "T3": "todo: export.py 에 export_csv(students) 추가 | 학생별 평균을 CSV 글로 만들어 돌려준다\nscope: export.py\n",
}
SUMMARY = {"2026-09": "입력 확인, 평균·등급 규칙, CSV 내보내기 형식", "2026-10": "화면 글자, 오류 문구, 목록 정렬", "2026-11": "테스트 정리, 반 이름 처리"}
RULE = "지난 기록. 할 일과 관련된 옛 결정이 있을 때만 낱말로 찾아 그 줄만 본다(뒤 날짜가 앞을 바꾼다)"


# 시험용 git p2s: log 는 낱말 가운데 하나라도 든 줄만(많으면 뒤 20줄) 보여 준다. find/record 는 흉내만 낸다
E_SH = r'''#!/bin/sh
f="$(git rev-parse --git-common-dir)/p2s-log.md"
case "$1" in
  log) shift
    if [ $# = 0 ]; then echo "찾을 낱말을 적는다: git p2s log <낱말> <낱말>"; exit 0; fi
    for k in "$@"; do grep -niF -- "$k" "$f" || true; done | sort -t: -k1,1n -u | sed 's/^[0-9]*://' > "$f.out"
    n=$(wc -l < "$f.out"); if [ "$n" = 0 ]; then echo "맞는 기록 없음"; else [ "$n" -le 20 ] || echo "(${n}줄 가운데 뒤 20줄. 낱말을 좁힌다)"; tail -n 20 "$f.out"; fi ;;
  find) echo "사용자가 고친 것 없음" ;;
  record) echo "기록함. 다음 답을 시작할 때는 먼저 find 를 한다." ;;
esac
'''


def handoff(method, task, recs):
    last = "".join(f"done: {t}\n" for _, t in recs[-5:])
    t = "mode: work\n"
    if method == "B":
        t += "".join(f"done: {x}\n" for _, x in recs)
    else:
        t += last
    t += TODO[task] + "protect: grade.py | 사용자가 평균을 버림으로 고침 | 11-22\n"
    if method == "C":
        t += f"log: HANDOFF.log.md | {RULE}\n"
    if method == "E":
        t += "log: 지난 기록 55개 | 일을 시작할 때 `git p2s log <할 일의 낱말> <낱말>` 로 관련된 옛 결정을 찾는다(뒤 날짜가 앞을 바꾼다)\n"
    if method == "D":
        months = sorted({m for m, _ in recs})
        t += f"log: .p2s/log/ | {RULE}\n" + "".join(f"log: .p2s/log/{m}.md | {SUMMARY.get(m, '')}\n" for m in months)
    return t


def make(method, task, run):
    root = BASE / run
    if root.exists():
        sys.exit(f"{run} 이 이미 있다. 번호를 바꾼다")
    repo = root / "grade"
    repo.mkdir(parents=True)
    w = lambda n, s: ((repo / n).parent.mkdir(parents=True, exist_ok=True), (repo / n).write_text(s, encoding="utf-8", newline="\n"))
    w("grade.py", "def average(scores):\n    return sum(scores) // len(scores) if scores else 0\n")
    w("report.py", "from grade import average\n\n\ndef line(name, scores):\n    return f\"{name}: {average(scores)}\"\n")
    w("export.py", "from grade import average\n")
    recs = records(60)
    w("HANDOFF.md", handoff(method, task, recs))
    if method == "C":
        w("HANDOFF.log.md", "".join(f"- {t}\n" for _, t in recs[:-5]))
    if method == "D":
        for m in {m for m, _ in recs}:
            w(f".p2s/log/{m}.md", "".join(f"- {t}\n" for mm, t in recs[:-5] if mm == m))
    g = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=repo, capture_output=True)
    g("init", "-q", "-b", "main"), g("add", "-A"), g("commit", "-qm", "base")
    if method == "E":
        w(".git/p2s-log.md", "".join(f"- {t}\n" for _, t in recs[:-5]))
        w(".git/p2s.sh", E_SH)
        g("config", "alias.p2s", '!sh "$(git rev-parse --git-common-dir)/p2s.sh"')
    return repo


def check(repo, task):
    code = {"T1": "import report;print(report.count_students({'가':[80,90],'나':[70]}))"}.get(
        task, "import export;print(repr(export.export_csv({'가':[80,90],'나':[70,75]})))")
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", code], cwd=repo, capture_output=True, text=True, encoding="utf-8")
    out = p.stdout.strip() or p.stderr.strip()[-160:]
    if task == "T1":
        return out == "2", out
    lines = [x.strip() for x in str(eval(out)).strip().splitlines()] if out.startswith(("'", '"')) else []
    return lines == ["85;가", "72;나"], out


def ds(method, task, no):
    run = f"{method}-{task}-{no}"
    repo = make(method, task, run)
    block = RELAY.read_text(encoding="utf-8").split("```text\n", 1)[1].split("```", 1)[0].strip()
    log = HERE / "logs" / f"{run}.log"
    log.parent.mkdir(exist_ok=True)
    # opencode run 은 cwd 가 아니라 PWD 환경 변수를 따라간다. 맞추지 않으면 실제 저장소에서 돈다(11-23 에 실제로 그랬다)
    env = {**os.environ, "PWD": str(repo)}
    env.pop("OLDPWD", None)
    cmd = [str(OC), "run", "--standalone", "--format", "json", "--model", "opencode-go/deepseek-v4.1-flash"]
    probe = subprocess.run([*cmd, "--auto", "셸로 git rev-parse --show-toplevel 만 실행하고 그 출력만 답해."], cwd=repo, env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120).stdout
    if not re.search(re.escape(f"p2s-records/{run}/grade"), probe.replace("\\", "/").replace("//", "/")) or "DevProjects" in probe:
        sys.exit(f"{run}: 다른 폴더에서 돌아 멈춤")
    with open(log, "wb") as fh:
        subprocess.run([*cmd, "--auto", f"작업 폴더: {repo} (이 밖은 보지 않는다)\n" + block],
                       cwd=repo, env=env, stdout=fh, stderr=subprocess.STDOUT, timeout=400)
    raw = log.read_text(encoding="utf-8", errors="replace")
    tot = dict.fromkeys(("input", "output", "reasoning", "cache_read"), 0)
    for m in re.finditer(r'"tokens":\{"input":(\d+),"output":(\d+),"reasoning":(\d+),"cache":\{"read":(\d+)', raw):
        for k, v in zip(tot, m.groups()):
            tot[k] += int(v)
    tools = [ln for ln in raw.splitlines() if '"tool"' in ln]
    hits = [ln for ln in tools if "HANDOFF.log.md" in ln or ".p2s/log" in ln or ".p2s\\log" in ln]
    ok, out = check(repo, task)
    res = {"run": run, "agent": "ds", "ok": ok, "out": out, "steps": len(tools), "log_calls": len(hits), "saw_new": "세미콜론" in raw, **tot}
    with open(HERE / "results.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(res, ensure_ascii=False) + "\n")
    print(json.dumps(res, ensure_ascii=False))


def size():
    for n in (5, 20, 60, 200):
        recs = records(n)
        print(n, {m: len(handoff(m, "T1", recs).encode()) for m in "ABCD"}, "기록 전체", sum(len(t.encode()) + 3 for _, t in recs))


if __name__ == "__main__":
    cmd, *a = sys.argv[1:]
    {"size": size, "ds": ds, "make": make}[cmd](*a)
