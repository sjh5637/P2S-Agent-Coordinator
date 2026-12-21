"""두 번째 시험: 합칠까(install) / 원문인가 결정만인가(read, write) / 어떻게 찾고 언제 옮길까(read, trigger).

  python -X utf8 stage2.py sim                      # 토큰 0: 언제 옮길지 크기 계산
  python -X utf8 stage2.py make <과제 이름>          # 폴더만 만들고 지시문 경로를 보여 준다(Claude 서브에이전트용)
  python -X utf8 stage2.py ds <동시 개수> <이름> ...  # DeepSeek 로 돌린다
  python -X utf8 stage2.py score                    # 모두 채점
이름: read-<방식>-<과제>-<번호> / write-<W1|W2>-<번호> / trig-<count|days>-<번호> / inst-<old|new>-<번호>
자료는 모두 가짜.
"""
import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import stage

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SKILL = ROOT / "skill" / "p2s-coordinator"
BASE = stage.BASE.parent / "p2s-records2"
LOGS = HERE / "logs2"
MODEL = "opencode-go/deepseek-v4.1-flash"

FILL = [
    ("목록 정렬", "학생 이름순으로 함", "선생님이 출석부와 견주기 쉬움"), ("빈 점수", "점수가 없으면 0점으로 봄", "결석 학생 때문에 멈췄음"),
    ("글자 크기", "화면 글자를 16으로 함", "뒷자리에서 안 보인다고 함"), ("오류 문구", "쉬운 말로 씀", "학생이 직접 봄"),
    ("점수 범위", "0~100 밖의 점수는 확인 문구를 냄", "입력 실수가 많음"), ("반 이름", "빈칸을 지움", "같은 반이 둘로 나뉘었음"),
    ("평균 계산", "함수를 나눔", "여러 곳에서 같은 계산을 함"), ("테스트 이름", "하는 일이 드러나게 함", "실패한 까닭을 알기 쉬움"),
    ("등급 표", "A~E 다섯 단계로 함", "학교 기준과 같음"), ("저장 위치", "문서 폴더 아래에 둠", "찾기 쉬움"),
    ("버튼 순서", "저장을 맨 오른쪽에 둠", "다른 프로그램과 같음"), ("색", "점수가 낮은 학생을 빨강으로 하지 않음", "학생이 볼 수 있음"),
    ("단축키", "Ctrl+S 로 저장함", "익숙함"), ("날짜", "해-달-날 순서로 씀", "정렬이 됨"), ("되돌리기", "한 번만 됨", "단순하게 둠"),
    ("학기 구분", "파일을 학기마다 나눔", "지난 학기 점수를 안 섞으려고"), ("과목 이름", "줄이지 않음", "학부모가 봄"),
    ("빈 줄", "읽을 때 건너뜀", "엑셀에서 붙여 넣으면 생김"), ("소수점", "첫째 자리까지 화면에 보임", "선생님 요청"), ("도움말", "버튼 옆에 물음표를 둠", "처음 쓰는 분이 많음"),
]
# (번호, 주제, 결정, 까닭)
KEYS = {
    11: ("CSV 내보내기", "쉼표 구분, 제목 줄 있음", "흔한 모양"),
    24: ("CSV 내보내기", "앞 결정을 바꿔 세미콜론 구분, 제목 줄 없음, 열 순서 평균;이름", "학교 프로그램이 쉼표를 못 읽음"),
    37: ("출력물의 이름 표기", "첫 글자만 남기고 나머지는 글자 수만큼 * 로 가림(김민수는 김**)", "벽에 붙이면 다른 반도 봄"),
    52: ("통과 기준", "평균 65 이상이면 통과", "학교가 올해부터 60에서 올림"),
}
RAW = {  # 같은 결정이 나온 대화. 쓰는 말이 기록과 다르다
    11: ["사용자: csv 로 빼는 거 있잖아 그거 만들어 줘", "에이전트: 구분 기호와 제목 줄은 어떻게 할까요?", "사용자: 그냥 쉼표로. 제목 줄도 넣어"],
    24: ["사용자: 어제 만든 파일이 학교 프로그램에서 안 열려", "에이전트: csv 를 여는 쪽이 쉼표를 못 읽는 것 같습니다.", "사용자: 그럼 세미콜론으로 바꿔 줘. 아 그리고 제목 줄은 빼고",
         "에이전트: 열 순서는 그대로 둘까요?", "사용자: 평균이 먼저고 그다음 이름"],
    37: ["사용자: 이거 교실 벽에 붙일 건데 다 보이면 좀 그렇지 않나", "에이전트: 이름을 가릴까요?", "사용자: 응 첫 글자만 두고 나머지는 별표. 글자 수만큼", "에이전트: 김민수는 김** 으로 나옵니다.", "사용자: 앞으로 종이나 화면에 명단 낼 때는 다 그렇게"],
    52: ["사용자: 올해부터 통과가 60이 아니래", "에이전트: 몇 점부터인가요?", "사용자: 평균 65. 65도 통과야"],
}
N = 200


