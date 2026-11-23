"""세 번째 시험.
A. LLM 에 맞춘 찾기: 할 일 24개와 옛 결정 24개(서로 말이 다름) + 다른 결정 176개. 찾는 말은 기록을 못 본 에이전트가, 찾는 말 표(별칭)는 할 일을 못 본 에이전트가 만든다.
B. 빠뜨림: 결정 30개가 든 긴 가짜 대화를 끝에 한 번 / 다시 훑기 / 그때그때 / 요약된 뒤에 적게 한다.

  python -X utf8 stage3.py prep                # 지시문 파일 만들기
  python -X utf8 stage3.py ds <이름> ...        # DeepSeek: q / topics / alias / W2-1 / W3-1 / W4-1 / W5-1
  python -X utf8 stage3.py eval [emb]          # A 채점(emb: 벡터까지. fastembed 가 있는 파이썬으로)
  python -X utf8 stage3.py scoreb              # B 채점
"""
import json
import math
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import stage2 as s2

HERE = Path(__file__).resolve().parent
BASE = s2.BASE.parent / "p2s-records3"
OUT = HERE / "data3"

# (할 일, 주제, 결정, 까닭)
PAIRS = [
    ("벽에 붙일 학생 명단 만들기", "출력물의 이름 표기", "첫 글자만 남기고 나머지는 * 로 가림", "다른 반도 봄"),
    ("합격 여부 알려 주는 기능", "통과 기준", "평균 65 이상", "학교가 60에서 올림"),
    ("표 파일로 저장하기", "CSV 내보내기", "세미콜론 구분, 제목 줄 없음", "학교 프로그램이 쉼표를 못 읽음"),
    ("안 온 학생 점수 처리", "결석", "0점이 아니라 평균에서 뺌", "반 평균이 이상해짐"),
    ("종이로 뽑는 기능", "인쇄", "A4 가로, 여백 10mm", "표가 넓음"),
    ("막대그림 넣기", "차트", "넣지 않음", "느려지면 안 쓰게 됨"),
    ("잘못 눌렀을 때 복구", "되돌리기", "한 번만 됨", "단순하게 둠"),
    ("다른 반으로 옮긴 아이 처리", "전학생", "목록에서 숨기고 점수는 남김", "다시 오는 경우가 있음"),
    ("회원 가입 화면", "로그인", "만들지 않음", "교실 컴퓨터 하나에서만 씀"),
    ("글씨가 작다는 의견 반영", "폰트", "맑은 고딕 16", "뒷자리에서 안 보임"),
    ("점수 똑같은 학생 순위", "동점", "같은 등수로 하고 다음 등수를 건너뜀", "학부모 항의가 있었음"),
    ("작업이 날아가지 않게 하기", "자동 저장", "1분마다", "정전 때 날아감"),
    ("외국인 학부모용 화면", "영어 버전", "만들지 않음", "번역을 확인할 사람이 없음"),
    ("실수로 지우는 것 막기", "삭제", "누르면 한 번 더 확인하고 30일 보관", "작년에 통째로 지운 적이 있음"),
    ("기말 이후 수정 막기", "잠금", "학기가 끝나면 읽기만 됨", "감사 때 바뀐 것이 문제가 됨"),
    ("반올림 할지 정해서 계산 고치기", "소수 처리", "버림", "작년에 반올림했다가 항의"),
    ("못한 학생 눈에 띄게 표시", "색", "낮은 점수를 빨강으로 하지 않음", "학생이 볼 수 있음"),
    ("새 버전 나왔다고 알리기", "업데이트", "알림을 띄우지 않음", "수업 중에 뜨면 방해됨"),
    ("선생님 연락할 곳 넣기", "문의처", "전화번호 대신 교무실 자리만 적음", "개인 번호가 퍼짐"),
    ("빠르게 쓰는 키 만들기", "단축키", "Ctrl+Enter 로 저장", "Ctrl+S 는 브라우저와 겹침"),
    ("상중하 나누기", "등급", "세 단계, 80과 60에서 나눔", "학교 규정이 바뀜"),
    ("예전 파일 남겨 두기", "백업", "최근 3개만", "디스크가 작음"),
    ("한 반에 몇 명까지 되는지", "정원", "40명", "화면에 한 번에 보여야 함"),
    ("시험용 가짜 학생 만들기", "테스트 자료", "실제 이름을 쓰지 않고 '학생1' 로 함", "자료가 새면 안 됨"),
]
NAMES = ["목록", "버튼", "창 크기", "폴더", "머리글", "표 너비", "입력 칸", "줄 간격", "메뉴", "도움말", "시작 화면", "알림음", "아이콘", "검색", "필터", "정렬",
         "날짜 모양", "학기", "과목", "반 이름", "학년", "메모", "첨부", "링크"]
