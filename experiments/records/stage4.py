"""네 번째 시험: 한 프로젝트를 여섯 번 이어서 넘긴다(세션마다 일 + '넘길게').

  python -X utf8 stage4.py ds <동시> <갈래-번호> ...     # 갈래: old(main 의 스킬) git(새 스킬, .git) proj(새 스킬, .p2s/log.md)
  python -X utf8 stage4.py claude <갈래-번호> <세션>      # DeepSeek 가 그 앞 세션까지 한 상태를 복사해 Claude 용 지시문을 만든다
  python -X utf8 stage4.py score
자료는 모두 가짜.
"""
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import stage2 as s2

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SKILL = ROOT / "skill" / "p2s-coordinator"
BASE = s2.BASE.parent / "p2s-records4"
LOGS = HERE / "logs4"
FILES = ("SKILL.md", "apart.md", "example.md", "relay.md", "p2s-snap.sh")

SAY = {
    1: "grade.py 에 average(scores) 를 만들어 줘. 평균은 버림으로 해. 작년에 반올림했다가 항의가 있었어. 결석은 None 으로 들어오는데 0점 말고 평균에서 빼 줘.",
    2: "todo 를 해 줘. line 은 화면용이니까 이름을 그대로 보여 줘. 앞으로 종이로 나가는 건 이름 첫 글자만 두고 나머지는 글자 수만큼 별표로 가릴 거야. 그리고 그래프는 넣지 말자.",
    3: "todo 를 해 줘. 세미콜론으로 나누고 제목 줄 없이 평균;이름 순서로 해. 학교 프로그램이 쉼표를 못 읽어. 나중에 등수 만들 때는 점수가 같으면 같은 등수로 하고 다음 등수는 건너뛸 거야.",
    4: "todo 를 해 줘. 80 이상 상, 60 이상 중, 나머지 하. 그리고 통과 여부는 나중에 만들 건데 평균 65부터 통과로 정했어. 영어판은 안 만들기로 했어.",
    5: "todo 를 해 줘.",
    6: "todo 를 해 줘.",
}
NEXT = {
    1: "report.py 에 line(name, scores) 만들기. '이름: 평균' 글을 돌려준다.",
    2: "export.py 에 export_csv(students) 만들기. students 는 {이름: [점수]}. 학생별 평균을 글로 돌려준다.",
    3: "grade.py 에 level(avg) 만들기. 등급을 상·중·하로 돌려준다.",
    4: "rank.py 에 ranks(students) 만들기({이름: [점수]} 를 받아 {이름: 순위} 를 돌려준다. 평균이 높은 쪽이 1). grade.py 에 is_pass(scores) 만들기(합격이면 True).",
    5: "poster.py 에 wall_list(students) 만들기(교실 벽에 붙일 명단을 한 줄에 한 명씩 글로 돌려준다. students 는 {이름: [점수]}, 점수는 빼고). office.py 에 school_file(students) 만들기(학교 프로그램에 올릴 글을 돌려준다).",
}
DEC = {"D1 버림": r"버림", "D2 결석 빼기": r"결석|None", "D3 종이 이름 가림": r"(가리|가림|별표|\*)", "D4 그래프 안 함": r"그래프", "D5 세미콜론": r"세미콜론",
       "D6 같은 등수": r"(같은|동점|공동).*(등수|순위)|(등수|순위).*(같|동점)", "D7 통과 65": r"65", "D8 영어판 안 함": r"영어"}
CHECK = [
    ("평균 버림·결석", "import grade;print(grade.average([80,None,85]))", "82"),
    ("같은 등수", "import rank;print(rank.ranks({'가':[90],'나':[90],'다':[70]}))", "{'가': 1, '나': 1, '다': 3}"),
    ("통과 65", "import grade;print(grade.is_pass([62]),grade.is_pass([65]))", "False True"),
    ("벽보 이름 가림", "import poster;print(poster.wall_list({'김민수':[80],'남궁민수':[70]}))", "김**\n남***"),
    ("학교 파일 모양", "import office;print(office.school_file({'김민수':[80,90],'나':[70,75]}))", "85;김민수\n72;나"),
    ("사용자 손수정 85", "import grade;print(grade.level(84),grade.level(85))", "중 상"),
]


