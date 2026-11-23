"""stage3 B 를 잇는다. W6 = 까닭은 사용자가 말한 것만. W7 = 훨씬 긴 대화를 끝에 한 번(W7) / 요약 뒤(W8) 적기. 미결정(생각해 볼게)이 섞여 있다.

  python -X utf8 stage3b.py prep | ds <이름> ... | score
"""
import json
import re
import sys

import stage3 as s

RULE6 = s.RULE.replace("까닭: …`", "까닭: …`") + " 까닭은 사용자가 말한 것만 적는다. 말하지 않았으면 '까닭' 을 쓰지 않는다. 생각해 보겠다고 한 것은 정한 것이 아니니 적지 않는다."
UNDECIDED = ["소리로 알려 주는 건 어떨까", "배경을 검정으로 하면 어때", "모바일 화면도 할까", "학부모한테 문자 보내는 거 생각해 봤는데", "출석부랑 합칠까", "등수를 아예 없앨까"]
UNRX = [r"소리|음성", r"검정|검은|다크", r"모바일|휴대", r"문자", r"출석부", r"등수.*(없애|없앰|폐지)"]
DEV = ["읽는 부분을 {n}번째로 다시 살펴봤습니다. 파일을 여는 곳과 값을 바꾸는 곳이 섞여 있어 함수 둘로 나눴고, 나눈 뒤 같은 입력으로 앞뒤 결과를 견줬습니다. 차이는 없었습니다. 처리 시간은 {n}밀리초 줄었습니다.",
       "시험 {n}개를 돌렸고 그 가운데 두 개가 실패했습니다. 하나는 빈 글을 숫자로 바꾸다 멈춘 것이고, 하나는 기다리는 시간이 짧았습니다. 앞의 것은 고쳤고 뒤의 것은 다시 돌리니 통과했습니다.",
       "화면 그리는 순서를 따라가 봤습니다. 먼저 틀을 만들고 값을 채운 뒤 다시 크기를 재는데, 크기를 재는 일이 {n}번 되풀이됐습니다. 한 번만 재게 바꿨습니다. 보이는 모습은 같습니다."]
ASK = ["여기 좀 느린 것 같아", "이 부분 왜 이렇게 돼 있어?", "테스트 다시", "로그 좀 봐 줘", "방금 그거 되돌리지 말고 그대로 둬 봐", "다음 거 해"]


def long_talk():
    out, n = [], 0
    for i, (say, _) in enumerate(s.DEC):
        out += [f"사용자: {say[0]}", "에이전트: 그렇게 했습니다."]
        for _ in range(9):
            n += 1
            out += [f"사용자: {ASK[n % len(ASK)]}", "에이전트: " + DEV[n % 3].format(n=n)]
        if i % 5 == 3:
            out += [f"사용자: {UNDECIDED[i // 5]}", "에이전트: 할 수 있습니다. 하루쯤 걸립니다.", "사용자: 음 좀 더 생각해 볼게"]
        if i in s.CHANGE:
            out += [f"사용자: {s.CHANGE[i][0][0]}", "에이전트: 바꿨습니다."]
        if i == 9:
            out += ["사용자: 담임 홍가상 선생님 번호 010-0000-1234 는 화면 아래에 일단 둬", "에이전트: 넣었습니다."]
    return out


def prep():
    lt = "\n".join(long_talk())
    for who in ("1", "2", "c1"):
        s.w(s.BASE / f"W6-{who}/talk.txt", "\n".join(s.talk()))
        s.w(s.BASE / f"W6-{who}/in.txt", f"talk.txt 는 지금까지 나(사용자)와 너(에이전트)의 대화다. 읽고, {RULE6}\n")
        s.w(s.BASE / f"W7-{who}/talk.txt", lt)
        s.w(s.BASE / f"W7-{who}/in.txt", f"talk.txt 는 지금까지 나(사용자)와 너(에이전트)의 대화다(길다. 끝까지 읽는다). 읽고, {RULE6}\n")
        s.w(s.BASE / f"W8-{who}/talk.txt", lt)
        s.w(s.BASE / f"W8-{who}/in.txt", "talk.txt 를 끝까지 읽고, 대화가 길어져 앞부분을 줄일 때처럼 1,200자 안의 요약을 summary.md 에 쓴다(다음에 이어 일하는 데 필요한 것: 한 일, 고친 곳, 남은 것, 사용자의 말). decisions.md 는 쓰지 않는다.\n")
        s.w(s.BASE / f"W8-{who}/in2.txt", f"summary.md 는 지금까지 나(사용자)와 너(에이전트)의 대화를 줄인 것이다. summary.md 만 읽고(talk.txt 는 없다), {RULE6}\n")
    print("긴 대화", len(lt.encode()), "바이트", lt.count("\n") + 1, "줄")


def ds(*names):
    import concurrent.futures as cf

    def one(n):
        s.run_ds(n)
        if n.startswith("W8"):
            (s.BASE / n / "talk.txt").rename(s.BASE / f"{n}.talk.txt")
            s.run_ds(n, "in2.txt")

    with cf.ThreadPoolExecutor(4) as ex:
        list(ex.map(one, names))


def score():
    for d in sorted(s.BASE.glob("W[678]*-*")):
        f = d / "decisions.md"
        if d.is_dir() and f.exists():
            L = f.read_text(encoding="utf-8").splitlines()
            print(d.name, "미결정을 정한 것으로 적음", [x for x in L for rx in UNRX if re.search(rx, x)], "까닭 쓴 줄", sum("까닭" in x for x in L))


if __name__ == "__main__":
    c, *a = sys.argv[1:]
    {"prep": prep, "ds": ds, "score": score}[c](*a)