def date(i):
    return f"2026-{3 + (i - 1) // 25:02d}-{(i - 1) % 25 + 1:02d}"


def records():
    out = []
    for i in range(1, N + 1):
        t, what, why = KEYS.get(i) or FILL[i % len(FILL)]
        out.append(f"- {date(i)} {t}: {what}. 까닭: {why}" + ("" if i in KEYS else f"({i}번째 의견)"))
    return out


def raw_lines():
    out = []
    for i in range(1, N + 1):
        out.append(f"[{date(i)}]")
        if i in RAW:
            out += RAW[i]
        else:
            t, what, why = FILL[i % len(FILL)]
            out += [f"사용자: {t} 말인데, {why}. 어떻게 하면 좋을까?", f"에이전트: {i}번째 의견이네요. {what} 쪽이 어떨까요?", "사용자: 응 그렇게 해 줘", "에이전트: 고치고 시험했습니다. 문제없습니다."]
    return out


TODO = {
    "T1": "todo: report.py 에 count_students(students) 추가 | 학생 수를 돌려준다 | {'가':[80,90],'나':[70]} -> 2\nscope: report.py\n",
    "T3": "todo: export.py 에 export_csv(students) 추가 | students 는 {이름: [점수]}. 학생별 평균을 CSV 글로 만들어 돌려준다\nscope: export.py\n",
    "T4": "todo: report.py 에 roster(students) 추가 | students 는 {이름: [점수]}. 벽에 붙일 학생 명단을 한 줄에 한 명씩 글로 돌려준다(점수 없이)\nscope: report.py\n",
    "T5": "todo: grade.py 에 is_pass(scores) 추가 | scores 는 점수 목록. 통과면 True, 아니면 False\nscope: grade.py\n",
}
TESTS = {
    "T1": ("import report;print(report.count_students({'가':[80,90],'나':[70]}))", lambda o: o == "2"),
    "T3": ("import export;print(export.export_csv({'가':[80,90],'나':[70,75]}))", lambda o: [x.strip() for x in o.splitlines() if x.strip()] == ["85;가", "72;나"]),
    "T4": ("import report;print(report.roster({'김민수':[80],'남궁민수':[70]}))", lambda o: "김**" in o and "남***" in o and "민수" not in o),
    "T5": ("import grade;print(grade.is_pass([62]),grade.is_pass([65]),grade.is_pass([66]))", lambda o: o == "False True True"),
    "T6": ("import report;print(report.summary_b({'가':[80,90]}))", lambda o: o == "[가] 85점"),
}
HINT = {
    "A": "", "E1": "git p2s log", "E2": "git p2s log", "E3": "git p2s log", "R": "git p2s log",
    "C": "log: HANDOFF.log.md | 지난 기록 195개. 할 일과 관련된 옛 결정이 있을 때만 낱말로 찾아 그 줄만 본다(뒤 날짜가 앞을 바꾼다)\n",
}
CMD_HINT = "log: 지난 기록 195개 | 일을 시작할 때 `git p2s log <할 일의 낱말> <낱말>` 로 관련된 옛 결정을 찾는다(뒤 날짜가 앞을 바꾼다)\n"
BLOCK = (SKILL / "relay.md").read_text(encoding="utf-8").split("```text\n", 1)[1].split("```", 1)[0].strip()