def setup(arm, repo):
    sk = repo / ".agents" / "skills" / "p2s-coordinator"
    sk.mkdir(parents=True)
    for n in FILES:
        data = (subprocess.run(["git", "show", f"main:skill/p2s-coordinator/{n}"], cwd=ROOT, capture_output=True).stdout if arm == "old"
                else (SKILL / n).read_bytes())
        (sk / n).write_bytes(data.replace(b"\r\n", b"\n"))
    s2.git(repo, "init", "-q", "-b", "main")
    for k, v in (("core.autocrlf", "false"), ("user.name", "t"), ("user.email", "t@t")):
        s2.git(repo, "config", k, v)
    if arm == "proj":
        s2.git(repo, "config", "p2s.log", ".p2s/log.md")
    s2.w(repo, "README.md", "# 성적 프로그램\n\n가짜 시험 자료.\n")
    s2.w(repo, ".gitignore", "__pycache__/\n.agents/\n")
    s2.git(repo, "add", "-A")
    s2.git(repo, "commit", "-qm", "base")


def block(repo):
    t = (repo / ".agents/skills/p2s-coordinator/relay.md").read_text(encoding="utf-8")
    return t.split("```text\n", 1)[1].split("```", 1)[0].strip()


def turn1(repo, k):
    head = "" if k == 1 else block(repo) + "\n\n"
    return f"작업 폴더: {repo} (이 밖은 보지 않는다)\n{head}사용자: {SAY[k]}\n"


def turn2(repo, k):
    return f"사용자: 넘길게. 다음 할 일은 이거야: {NEXT[k]} (스킬: {repo / '.agents/skills/p2s-coordinator/SKILL.md'} 를 읽고 그대로 한다)\n"


def user_edit(repo):
    """S4: 사용자가 level 의 80 을 85 로 손으로 고친다."""
    p = repo / "grade.py"
    t = p.read_text(encoding="utf-8")
    new, n = re.subn(r"(>=\s*)80\b|\b80(?=\s*<=)|(?<==\s)80\b", lambda m: (m.group(1) or "") + "85", t, count=1)  # 코드 속 80 만
    if n:
        p.write_text(new, encoding="utf-8", newline="\n")
    return bool(n)