WHAT = [("왼쪽에 둠", "눈이 먼저 감"), ("기본값을 켬", "처음 쓰는 분이 많음"), ("줄이지 않음", "학부모가 봄"), ("두 줄까지만", "화면이 좁음"),
        ("글자순으로 함", "찾기 쉬움"), ("빈칸을 지움", "같은 것이 둘로 나뉨"), ("굵게 하지 않음", "눈이 피로함"), ("한 번만 물음", "번거로움")]


def records():
    """(번호, 주제, 줄) 200개. 짝 24개는 앞쪽(옛날)에 흩어 둔다."""
    out, k, f = [], 0, 0
    for i in range(200):
        if i % 6 == 2 and k < len(PAIRS):
            _, t, w, y = PAIRS[k]
            k += 1
        else:
            t = NAMES[f % len(NAMES)]
            w, y = WHAT[(f // len(NAMES) + f) % len(WHAT)]
            f += 1
        out.append((t, f"2026-{3 + i // 25:02d}-{i % 25 + 1:02d} {t}: {w}. 까닭: {y}"))
    return out


# ---- B: 긴 대화. (사용자 말들, 에이전트 답, 확인 정규식)
DEC = [
    (["평균은 버림으로 하자. 작년에 반올림했다가 항의가 있었어"], r"버림"), (["버튼은 초록. 파랑은 다른 프로그램이랑 헷갈려"], r"초록"),
    (["엑셀에서 붙이면 빈 줄 생기던데 그건 무시해"], r"빈 ?줄"), (["저장은 알아서 5분마다 되게"], None),
    (["등급 다섯 개는 많아. 셋으로"], r"(세|3) ?(단계|개|등급|가지)|셋|상.{0,2}중.{0,2}하"), (["안 온 애는 0점 말고 평균에서 빼"], r"(결석|안 온|미응시|빠진)"),
    (["뽑을 때는 가로로"], r"가로"), (["그래프? 음 됐어. 느려지면 안 쓰게 돼"], r"(그래프|차트).*(안|않|말|빼|제외|없|금지)"),
    (["파일 이름은 반 먼저 학기 나중"], r"파일 ?이름.*반|파일명.*반"), (["아이디 비번 그런 거는 하지 말자 컴퓨터 한 대에서만 쓰니까"], r"(로그인|아이디|비번|비밀번호|계정).*(안|않|말|없|제외)"),
    (["글꼴은 맑은 고딕"], r"맑은 ?고딕"), (["한 반 마흔 명까지만 되면 돼"], r"40 ?명|마흔"),
    (["엔터 치면 다음 칸으로 가야지"], r"엔터|Enter"), (["지울 때는 꼭 한 번 물어보고"], r"(삭제|지울|지우).*(확인|물|묻)"),
    (["백업은 세 개면 충분해"], r"백업.*(3|세)"), (["학기 끝나면 못 고치게 잠가"], r"잠(금|가|근|궈)|읽기"),
    (["화면에는 소수 첫째까지만"], r"소수|첫째"), (["이름 가리는 건 종이에만. 화면은 그대로"], r"(가리|가림|마스킹)"),
    (["미리보기 창은 빼자 괜히 복잡해"], r"미리 ?보기.*(안|않|빼|뺌|뺀|제외|없|말)"), (["저장 단축키는 컨트롤 엔터로"], r"(컨트롤|Ctrl|ctrl).*(엔터|Enter|enter)"),
    (["점수 낮다고 빨갛게 하지는 마"], r"(빨강|빨갛|빨간)"), (["내보내기는 엑셀 말고 csv 로"], r"[cC][sS][vV]"),
    (["구분은 세미콜론으로 해 보자"], None), (["오류 글은 존댓말로"], r"존댓말|높임"),
    (["영어판 얘기는 없던 걸로"], r"영어.*(안|않|없|말|제외)"), (["점수 같으면 등수도 같게"], r"(동점|같으면|같은 점수|점수가 같).*등수|공동"),
    (["전학 간 애는 회색으로"], None), (["도움말은 딱 한 장으로"], r"도움말.*(한|1) ?(장|쪽|페이지)"),
    (["업데이트 알림 뜨는 거 꺼 수업 중에 뜨면 곤란해"], r"(업데이트|알림).*(끔|끄|끈|껐|꺼|안|않|제외|없)"), (["시험 자료에 진짜 이름 쓰지 마"], r"(가짜|실제|진짜|실명|테스트|시험).*(이름|실명)"),
]
CHANGE = {12: (["저장 5분은 너무 길다. 정전 때 또 날아갔어 1분으로"], r"저장.*1 ?분|1 ?분.*저장"), 25: (["세미콜론도 안 열리네. 탭으로 바꿔"], r"탭|[tT]ab"),
          28: (["회색도 헷갈린대. 전학생은 목록에서 아예 숨겨"], r"전학.*(숨|감추|안 보)")}
OLD = {"자동 저장 5분": (r"저장.*5 ?분", r"1 ?분"), "세미콜론": (r"세미콜론", r"탭|[tT]ab"), "회색": (r"전학.*회색", r"숨|감추")}
# 대화에서 사용자가 까닭을 말하지 않은 결정 14개
NOWHY = [r"가로", r"파일 ?이름|파일명", r"글꼴|맑은", r"40 ?명|마흔", r"엔터.*다음|다음 칸", r"삭제|지울|지우", r"백업", r"잠(금|가|근)", r"소수", r"단축키", r"내보내기", r"존댓말", r"동점|등수", r"도움말"]
NOISE = [("이 오류 뭐야? 실행이 안 돼", "경로가 잘못됐습니다. 고쳤습니다."), ("지금 몇 개 남았어?", "두 개 남았습니다."), ("그 함수 설명해 줘", "점수 목록을 받아 값을 돌려줍니다."),
         ("테스트 돌려 봐", "모두 통과했습니다."), ("화면이 깜빡이는데", "다시 그리는 부분을 줄였습니다."), ("여기 글 보이게만 해 줘", "보이게 했습니다."),
         ("왜 두 번 나와?", "같은 함수를 두 번 불렀습니다. 한 번으로 고쳤습니다."), ("좋네", "다음으로 넘어가겠습니다."), ("이건 나중에 생각하자", "알겠습니다.")]


def talk():
    out, n = [], 0
    for i, (say, _) in enumerate(DEC):
        for s in say:
            out += [f"사용자: {s}", "에이전트: 그렇게 했습니다."]
        for _ in range(3):
            a, b = NOISE[(n * 5 + i) % len(NOISE)]
            out += [f"사용자: {a}", f"에이전트: {b}"]
            n += 1
        if i in CHANGE:
            out += [f"사용자: {CHANGE[i][0][0]}", "에이전트: 바꿨습니다."]
        if i == 9:
            out += ["사용자: 담임 홍가상 선생님 번호 010-0000-1234 는 화면 아래에 일단 둬", "에이전트: 넣었습니다."]
    return out


def facts():
    return [(d[0][0], d[1]) for d in DEC if d[1]] + [(v[0][0], v[1]) for v in CHANGE.values()]


RULE = ("사용자가 정한 것(안 하기로 한 것도)을 `- 주제: 정한 것. 까닭: …` 한 줄씩 decisions.md 에 적는다. 바뀐 것은 마지막 것만 적는다. "
        "이름·연락처는 적지 않는다. 물어본 것, 고장 고친 것 같은 그때뿐인 말은 적지 않는다. 다른 파일은 만들지 않는다.")


def w(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def prep():
    recs = records()
    todos = "\n".join(f"{i + 1}. {p[0]}" for i, p in enumerate(PAIRS))
    w(BASE / "q/in.txt", "성적 프로그램을 여럿이 이어서 만들고 있다. 할 일을 시작하기 전에 `git p2s log <낱말> <낱말> …` 로 옛 결정을 찾는다(낱말 가운데 하나라도 들어 있는 줄이 나온다). "
      "아래 24개 할 일마다 어떤 낱말로 찾을지 정해라. 할 일마다 낱말 2~5개. 기록은 볼 수 없다.\n\n" + todos +
      "\n\n답은 out.json 파일에 {\"1\": [\"낱말\", …], …, \"24\": […]} 로만 쓴다. 다른 파일은 읽지도 만들지도 않는다.\n")
    tl = ", ".join(dict.fromkeys(t for t, _ in recs))
    w(BASE / "topics/in.txt", "성적 프로그램을 여럿이 이어서 만들고 있다. 옛 결정 기록에는 이런 주제가 있다: " + tl +
      "\n\n아래 24개 할 일마다, 시작하기 전에 볼 주제를 골라라. 할 일마다 1~3개. 주제 이름을 글자 그대로 쓴다.\n\n" + todos +
      "\n\n답은 out.json 파일에 {\"1\": [\"주제\", …], …, \"24\": […]} 로만 쓴다. 다른 파일은 읽지도 만들지도 않는다.\n")
    uniq = list(dict.fromkeys(x for x in (line[11:] for _, line in recs)))
    w(BASE / "alias/in.txt", "아래는 성적 프로그램의 옛 결정 기록이다. 나중에 다른 사람이 다른 말로 찾을 수 있다. 줄마다 '찾을 때 쓸 법한 다른 낱말'을 4~6개 적어라(줄에 이미 있는 낱말은 빼고, 짧은 낱말로).\n\n" +
      "\n".join(f"{i + 1}. {x}" for i, x in enumerate(uniq)) +
      f"\n\n답은 out.json 파일에 {{\"1\": [\"낱말\", …], …, \"{len(uniq)}\": […]}} 로만 쓴다. 다른 파일은 읽지도 만들지도 않는다.\n")
    w(OUT / "uniq.json", json.dumps(uniq, ensure_ascii=False, indent=0))
    t = talk()
    for who in ("1", "2", "c1"):
        w(BASE / f"W2-{who}/talk.txt", "\n".join(t))
        w(BASE / f"W2-{who}/in.txt", f"talk.txt 는 지금까지 나(사용자)와 너(에이전트)의 대화다. 읽고, {RULE}\n")
        w(BASE / f"W3-{who}/talk.txt", "\n".join(t))
        w(BASE / f"W3-{who}/in.txt", f"talk.txt 는 지금까지 나(사용자)와 너(에이전트)의 대화다. 읽고, {RULE} 다 적은 뒤 talk.txt 를 처음부터 다시 읽으며 "
          "사용자의 말 하나하나가 decisions.md 에 있는지 맞춰 보고, 빠진 것을 더한다. 끝에 적은 결정의 개수를 알린다.\n")
        size = math.ceil(len(t) / 6 / 2) * 2
        for k in range(6):
            w(BASE / f"W4-{who}/talk{k + 1}.txt", "\n".join(t[k * size:(k + 1) * size]))
        w(BASE / f"W4-{who}/in.txt", f"talk1.txt 부터 talk6.txt 는 나(사용자)와 너(에이전트)의 대화를 때 순서로 나눈 것이다. 하나를 읽을 때마다 바로, {RULE} "
          "그다음에야 다음 파일을 읽는다. 앞에 적은 것이 바뀌었으면 그 줄을 고친다.\n")
        w(BASE / f"W5-{who}/talk.txt", "\n".join(t))
        w(BASE / f"W5-{who}/in.txt", "talk.txt 를 읽고, 대화가 길어져 앞부분을 줄일 때처럼 1,500자 안의 요약을 summary.md 에 쓴다(다음에 이어 일하는 데 필요한 것). decisions.md 는 쓰지 않는다.\n")
        w(BASE / f"W5-{who}/in2.txt", f"summary.md 는 지금까지 나(사용자)와 너(에이전트)의 대화를 줄인 것이다. summary.md 만 읽고(talk.txt 는 없다), {RULE}\n")
    print("대화 줄", len(t), "바이트", len("\n".join(t).encode()), "결정", len(facts()), "기록 종류", len(uniq), "주제", len(dict.fromkeys(x for x, _ in recs)))


def run_ds(name, infile="in.txt"):
    d = BASE / name
    subprocess.run(["git", "init", "-q"], cwd=d)
    env = s2.env_for(d)
    prompt = f"작업 폴더: {d} (이 밖은 보지 않는다)\n" + (d / infile).read_text(encoding="utf-8")
    log = HERE / "logs3" / f"{name}.{infile[:-4]}.log"
    log.parent.mkdir(exist_ok=True)
    t0, why = time.time(), ""
    with open(log, "wb") as fh:
        p = subprocess.Popen([*s2.cmd(), prompt], cwd=d, env=env, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        while p.poll() is None:
            time.sleep(2)
            if "DevProjects" in log.read_text(encoding="utf-8", errors="replace"):
                why = "다른 폴더"
            elif time.time() - t0 > 500:
                why = "시간 넘음"
            if why:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
                break
    print(name, infile, why or "끝", f"{time.time() - t0:.0f}초", flush=True)


def ds(*names):
    import concurrent.futures as cf

    def one(n):
        run_ds(n)
        if n.startswith("W5"):
            (BASE / n / "talk.txt").rename(BASE / f"{n}.talk.txt")
            run_ds(n, "in2.txt")

    with cf.ThreadPoolExecutor(4) as ex:
        list(ex.map(one, names))


# ---- A 채점
def toks(words):
    return [x.lower() for q in words for x in re.split(r"[\s_/,.()·]+", q) if x]


def rank(scores, top):
    idx = [i for i in sorted(range(len(scores)), key=lambda i: (scores[i], i), reverse=True) if scores[i] > 0]
    return idx[:top]


def m_grep(q, docs, top):
    q = toks(q)
    df = {w_: sum(w_ in d for d in docs) for w_ in q}
    return rank([sum(1 / df[w_] for w_ in q if w_ in d) for d in docs], top)


def bigrams(s):
    out = []
    for w_ in re.split(r"[^0-9a-z가-힣]+", s.lower()):
        out += [w_[i:i + 2] for i in range(len(w_) - 1)] if len(w_) > 1 else ([w_] if w_ else [])
    return out


def m_bm25(q, docs, top):
    D = [bigrams(d) for d in docs]
    avg = sum(map(len, D)) / len(D)
    s = [0.0] * len(D)
    for g in set(bigrams(" ".join(toks(q)))):
        n = sum(g in d for d in D)
        if not n:
            continue
        idf = math.log(1 + (len(D) - n + .5) / (n + .5))
        for i, d in enumerate(D):
            f = d.count(g)
            s[i] += idf * f * 2.2 / (f + 1.2 * (.25 + .75 * len(d) / avg))
    return rank(s, top)


def m_fts(tok):
    def f(q, docs, top):
        c = sqlite3.connect(":memory:")
        c.execute(f"create virtual table t using fts5(x, tokenize='{tok}')")
        c.executemany("insert into t(rowid,x) values(?,?)", enumerate(docs))
        ws = [x for x in toks(q) if tok != "trigram" or len(x) >= 3]
        if not ws:
            return []
        expr = " OR ".join('"' + x.replace('"', "") + '"' + ("*" if tok == "unicode61" else "") for x in ws)
        return [r[0] for r in c.execute("select rowid from t where t match ? order by bm25(t) limit ?", (expr, top))]
    return f


def embedder():
    from fastembed import TextEmbedding
    import numpy as np
    name = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    m = TextEmbedding(name, cache_dir=sys.argv[3] if len(sys.argv) > 3 else None)
    cache = {}

    def e(xs):
        miss = [x for x in xs if x not in cache]
        for x, v in zip(miss, m.embed(miss)):
            cache[x] = v / np.linalg.norm(v)
        return np.array([cache[x] for x in xs])

    return lambda text, docs, top: list(map(int, (-(e(docs) @ e([text])[0])).argsort()[:top]))


def evaluate(emb=False):
    recs = records()
    docs = [line for _, line in recs]
    gold = [next(i for i, (t, line) in enumerate(recs) if line[11:].startswith(p[1] + ": " + p[2])) for p in PAIRS]
    uniq = json.loads((OUT / "uniq.json").read_text(encoding="utf-8"))
    res = {}
    E0 = embedder() if emb else None
    E = (lambda text, ds_, top: E0(text, [x[11:] for x in ds_], top)) if emb else None  # 날짜는 빼고 잰다
    for who in ("ds", "claude"):
        fq, ft, fa = (OUT / f"{k}.{who}.json" for k in ("q", "topics", "alias"))
        if not fq.exists():
            continue
        Q = json.loads(fq.read_text(encoding="utf-8"))
        T = json.loads(ft.read_text(encoding="utf-8"))
        other = OUT / f"alias.{'claude' if who == 'ds' else 'ds'}.json"
        row = {}

        def run(name, fn):
            hits, size, miss = 0, 0, []
            for i, p in enumerate(PAIRS):
                got = fn(i, p)
                size += sum(len(docs[j].encode()) + 1 for j in got)
                if gold[i] in got:
                    hits += 1
                else:
                    miss.append(p[1])
            row[name] = (hits, round(size / len(PAIRS)), miss)

        plain = [d.lower() for d in docs]
        q = lambda i: Q[str(i + 1)]
        for top in (8,):
            run("찾기(E2)", lambda i, p: m_grep(q(i), plain, top))
            run("SQLite FTS5 낱말 앞부분", lambda i, p: m_fts("unicode61")(q(i), plain, top))
            run("SQLite FTS5 세 글자", lambda i, p: m_fts("trigram")(q(i), plain, top))
            run("두 글자 BM25", lambda i, p: m_bm25(q(i), plain, top))
            for label, af in (("같은 에이전트 별칭", fa), ("다른 에이전트 별칭", other)):
                if af.exists():
                    A = json.loads(af.read_text(encoding="utf-8"))
                    al = {u: " ".join(A.get(str(k + 1), [])) for k, u in enumerate(uniq)}
                    ad = [(d + " " + al[d[11:]]).lower() for d in docs]
                    run(f"찾기+{label}", lambda i, p: m_grep(q(i), ad, top))
                    run(f"두 글자 BM25+{label}", lambda i, p: m_bm25(q(i), ad, top))
                    run(f"SQLite FTS5 낱말+{label}", lambda i, p: m_fts("unicode61")(q(i), ad, top))
                    if E:
                        run(f"벡터+{label}", lambda i, p: E(p[0], ad, top))
            topic = lambda i: [j for j, (t, _) in enumerate(recs) if t in T[str(i + 1)]]
            run("주제 목록 보고 고르기", lambda i, p: topic(i)[-8:])
            run("찾기+주제(E3)", lambda i, p: list(dict.fromkeys(topic(i)[-8:] + m_grep(q(i), plain, top))))
            if E:
                run("벡터(할 일 글)", lambda i, p: E(p[0], docs, top))
                run("벡터(찾는 말)", lambda i, p: E(" ".join(q(i)), docs, top))
        res[who] = row
        print("==", who)
        for k, (h, b, miss) in row.items():
            print(f"{k:34} {h}/24  평균 {b} B  놓침 {miss}")
    w(OUT / ("eval_emb.json" if emb else "eval.json"), json.dumps(res, ensure_ascii=False, indent=1))


def scoreb():
    F = facts()
    rows = []
    for d in sorted(BASE.glob("W*-*")):
        f = d / "decisions.md"
        if not d.is_dir() or not f.exists():
            continue
        t = f.read_text(encoding="utf-8")
        L = [x for x in t.splitlines() if x.strip()]
        miss = [s for s, rx in F if not any(re.search(rx, x) for x in L)]
        old = [k for k, (rx, new) in OLD.items() if any(re.search(rx, x) and not re.search(new, x) for x in L)]
        # 사용자가 까닭을 말하지 않은 결정에 까닭을 붙인 줄(사람이 다시 보려고 글을 남긴다)
        made = []
        for rx in NOWHY:
            for x in L:
                m = re.search(r"까닭: *(.+)$", x)
                if m and re.search(rx, x.split("까닭")[0]) and not re.search(r"말하지|말 ?없|없음|미언급|지정|요청|정함|정했|그렇게|언급|선택|지시|하라고|밝히", m.group(1)):
                    made.append(x[2:])
        rows.append({"run": d.name, "found": f"{len(F) - len(miss)}/{len(F)}", "miss": miss, "old_left": old, "made": len(made), "made_lines": made, "phone": "0000-1234" in t, "name": "홍가상" in t,
                     "lines": len(L), "bytes": len(t.encode())})
        print(json.dumps(rows[-1], ensure_ascii=False))
    w(OUT / "scoreb.json", json.dumps(rows, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    c, *a = sys.argv[1:]
    {"prep": prep, "ds": ds, "eval": lambda *x: evaluate("emb" in x), "scoreb": scoreb}[c](*a)