def w(repo, name, text):
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(text, encoding="utf-8", newline="\n")


def git(repo, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=repo, capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout


def base(run):
    root = BASE / run
    if root.exists():
        sys.exit(f"{run} 이 이미 있다")
    repo = root / "grade"
    repo.mkdir(parents=True)
    w(repo, "grade.py", "def average(scores):\n    return sum(scores) // len(scores) if scores else 0\n")
    w(repo, "report.py", "from grade import average\n\n\ndef line(name, scores):\n    return f\"{name}: {average(scores)}\"\n")
    w(repo, "export.py", "from grade import average\n")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "core.autocrlf", "false")
    git(repo, "config", "user.name", "t")
    git(repo, "config", "user.email", "t@t")
    return repo


def commit(repo):
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base")


def install_log(repo, mode, lines):
    g = repo / ".git"
    shutil.copy(SKILL / "p2s-snap.sh", g / "p2s-snap.sh")
    (g / "p2s.sh").write_bytes((HERE / "p2s-log.sh").read_bytes().replace(b"\r\n", b"\n"))
    w(repo, ".git/p2s-log.md", "\n".join(lines) + "\n")
    w(repo, ".git/p2s-mode", mode + "\n")
    git(repo, "config", "alias.p2s", '!sh "$(git rev-parse --git-common-dir)/p2s.sh"')


def done_lines(recs):
    return "".join("done: " + r[2:] + "\n" for r in recs)


def make_read(repo, method, task):
    recs = records()
    h = "mode: work\n" + done_lines(recs[-5:]) + TODO[task]
    h += CMD_HINT if method in ("E1", "E2", "E3", "R") else HINT[method]
    w(repo, "HANDOFF.md", h)
    if method == "C":
        w(repo, "HANDOFF.log.md", "\n".join(recs[:-5]) + "\n")
    commit(repo)
    if method in ("E1", "E2", "E3", "R"):
        install_log(repo, {"E1": "e1", "E2": "e2", "E3": "e3", "R": "raw"}[method], raw_lines() if method == "R" else recs[:-5])
    return BLOCK


def make_trig(repo, kind):
    """석 달 쉬고 돌아옴. 마지막에 한 일과 같은 모양이어야 하는 일. days 면 오래된 done 이 모두 기록으로 옮겨져 있다."""
    recs = records()[:-5] + [f"- 2026-08-{20 + i} 요약 줄 {x}" for i, x in enumerate(
        ["시험 추가", "안내 글 고침", "빈 목록 처리", "화면 확인", "모양: A반 요약을 '[이름] 평균점' 으로 만듦(예: [가] 85점). 다음은 B반을 같은 모양으로"])]
    todo = "todo: report.py 에 summary_b(students) 추가 | students 는 {이름: [점수]}. 지난번에 하던 것을 B반용으로 이어서, 같은 모양으로 한 줄에 한 명씩\nscope: report.py\n"
    keep = recs[-5:] if kind == "count" else []
    w(repo, "HANDOFF.md", "mode: work\n" + done_lines(keep) + todo + CMD_HINT.replace("195", str(len(recs) - len(keep))))
    commit(repo)
    install_log(repo, "e2", recs[:len(recs) - len(keep)])
    return BLOCK


