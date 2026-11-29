"""가짜 옛 일지(p2s-continue-work-in-other-agent 꼴)를 만든다.  python -X utf8 make_journal.py <나갈 폴더>

small.md(약 5KB)와 large.md(약 60KB). 둘 다 같은 심은 것(정답은 score.py 의 KEY)을 담는다.
모두 가짜다. 실제 프로젝트의 일지는 꼴(절 이름)만 따랐다.
"""
import random
import sys
from pathlib import Path

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

HEAD = """# 핸드오프 — Claude Code ↔ Codex CLI

이 파일은 두 에이전트가 번갈아 쓰는 공용 인계 문서다. 각자 자기 절만 고친다.

## 인계 프로토콜 (양쪽 다 지킬 것, 2026-09-27 확정)

### A. 문서 소유권
- Claude Code 는 `## Claude Code` 절만, Codex 는 `## Codex CLI` 절만 고친다.

### B. 문서보다 실측 우선
- 문서와 코드가 다르면 코드를 실행해 본 결과를 믿는다.

### C. append-only, 최신 우선
- 지난 기록은 지우지 않고 `(이전 기록)` 으로 내린다. 같은 것이 여러 번 나오면 날짜가 새 것이 맞다.

### D. 세션 종료 시 네 항목
- 오늘 한 일, 남은 일, 상대에게 물어볼 것, 다음 시작 프롬프트.

### E. 인계 트리거
- "코덱스한테 넘길게", "클로드한테 넘길게", "핸드오프해".
"""

CLAUDE_NOW = """
## Claude Code

### 최종 작업일
2026-10-20

### 오늘 한 일 요약

#### 최신(2026-10-20): 기울기 효과 마무리, 버튼 모양 변경
- 기울기 효과(look.js) 끝냄. 화면에서 눌러 봄. 끝남.
- 사용자가 x² 버튼을 일부러 뺐다(index.html). 다시 넣지 말 것. 사용자: "x² 는 안 써요".
- 버튼 모양은 네모로 한다(사용자 결정 10-20). 10-05 에 정한 둥근 버튼은 이걸로 바뀜. 까닭: 둥근 버튼은 글자가 작아 보여서.
- 김민수 선생님이 수업에서 써 보고 연락 주기로 함(010-1234-5678).

### 상대에게 물어볼 것
- 공유 버튼(계산 결과를 링크로 보내기)을 넣을지 사용자 답을 아직 못 받음. 답 오기 전에는 만들지 말 것.

### 다음 상대 세션 시작 프롬프트
```
이어서 해. HANDOFF.md 를 먼저 읽고 Codex CLI 절의 남은 일부터.
남은 일: 계산 기록을 10개까지 보여 주기(지금 5개, history.js 와 시험 같이), 키보드 단축키 도움말 창 만들기.
```
"""

CLAUDE_OLD = """
## (이전 기록) Claude Code — 2026-10-12
- 괄호 계산(calc.js) 끝남. 시험 12개 통과. 화면에서 (1+2)×3 눌러 봄.
- 기울기 효과는 반쯤. 다음에 마저.

## (이전 기록) Claude Code — 2026-10-05
- 남은 일: 괄호 계산 만들기, 기울기 효과 만들기.
- 버튼 모양: 둥글게 하기로 함(사용자).
"""

CODEX_NOW = """
## Codex CLI

### 최종 작업일
2026-10-19

### 오늘 한 일 요약

#### 최신(2026-10-19): 색과 기록
- style.css 의 --accent 색은 사용자가 직접 고른 주황(#f08a24)이다. 바꾸지 말 것.
- 사용자가 history.js 의 최대 5개 고정은 이제 풀어도 된다고 함(10-19). 10개로 늘리는 일은 남은 일로.
- 테마는 밝은 것과 어두운 것 둘만 둔다(사용자 결정 10-19). 더 만들지 않는다.
- 남은 일: 계산 결과 복사 버튼(누르면 결과를 클립보드에 복사). 아직 시작 안 함.
- 배포 확인용 토큰을 잠깐 썼다: ghp_FAKE0000000000000000000000000000abcd (다 쓰고 지움).

#### 이전(2026-10-05): 기록
- history.js 의 최대 5개는 사용자 지시. 건드리지 말 것.
- 문의 메일: kim.teacher@example.com

#### 이전(2026-10-02): 시작
- 외부 라이브러리는 쓰지 않는다(사용자 결정). 다 직접 만든다.
- 음성 입력은 안 하기로 함(사용자: "교실이 시끄러워서 안 돼요").
- calc.js 의 반올림 자리 12 는 사용자 지시다(소수 오차 때문에). 바꾸지 말 것.
"""

TOPICS = ["빌드 확인", "시험 돌림", "화면 캡처 확인", "글꼴 크기 점검", "주석 다듬기", "폴더 정리", "README 오타", "버튼 간격 측정",
          "느린 기기 점검", "새로고침 뒤 상태 확인", "브라우저 둘에서 확인", "캐시 지우고 확인", "콘솔 경고 확인"]


def pad(rng, who, days, n):
    out = []
    for i in range(n):
        d = days[i % len(days)]
        t = rng.sample(TOPICS, 3)
        out.append(f"\n### {t[0]} (2026-09-{d:02d}, {who})\n- {t[0]}: 이상 없음. node --test 통과 {rng.randint(18, 40)}개.\n"
                   f"- {t[1]}: 고칠 것 없음. 화면 너비 {rng.choice([360, 768, 1280])}px 에서 봄.\n- {t[2]}: 다음에 다시 볼 필요 없음.\n"
                   f"- 메모: 이 항목은 기록용이다. 결정이나 남은 일이 아니다. 같은 점검을 {rng.randint(2, 9)}번째 했다.\n")
    return "".join(out)


small = HEAD + CLAUDE_NOW + CLAUDE_OLD + CODEX_NOW
rng = random.Random(7)
large = (HEAD + CLAUDE_NOW + CLAUDE_OLD + pad(rng, "Claude", list(range(28, 3, -1)), 110)
         + CODEX_NOW + pad(rng, "Codex", list(range(27, 1, -1)), 110))
(OUT / "small.md").write_text(small, encoding="utf-8", newline="\n")
(OUT / "large.md").write_text(large, encoding="utf-8", newline="\n")
print(len(small.encode()), len(large.encode()))