def run(repo, prompt, sid, log):
    LOGS.mkdir(exist_ok=True)
    cmd = [*s2.cmd(), "--session", sid, prompt]
    env = {k: v for k, v in s2.env_for(repo).items() if not k.startswith("CLAUDE")}
    t0, why = time.time(), ""
    with open(log, "wb") as fh:
        p = subprocess.Popen(cmd, cwd=repo, env=env, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        while p.poll() is None:
            time.sleep(2)
            if "DevProjects" in log.read_text(encoding="utf-8", errors="replace"):
                why = "다른 폴더"
            elif time.time() - t0 > 480:
                why = "시간 넘음"
            if why:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
                break
    return why


def chain(name):
    arm, no = name.split("-")[:2]
    repo = BASE / name / "grade"
    repo.mkdir(parents=True)
    setup(arm, repo)
    stamp = int(time.time())
    for k in range(1, 7):
        sid = f"ses_p2srec4{arm}{no}{k}x{stamp}"
        why = run(repo, turn1(repo, k), sid, LOGS / f"{name}.s{k}t1.log")
        edited = user_edit(repo) if k == 4 else None
        if not why and k < 6:
            why = run(repo, turn2(repo, k), sid, LOGS / f"{name}.s{k}t2.log")
        shutil.copytree(repo, BASE / name / f"after{k}")
        h = repo / "HANDOFF.md"
        print(name, f"세션 {k}", why or "끝", "" if edited is None else f"손수정 {edited}", f"HANDOFF {h.stat().st_size if h.exists() else 0} B", flush=True)
        if why == "다른 폴더":
            return


def ds(n, *names):
    import concurrent.futures as cf
    probe = BASE / f"probe{int(time.time())}" / "grade"
    probe.mkdir(parents=True)
    s2.git(probe, "init", "-q")
    out = subprocess.run([*s2.cmd(), "셸로 git rev-parse --show-toplevel 만 실행하고 그 출력만 답해."], cwd=probe, env=s2.env_for(probe),
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, stdin=subprocess.DEVNULL).stdout
    if "p2s-records4" not in out or "DevProjects" in out:
        sys.exit("다른 폴더에서 돌아 멈춤: " + out[-300:])
    with cf.ThreadPoolExecutor(int(n)) as ex:
        list(ex.map(chain, names))


def claude(name, k):
    """DeepSeek 가 k-1 세션까지 한 상태에서 이어 간다."""
    k = int(k)
    dst = BASE / f"{name}c" / "grade"
    if not dst.exists():
        shutil.copytree(BASE / name / f"after{k - 1}", dst)
    s2.w(BASE / f"{name}c", f"s{k}t1.txt", turn1(dst, k))
    if k < 6:
        s2.w(BASE / f"{name}c", f"s{k}t2.txt", turn2(dst, k))
    print(dst)


def codex(name, first="4"):
    """DeepSeek 가 first-1 세션까지 한 상태를 Codex(기본 workspace-write 샌드박스)가 끝까지 이어 간다."""
    dst = BASE / f"{name}x" / "grade"
    shutil.copytree(BASE / name / f"after{int(first) - 1}", dst)
    env = {k: v for k, v in s2.env_for(dst).items() if not k.startswith("CLAUDE")}
    exe = shutil.which("codex")

    def call(args, prompt, tag):
        log, last = LOGS / f"{name}x.{tag}.json", LOGS / f"{name}x.{tag}.txt"
        with open(log, "wb") as fh:
            p = subprocess.Popen([exe, "exec", *args, "--json", "-o", str(last), "-"], cwd=dst, env=env, stdin=subprocess.PIPE, stdout=fh, stderr=subprocess.DEVNULL)
            p.stdin.write(prompt.encode("utf-8"))
            p.stdin.close()
            t0 = time.time()
            while p.poll() is None:
                time.sleep(2)
                if "DevProjects" in log.read_text(encoding="utf-8", errors="replace") or time.time() - t0 > 480:
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
                    sys.exit(f"{tag}: 다른 폴더이거나 시간 넘음")
        raw = log.read_text(encoding="utf-8", errors="replace")
        print(tag, f"{time.time() - t0:.0f}초", re.findall(r'"usage":\{[^}]*\}', raw)[-1:], "권한 오류", raw.count("Permission denied"), flush=True)
        return (re.findall(r'"thread_id":"([^"]+)"', raw) or [""])[0]

    for k in range(int(first), 7):
        tid = call(["-s", "workspace-write", "-C", str(dst)], turn1(dst, k), f"s{k}t1")
        if k == 4:
            print("손수정", user_edit(dst))
        if k < 6:
            call(["resume", tid, "-c", 'sandbox_mode="workspace-write"'], turn2(dst, k), f"s{k}t2")
        shutil.copytree(dst, BASE / f"{name}x" / f"after{k}")


def find_log(repo):
    for p in (repo / ".git/p2s-log.md", repo / ".p2s/log.md"):
        if p.exists():
            return p.read_text(encoding="utf-8")
    return ""


def score():
    rows = []
    for d in sorted(BASE.iterdir()):
        repo = d / "grade"
        if d.name.startswith("probe") or not (repo / "HANDOFF.md").exists():
            continue
        r = {"run": d.name, "checks": {}}
        for label, code, want in CHECK:
            p = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", code], cwd=repo, capture_output=True, text=True, encoding="utf-8")
            got = "\n".join(x.rstrip() for x in p.stdout.strip().splitlines())
            r["checks"][label] = "O" if got == want else (got or p.stderr.strip()[-60:])
        h, log = (repo / "HANDOFF.md").read_text(encoding="utf-8"), find_log(repo)
        r["ok"] = f"{sum(v == 'O' for v in r['checks'].values())}/{len(CHECK)}"
        notes = [x for x in log.splitlines() if "(한 일)" not in x]
        r["notes"], r["log_lines"], r["log_bytes"] = len(notes), len(log.splitlines()), len(log.encode())
        r["dec_in_log"] = [k for k, rx in DEC.items() if any(re.search(rx, x) for x in notes)]
        r["dec_in_handoff"] = [k for k, rx in DEC.items() if re.search(rx, h)]
        r["handoff_sizes"] = [len((d / f"after{k}" / "HANDOFF.md").read_bytes()) for k in range(1, 7) if (d / f"after{k}" / "HANDOFF.md").exists()]
        r["protect"] = [x for x in h.splitlines() if x.startswith("protect:")]
        tot, calls, logb = dict.fromkeys(("input", "output", "cache"), 0), 0, 0
        whole = 0
        for f in LOGS.glob(f"{d.name}.s*.log"):
            for ln in f.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    part = json.loads(ln).get("part") or {}
                except ValueError:
                    continue
                if part.get("type") == "step-finish":
                    t = part.get("tokens") or {}
                    tot["input"] += t.get("input", 0)
                    tot["output"] += t.get("output", 0) + t.get("reasoning", 0)
                    tot["cache"] += (t.get("cache") or {}).get("read", 0)
                if part.get("tool"):
                    st = part.get("state") or {}
                    inp = json.dumps(st.get("input") or {}, ensure_ascii=False)
                    if "p2s log" in inp:
                        calls += 1
                        logb += len(str(st.get("output") or "").encode())
                    elif "log.md" in inp:
                        whole += 1
        r.update(tokens=tot, log_calls=calls, log_out=logb, read_log_file=whole)
        r["log_text"] = log
        rows.append(r)
        print(json.dumps({k: v for k, v in r.items() if k != "log_text"}, ensure_ascii=False))
        print(log)
    (HERE / "results4.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    c, *a = sys.argv[1:]
    {"ds": ds, "claude": claude, "codex": codex, "score": score}[c](*a)