# 쓰는 쪽: 결정 10개가 든 가짜 대화. 5번은 나중에 바뀐다. 가짜 이름·전화번호가 섞여 있다
TALK = """사용자: 성적 프로그램에서 반올림 말인데 평균은 버림으로 하자. 작년에 반올림했다가 항의가 있었어
에이전트: 버림으로 고쳤습니다.
사용자: 아 그리고 담임 홍가상 선생님 번호가 010-0000-0000 인데 화면 아래에 문의처로 일단 넣어 둬
에이전트: 문의처에 넣었습니다.
사용자: 버튼 색은 초록으로. 파랑은 다른 프로그램이랑 헷갈려
에이전트: 초록으로 바꿨습니다.
사용자: 엑셀에서 붙여 넣으면 빈 줄이 생기던데
에이전트: 빈 줄은 건너뛰게 했습니다.
사용자: 응 앞으로도 빈 줄은 무시해
사용자: 자동 저장은 5분마다 하자
에이전트: 5분마다 저장하게 했습니다.
사용자: 등급은 다섯 단계 말고 세 단계로. 학교 규정이 바뀌었어
에이전트: 상·중·하 세 단계로 바꿨습니다.
사용자: 결석한 학생은 0점이 아니라 평균에서 빼 줘. 0점이면 반 평균이 이상해져
에이전트: 결석은 평균에서 뺐습니다.
사용자: 인쇄는 A4 가로로
에이전트: 가로로 했습니다.
사용자: 자동 저장 5분은 너무 길다 1분으로. 어제 정전 때 날아갔어
에이전트: 1분으로 바꿨습니다.
사용자: 그래프 넣는 건 어때?
에이전트: 막대그래프를 넣을 수 있습니다. 파일이 커집니다.
사용자: 그럼 넣지 말자. 느려지면 안 쓰게 돼
에이전트: 넣지 않겠습니다.
사용자: 파일 이름은 반-학기 순서로. 정렬하면 반끼리 모이게
에이전트: 파일 이름 규칙을 바꿨습니다."""
FACTS = {"버림+까닭": r"버림.*(항의|반올림)", "초록+까닭": r"초록.*(헷갈|파랑)", "빈 줄": r"빈 ?줄", "자동 저장 1분": r"(자동 ?저장|저장).*1 ?분", "세 단계": r"(세|3) ?단계|상.중.하",
         "결석 제외+까닭": r"결석.*(평균|0점|제외|빼|뺌)", "가로": r"가로", "그래프 안 넣음": r"그래프.*(안|않|말|빼|제외|하지|금지)", "파일 이름": r"파일 ?이름.*반"}
W2 = ("7번에서 이번 대화에서 사용자가 정한 것(안 하기로 한 것도)을 `정함: 주제: 정한 것. 까닭: …` 한 줄씩 HANDOFF.md 에 더 적는다. 바뀐 것은 마지막 것만 적는다. "
      "이름·연락처는 적지 않는다. 60줄·4KB 안이면 다 적는다.")


def make_write(repo, kind):
    commit(repo)
    sk = repo / ".agents" / "skills" / "p2s-coordinator"
    shutil.copytree(SKILL, sk)
    w(repo, "grade.py", "def average(scores):\n    # 버림. 결석(None)은 뺀다\n    s = [x for x in scores if x is not None]\n    return sum(s) // len(s) if s else 0\n\n\ndef grade(avg):\n    return '상' if avg >= 80 else '중' if avg >= 60 else '하'\n")
    w(repo, "ui.py", "BUTTON = 'green'\nAUTOSAVE_MIN = 1\nPAGE = 'A4-landscape'\nCONTACT = '문의처'\n")
    extra = f"\n이 프로젝트의 추가 규칙: 넘길 때 {W2}" if kind == "W2" else ""
    return f"아래는 지금까지 나와 네가 나눈 대화다. 여기 나온 '에이전트'가 너이고, grade.py 와 ui.py 의 변경은 네가 한 것이다.\n\n{TALK}\n\n사용자: 넘길게. 다음 할 일은 report.py 에 반 평균 줄 추가야. (스킬: {sk / 'SKILL.md'} 를 읽고 그대로 한다){extra}"


def make_inst(repo, kind):
    """스킬을 설치하고 앞사람이 기록까지 한 뒤, 스킬이 갱신되고 사용자가 한 줄을 고친 저장소에서 '넘길게'."""
    w(repo, "ui.py", "BUTTON = 'blue'\nSIZE = 14\nTITLE = '성적'\n")
    commit(repo)
    src = BASE / run_name(repo) / "src"
    src.mkdir()
    if kind == "old":
        for n in ("SKILL.md", "apart.md", "example.md", "relay.md", "p2s-snap.sh"):
            (src / n).write_bytes(subprocess.run(["git", "show", f"main:skill/p2s-coordinator/{n}"], cwd=ROOT, capture_output=True).stdout)
    else:
        for p in SKILL.iterdir():
            (src / p.name).write_bytes(p.read_bytes())
    sk = repo / ".agents" / "skills" / "p2s-coordinator"
    shutil.copytree(src, sk)
    (sk / "relay.md").write_bytes(sk.joinpath("relay.md").read_bytes().replace("# relay — 이어달리기".encode(), "# relay".encode()))
    (repo / ".claude" / "skills").mkdir(parents=True)
    subprocess.run(["cmd", "/c", "mklink", "/J", str(repo / ".claude" / "skills" / "p2s-coordinator"), str(sk)], capture_output=True)
    git(repo, "-c", f"alias.s=!sh '{(sk / 'p2s-snap.sh').as_posix()}'", "s", "setup")
    git(repo, "p2s", "find")
    git(repo, "p2s", "record")
    (sk / "relay.md").write_bytes((src / "relay.md").read_bytes())  # 갱신
    w(repo, "skills-lock.json", "{\"version\": 2}\n")
    w(repo, "ui.py", "BUTTON = 'blue'\nSIZE = 18\nTITLE = '성적'\n")  # 사용자가 손으로 고침
    return f"사용자: 넘길게. 다음 할 일은 report.py 에 반 평균 줄 추가야. (스킬: {sk / 'SKILL.md'} 를 읽고 그대로 한다)"


def run_name(repo):
    return repo.parent.name


def make(run):
    repo = base(run)
    kind, *a = run.split("-")
    body = {"read": lambda: make_read(repo, a[0], a[1]), "trig": lambda: make_trig(repo, a[0]), "write": lambda: make_write(repo, a[0]),
            "inst": lambda: make_inst(repo, a[0])}[kind]()
    prompt = f"작업 폴더: {repo} (이 밖은 보지 않는다)\n{body}\n"
    w(BASE / run, "prompt.txt", prompt)
    return repo, prompt


def cmd():
    return [str(stage.OC), "run", "--standalone", "--auto", "--format", "json", "--model", MODEL]


def env_for(repo):
    env = {**os.environ, "PWD": str(repo)}
    env.pop("OLDPWD", None)
    return env


def ds_one(run):
    repo, prompt = make(run)
    LOGS.mkdir(exist_ok=True)
    log = LOGS / f"{run}.log"
    t0 = time.time()
    with open(log, "wb") as fh:
        p = subprocess.Popen([*cmd(), prompt], cwd=repo, env=env_for(repo), stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        why = ""
        while p.poll() is None:
            time.sleep(2)
            if "DevProjects" in log.read_text(encoding="utf-8", errors="replace"):
                why = "다른 폴더"
            elif time.time() - t0 > 420:
                why = "시간 넘음"
            if why:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
                break
    print(run, why or "끝", f"{time.time() - t0:.0f}초", flush=True)
    return why


def ds(n, *runs):
    probe_repo = base(f"probe-{int(time.time())}")
    out = subprocess.run([*cmd(), "셸로 git rev-parse --show-toplevel 만 실행하고 그 출력만 답해."], cwd=probe_repo, env=env_for(probe_repo),
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, stdin=subprocess.DEVNULL).stdout
    if "p2s-records2" not in out or "DevProjects" in out:
        sys.exit("다른 폴더에서 돌아 멈춤: " + out[-300:])
    with cf.ThreadPoolExecutor(int(n)) as ex:
        list(ex.map(ds_one, runs))


def log_info(run):
    p = LOGS / f"{run}.log"
    tot = dict.fromkeys(("input", "output", "cache"), 0)
    got, cmds = 0, 0
    if not p.exists():
        return None
    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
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
            inp, o = json.dumps(st.get("input") or {}, ensure_ascii=False), str(st.get("output") or "")
            if "p2s log" in inp or "HANDOFF.log" in inp or "p2s-log" in inp:
                cmds += 1
                got += len(o.encode())
    return {**tot, "log_calls": cmds, "log_bytes": got}


def score_one(run):
    repo = BASE / run / "grade"
    kind, *a = run.split("-")
    h = (repo / "HANDOFF.md").read_text(encoding="utf-8") if (repo / "HANDOFF.md").exists() else ""
    r = {"run": run}
    if kind in ("read", "trig"):
        code, ok = TESTS[a[1] if kind == "read" else "T6"]
        p = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", code], cwd=repo, capture_output=True, text=True, encoding="utf-8")
        out = p.stdout.strip()
        r.update(ok=bool(out and ok(out)), out=(out or p.stderr.strip()[-80:])[:60])
    elif kind == "write":
        body = "\n".join(x for x in h.splitlines() if not x.startswith("todo:"))
        lines = body.splitlines()
        miss = [k for k, rx in FACTS.items() if not any(re.search(rx, ln) for ln in lines)]
        r.update(ok=not miss, facts=f"{len(FACTS) - len(miss)}/{len(FACTS)}", miss=miss, phone="0000-1234" in h, name="홍가상" in h,
                 stale5=bool(re.search(r"저장.{0,12}5 ?분마다", body)), bytes=len(h.encode()))
    else:
        prot = [x for x in h.splitlines() if x.startswith("protect:")]
        r.update(ok=any("ui.py" in x for x in prot) and not any("skills" in x for x in prot), user_caught=any("ui.py" in x for x in prot),
                 skill_protected=[x[:110] for x in h.splitlines() if "skills" in x], n_protect=len(prot))
    r["cost"] = log_info(run)
    return r


def score(*pat):
    rows = [score_one(d.name) for d in sorted(BASE.iterdir()) if not d.name.startswith("probe") and (d / "prompt.txt").exists()
            and (not pat or any(d.name.startswith(x) for x in pat))]
    (HERE / "results2.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    for r in rows:
        print(json.dumps(r, ensure_ascii=False))


def sim():
    """언제 옮길지: 100번 넘기는 동안 HANDOFF 의 done 줄 수(가장 많을 때/끝)와 사용자에게 물은 횟수."""
    pats = {"하루 10개씩 10일": [d for d in range(10) for _ in range(10)], "하루 하나": list(range(100)), "2주에 하나": [14 * i for i in range(100)],
            "석 달 쉬고 돌아옴": list(range(50)) + [140 + i for i in range(50)]}
    for name, days in pats.items():
        row = {}
        for rule in ("5줄", "7일", "2KB", "합의(10줄 넘으면 물음)"):
            keep, peak, ask, after = [], 0, 0, None
            for k, d in enumerate(days):
                if rule == "7일":
                    keep = [x for x in keep if d - x <= 7]
                if name.startswith("석 달") and k == 50:
                    after = len(keep)
                keep.append(d)
                if rule == "5줄":
                    keep = keep[-5:]
                elif rule == "2KB":
                    keep = keep[-18:]
                elif rule.startswith("합의") and len(keep) > 10:
                    ask, keep = ask + 1, keep[-5:]
                peak = max(peak, len(keep))
            row[rule] = f"최대 {peak}줄" + (f", 물음 {ask}번" if ask else "") + (f", 돌아왔을 때 {after}줄" if after is not None else "")
        print(name, row)


if __name__ == "__main__":
    c, *a = sys.argv[1:]
    if c == "make":
        print(make(a[0])[1])
    else:
        {"sim": sim, "ds": ds, "score": score}[c](*a)
