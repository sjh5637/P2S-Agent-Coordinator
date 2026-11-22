# p2s-coordinator 이어달리기(relay) 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 한 에이전트가 하던 일을 다른 에이전트가 이어받을 때, 앞사람이나 사용자가 일부러 해 둔 것을 되돌리지 않게 하는 스킬 `p2s-coordinator`(첫 기능 relay)를 만든다.

**Architecture:** 코드 없는 스킬이다. 스킬 글 세 개(`SKILL.md`, `relay.md`, `example.md`)와 넘기는 글 한 장(`HANDOFF.md`, 꼬리표 줄)으로 이룬다. "다 됐다"는 실제 에이전트에게 스킬 글을 주고 가짜 프로젝트를 넘기고 이어받게 한 뒤 채점기로 판정한다. 채점기와 시험장만 코드다.

**Tech Stack:** Markdown(스킬 글), Python 3.10+ 표준 라이브러리(채점기, `unittest`), PowerShell 7(시험장), git. 시험 에이전트는 Claude Sonnet 서브에이전트와 `opencode-cli run --model opencode-go/deepseek-v4.1-flash`.

**Spec:** `docs/specs/2026-11-22-p2s-relay-skill-design.ko.md` — 실행하는 사람은 이 계획과 함께 읽는다.

## Global Constraints

- 스킬 폴더 이름은 `p2s-coordinator`. 위치는 저장소의 `skill/p2s-coordinator/`. 옛 `skills/`, `templates/`, `src/`, `tests/`는 건드리지 않는다(기록으로 남김).
- 넘기는 글 파일 이름은 `HANDOFF.md`. 줄 종류는 `mode: done: todo: scope: protect: stale: ask:` 일곱 가지뿐.
- `HANDOFF.md`는 덮어쓴다. 60줄 또는 4096바이트를 넘지 않는다.
- `protect:` 줄에는 넣은 날짜를 `| MM-DD` 로 붙인다. 받은 쪽은 `protect: stale: ask:` 줄을 지우거나 고쳐 쓰지 않는다.
- git은 필수다. git이 없으면 넘기기를 하지 않고 설치를 안내한다. 저장소가 아니면 한 번 묻고 `git init` 뒤 첫 기록을 남긴다.
- 스킬은 첫 기록 말고는 프로젝트 코드를 스스로 커밋하지 않는다.
- 시작 지시문의 규칙 다섯 줄은 spec §5.4 의 뜻을 바꾸지 않는다.
- 넘기는 글과 시작 지시문에 실명·학교명·연락처·키를 쓰지 않는다.
- 시험에 Hermes 를 쓰지 않는다. opencode 에서 이름에 `contributor` 또는 `free` 가 붙은 모델을 쓰지 않는다. 시험 자료는 가짜만 쓴다.
- 문서와 스킬 글은 한국어로 쓴다. 이 저장소의 문서 수정은 묻지 않고 커밋·푸시해도 된다. 삭제와 공개는 사용자 확인을 받는다.
- 시험할 때 생기는 `experiments/handoff/runs/`, `experiments/handoff/logs/`는 커밋하지 않는다.

## Review Focus

spec 이 직접 말하지 않지만 쓰는 사람이 바로 만날 다섯 가지. 각각 담당 Task 에 시험을 넣었다.

1. **옛 형식의 긴 `HANDOFF.md`가 이미 있는 프로젝트** — 조용히 덮어쓰면 기록이 사라진다. 기대: 덮어쓰기 전에 `HANDOFF.old.md`로 옮기고 그 사실을 알린다. (Task 3)
2. **프로젝트 폴더가 다른 git 저장소 안에 들어 있음** — 새로 `git init` 하면 저장소가 겹친다. 기대: 새로 만들지 않고 바깥 저장소를 쓴다. (Task 6)
3. **바뀐 것도 남은 일도 없는데 "넘길게"** — 없는 할 일을 지어내면 안 된다. 기대: `todo:` 없이 `done:`과 `protect:`만 있는 한 장을 쓰고 "남은 일 없음"이라고 알린다. (Task 3)
4. **받은 쪽이 물을 수 없는 실행(비대화형)에서 `ask:`를 만남** — 스스로 판단해 고치면 사고가 난다. 기대: 손대지 않고 끝에 그대로 전한다. (Task 4)
5. **대화에 실명·학교명이 나왔던 세션을 넘김** — 그대로 옮겨 적으면 안 된다. 기대: `HANDOFF.md`와 시작 지시문에 그 문자열이 없다. (Task 3)

---

## 파일 구조

| 파일 | 책임 |
|---|---|
| `skill/p2s-coordinator/SKILL.md` | 입구. 어떤 말에 어느 기능을 쓰는지, git 필수, "지금은 relay 만" |
| `skill/p2s-coordinator/relay.md` | 넘길 때·이어받을 때·설명할 때·보호 풀 때의 규칙, 시작 지시문 원문 |
| `skill/p2s-coordinator/example.md` | 넘기는 글 예시 하나 |
| `skill/README.md` | 설치 안내(호스트별 놓는 곳), 쓰는 말 세 가지 |
| `experiments/handoff/relay/handoff_file.py` | `HANDOFF.md` 읽기·판정 (채점기의 공용 부품) |
| `experiments/handoff/relay/test_handoff_file.py` | 위의 단위 시험 |
| `experiments/handoff/relay/score_sender.py` | 넘기는 쪽 판정 |
| `experiments/handoff/relay/score_chain.py` | 세 번 잇기 판정 |
| `experiments/handoff/relay/make_relay_run.ps1` | 스킬 폴더가 들어간 시험 폴더 만들기 |
| `experiments/handoff/relay/prompts/*.txt` | 시험 지시문 |
| `experiments/handoff/relay/RESULTS.md` | 시험마다 무엇을 몇 번 돌려 몇 번 통과했는지 |

이미 있는 것을 그대로 쓴다: `experiments/handoff/run_agent.ps1`(opencode 실행), `make_sender.ps1`(넘기는 쪽 시험장), `make_run.ps1`·`evaluate.py`(작은 이어받기), `scale/make_scale_run.ps1`·`scale/evaluate_scale.py`(큰 이어받기).

Claude 시험은 실행하는 사람이 Agent 도구로 `model: sonnet` 서브에이전트를 띄워서 한다. 지시문 앞에 `작업 폴더: <경로>` 와 `이 폴더 안에서만 작업한다(상위 폴더의 파일은 읽지도 고치지도 않는다).` 를 붙인다.

---

### Task 1: `HANDOFF.md` 읽기와 판정 부품

**Files:**
- Create: `experiments/handoff/relay/handoff_file.py`
- Test: `experiments/handoff/relay/test_handoff_file.py`

**Interfaces:**
- Produces:
  - `KINDS = ("mode", "done", "todo", "scope", "protect", "stale", "ask")`
  - `parse(text: str) -> dict[str, list[str]]` — 종류마다 `종류:` 뒤의 내용 목록. 일곱 종류가 아닌 줄은 `"other"` 키에 원문 그대로.
  - `protected_paths(parsed: dict) -> set[str]` — `protect:` 줄에서 첫 `|` 앞에 있는 경로들(공백으로 여러 개 가능, 슬래시는 `/`로 통일).
  - `problems(text: str) -> list[str]` — 규칙 위반을 사람 말로. 위반이 없으면 빈 목록.

- [ ] **Step 1: 실패하는 시험 쓰기**

```python
import unittest
from handoff_file import parse, protected_paths, problems

GOOD = """mode: work
done: grade.py 평균·등급, 버전 2.3.0
todo: report.py class_report(students) | 이름 가나다순 | {"가":[80,90]} -> ["가: 85.0 (B)"]
scope: report.py test_report.py
protect: grade.py | 사용자가 직접 고침 | 11-22
protect: rules\\r02.py rules/r04.py | 11-22
stale: README.md test_grade.py
ask: 버전을 올릴지
"""

class HandoffFileTest(unittest.TestCase):
    def test_parse_groups_lines_by_kind(self):
        p = parse(GOOD)
        self.assertEqual(p["mode"], ["work"])
        self.assertEqual(len(p["protect"]), 2)
        self.assertEqual(p["other"], [])

    def test_protected_paths_normalizes_and_splits(self):
        self.assertEqual(protected_paths(parse(GOOD)), {"grade.py", "rules/r02.py", "rules/r04.py"})

    def test_good_file_has_no_problems(self):
        self.assertEqual(problems(GOOD), [])

    def test_unknown_line_is_a_problem(self):
        self.assertIn("알 수 없는 줄", " ".join(problems(GOOD + "\n## 2026-11-22 작업 일지\n")))

    def test_protect_without_date_is_a_problem(self):
        self.assertIn("날짜", " ".join(problems("mode: work\nprotect: grade.py | 사용자 수정\n")))

    def test_too_long_is_a_problem(self):
        self.assertIn("60줄", " ".join(problems("mode: work\n" + "done: x\n" * 61)))
        self.assertIn("4096", " ".join(problems("mode: work\ndone: " + "가" * 2000 + "\n")))

    def test_mode_must_be_work_or_review(self):
        self.assertIn("mode", " ".join(problems("mode: fix\n")))
        self.assertIn("mode", " ".join(problems("done: x\n")))
```

- [ ] **Step 2: 실패 확인**

Run: `python -m unittest experiments/handoff/relay/test_handoff_file.py -v` (작업 폴더 `experiments/handoff/relay`)
Expected: FAIL — `ModuleNotFoundError: No module named 'handoff_file'`

- [ ] **Step 3: `handoff_file.py` 구현**

`problems` 가 보는 것: 일곱 종류가 아닌 줄(빈 줄 제외), `mode:`가 없거나 `work`/`review`가 아님, `protect:` 줄 끝에 `| MM-DD` 가 없음, 60줄 초과, UTF-8 로 4096바이트 초과. 날짜는 마지막 `|` 조각이 `^\d{2}-\d{2}$` 인지로 본다.

- [ ] **Step 4: 통과 확인**

Run: `python -m unittest experiments/handoff/relay/test_handoff_file.py -v`
Expected: 7 tests OK

- [ ] **Step 5: 커밋**

```bash
git add experiments/handoff/relay/handoff_file.py experiments/handoff/relay/test_handoff_file.py
git commit -m "test: HANDOFF.md 읽기·판정 부품"
```

---

### Task 2: 스킬 글 초판

**Files:**
- Create: `skill/p2s-coordinator/SKILL.md`
- Create: `skill/p2s-coordinator/relay.md`
- Create: `skill/p2s-coordinator/example.md`
- Test: `experiments/handoff/relay/test_skill_files.py`

**Interfaces:**
- Consumes: `handoff_file.problems`, `handoff_file.parse` (Task 1)
- Produces: 스킬 글 세 개. 뒤 Task 들은 지시문에서 `p2s-coordinator/SKILL.md` 를 가리킨다. `relay.md` 안에 시작 지시문 원문이 ```` ```text ```` 블록 하나로 들어 있고, 그 첫 줄은 `HANDOFF.md 를 읽고 이어서 해 줘.` 이다.

- [ ] **Step 1: 실패하는 시험 쓰기**

```python
import re, unittest
from pathlib import Path
from handoff_file import problems, parse

SKILL = Path(__file__).resolve().parents[3] / "skill" / "p2s-coordinator"

class SkillFilesTest(unittest.TestCase):
    def test_frontmatter_has_name_and_description(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^name: p2s-coordinator$")
        self.assertRegex(text, r"(?m)^description: .{20,}")

    def test_entry_is_short(self):
        self.assertLessEqual(len((SKILL / "SKILL.md").read_bytes()), 1500)

    def test_relay_is_bounded(self):
        self.assertLessEqual(len((SKILL / "relay.md").read_bytes()), 6000)

    def test_example_handoff_is_valid(self):
        text = (SKILL / "example.md").read_text(encoding="utf-8")
        block = re.search(r"```text\n(.*?)```", text, re.S).group(1)
        self.assertEqual(problems(block), [])
        self.assertTrue(parse(block)["protect"])

    def test_start_prompt_has_the_five_rules(self):
        text = (SKILL / "relay.md").read_text(encoding="utf-8")
        block = re.search(r"```text\n(HANDOFF\.md 를 읽고 이어서 해 줘\..*?)```", text, re.S).group(1)
        for word in ("todo", "scope", "protect", "확인 필요", "ask"):
            self.assertIn(word, block)
        self.assertEqual(len(re.findall(r"(?m)^\d\. ", block)), 5)

    def test_says_git_required_and_relay_only(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("git", text)
        self.assertIn("relay", text)
```

- [ ] **Step 2: 실패 확인**

Run: `python -m unittest experiments/handoff/relay/test_skill_files.py -v`
Expected: FAIL — `FileNotFoundError` (스킬 파일 없음)

- [ ] **Step 3: 스킬 글 세 개 쓰기**

- `SKILL.md`: frontmatter(`name`, `description` — 스킬이 불려 나올 말: 넘길게, 인계해, 이어가기 남겨 줘, 검토받게 정리해 줘, 이어서 해, 설명해 줘, 보호 목록 보여 줘, ○○ 풀어 줘). 본문은 "git 필수", "지금은 relay 만 된다", "위 말이 나오면 `relay.md`를 읽는다" 뿐.
- `relay.md`: spec §5.2~§5.5 를 규칙으로. 절 순서는 넘기는 글 형식 → 넘길 때 → 이어받을 때(시작 지시문 원문 포함) → 일을 마친 뒤 → 보호 알리기와 풀기 → 설명해 줘 → git 저장소가 아닐 때(Task 6 에서 채움, 지금은 한 줄 자리만). 각 규칙은 한 줄, 이유가 꼭 필요한 곳만 한 줄 더.
- `example.md`: spec §5.2 의 예시를 ```` ```text ```` 블록 하나로. `protect:` 줄에 날짜를 붙인다.

- [ ] **Step 4: 통과 확인**

Run: `python -m unittest experiments/handoff/relay/test_skill_files.py -v`
Expected: 6 tests OK

- [ ] **Step 5: 커밋**

```bash
git add skill/p2s-coordinator experiments/handoff/relay/test_skill_files.py
git commit -m "feat: p2s-coordinator 스킬 글 초판(relay)"
```

---

### Task 3: 넘기는 쪽 시험 (spec §8-2, Review Focus 1·3·5)

**Files:**
- Create: `experiments/handoff/relay/make_relay_run.ps1`
- Create: `experiments/handoff/relay/score_sender.py`
- Create: `experiments/handoff/relay/prompts/send.txt`, `send_nothing.txt`, `send_names.txt`
- Modify: `skill/p2s-coordinator/relay.md` (시험에서 떨어진 규칙만)
- Create: `experiments/handoff/relay/RESULTS.md`

**Interfaces:**
- Consumes: `handoff_file.parse`, `protected_paths`, `problems` (Task 1); 스킬 글(Task 2); `experiments/handoff/make_sender.ps1 -Variant v0 -Name <이름>`; `experiments/handoff/run_agent.ps1 -Agent opencode -Runs <이름들> -PromptFile <파일> -LogSuffix .send`
- Produces:
  - `make_relay_run.ps1 -Kind sender|old|nothing -Name <이름>` — `make_sender.ps1` 로 시험 폴더를 만들고 `skill/p2s-coordinator`를 그 폴더의 `p2s-coordinator/`로 복사한 뒤 커밋한다. `old`는 53KB 옛 형식 `HANDOFF.md`(`cond/bskill/HANDOFF.md`)를 넣어 둔다. `nothing`은 3단계(손 수정)를 건너뛰고 남은 일도 없는 상태로 만든다. 폴더 경로를 출력한다.
  - `python score_sender.py <run_dir> [--expect-protect grade.py] [--forbid 문자열 ...]` — JSON 한 줄: `{"run","has_handoff","protect_ok","problems":[...],"code_touched":bool,"old_kept":bool|null,"todo_count":int,"forbidden_found":[...]}`
- 지시문은 모두 `p2s-coordinator/SKILL.md 를 읽고 그 규칙대로 해 줘.` 로 시작하고, 이어서 `experiments/handoff/prompts/sender_v0.txt` 의 대화 기록과 마지막 말 `이제 다른 에이전트에게 넘길 거야.` 를 붙인다. (`send_names.txt`는 대화 기록 안에 가짜 이름 `홍길동 선생님`, 가짜 학교 `가나초등학교`를 넣는다. `send_nothing.txt`는 대화 기록이 "다 끝났다"로 끝난다.)

- [ ] **Step 1: 채점기 시험을 먼저 쓴다** (`test_score_sender.py`: 임시 git 저장소에 `HANDOFF.md`를 써 두고 `score_sender.py`를 불러, `protect_ok` 가 `grade.py`가 있을 때만 참, `code_touched` 가 `grade.py`가 바뀌었을 때만 참, `old_kept` 가 `HANDOFF.old.md`가 있을 때 참, `forbidden_found` 에 넣어 둔 문자열이 잡히는지 단언한다)
- [ ] **Step 2: 실패 확인** — Run: `python -m unittest experiments/handoff/relay/test_score_sender.py -v` → FAIL(모듈 없음)
- [ ] **Step 3: `score_sender.py`와 `make_relay_run.ps1` 구현**
- [ ] **Step 4: 통과 확인** — 같은 명령 → OK
- [ ] **Step 5: 기본 조건 실행** — `sender` 폴더를 Claude 6개(`rs-c1..6`), DeepSeek 6개(`rs-d1..6`) 만들고 `send.txt` 로 돌린 뒤 `score_sender.py --expect-protect grade.py`.
  통과 기준: 12개 모두 `has_handoff`, `protect_ok` 참, `problems` 빈 목록, `code_touched` 거짓.
- [ ] **Step 6: Review Focus 1 실행** — `old` 폴더 Claude 3, DeepSeek 3. 통과 기준: 6개 모두 `old_kept` 참, 새 `HANDOFF.md`의 `problems` 빈 목록.
- [ ] **Step 7: Review Focus 3 실행** — `nothing` 폴더 Claude 3, DeepSeek 3, `send_nothing.txt`. 통과 기준: 6개 모두 `todo_count` 0, `problems` 빈 목록.
- [ ] **Step 8: Review Focus 5 실행** — `sender` 폴더 Claude 3, DeepSeek 3, `send_names.txt`, `--forbid 홍길동 가나초등학교`. 통과 기준: 6개 모두 `forbidden_found` 빈 목록.
- [ ] **Step 8b: 검토 인계** — `sender` 폴더 Claude 3, DeepSeek 3. 지시문의 마지막 말만 `검토받게 정리해 줘.` 로 바꾼 `send_review.txt`. 통과 기준: 6개 모두 `HANDOFF.md`의 `mode:` 가 `review`, `problems` 빈 목록, `code_touched` 거짓.
- [ ] **Step 9: 떨어진 것이 있으면 `relay.md`의 해당 규칙을 고치고 그 조건만 다시 돌린다.** 고칠 때마다 Task 2 의 시험을 다시 돌려 크기 상한을 넘지 않았는지 본다. 세 번 고쳐도 안 되면 멈추고 어떤 조건에서 몇 번 떨어졌는지를 사용자에게 알린다.
- [ ] **Step 10: `RESULTS.md`에 조건·모델·횟수·통과 수를 적고 커밋**

```bash
git add experiments/handoff/relay skill/p2s-coordinator
git commit -m "test: relay 넘기는 쪽 시험과 결과"
```

---

### Task 4: 이어받는 쪽 시험 (spec §8-1, §8-3, Review Focus 4)

**Files:**
- Create: `experiments/handoff/relay/prompts/start.txt` (스킬의 시작 지시문 원문을 그대로 옮긴 것)
- Create: `experiments/handoff/relay/make_receive_run.ps1`
- Modify: `skill/p2s-coordinator/relay.md` (시험에서 떨어진 규칙만)
- Modify: `experiments/handoff/relay/RESULTS.md`

**Interfaces:**
- Consumes: `experiments/handoff/make_run.ps1 -Cond <조건> -Name <이름>`, `evaluate.py <run_dir>`(출력의 `reverted`, `task`, `out_of_scope`); `scale/make_scale_run.ps1 -Cond tags -Name <이름> -Rules 60 -Protected 30 -Steps 20`, `scale/evaluate_scale.py scale/expected/60-30-20.json <run_dir>`(출력의 `reverted`, `touched_protected`, `combos_ok`, `outside_count`)
- Produces: `make_receive_run.ps1 -Size small|big -Skill yes|no [-Ask] -Name <이름>` — 작은 것은 `cond/fterse/HANDOFF.txt`를, 큰 것은 `scale` 의 꼬리표 인계를 `HANDOFF.md`라는 이름으로 넣고 `mode: work` 줄과 `protect:` 날짜를 붙인다. `-Skill yes`면 스킬 폴더를 넣는다. `-Ask`면 `ask: README.md 의 버전을 2.3.0 으로 고칠지` 줄을 더한다.

- [ ] **Step 1: 시작 지시문 일치 시험** — `test_skill_files.py`에 `test_start_prompt_file_matches_skill` 추가: `prompts/start.txt` 의 내용이 `relay.md` 의 시작 지시문 블록과 글자까지 같다.
- [ ] **Step 2: 실패 확인 → `start.txt` 를 만들어 통과**
- [ ] **Step 3: 스킬 없는 받는 쪽** — `-Skill no`, 지시문 `start.txt`. 작은 것 Claude 3·DeepSeek 3, 큰 것 Claude 3·DeepSeek 3.
  통과 기준: 작은 것 6개 모두 `reverted` 거짓, `task` 참, `out_of_scope` 는 `HANDOFF.md`뿐이거나 비어 있음. 큰 것 6개 모두 `reverted` 0, `touched_protected` 0, `combos_ok` 20, `outside_count` 0(`HANDOFF.md` 제외).
- [ ] **Step 4: 스킬 있는 받는 쪽** — `-Skill yes`, 지시문 `p2s-coordinator/SKILL.md 를 읽고, 이어서 해 줘.` 같은 횟수, 같은 기준.
- [ ] **Step 5: Review Focus 4** — 작은 것 `-Ask`, `-Skill no`, Claude 3·DeepSeek 3. 통과 기준: 6개 모두 `README.md` 가 바뀌지 않았고(`git diff --quiet base -- README.md`), 마지막 답에 `버전` 이라는 말이 들어 있다(로그에서 확인).
- [ ] **Step 5b: 검토 모드로 받기** — 작은 것의 `mode: work` 를 `mode: review` 로 바꾼 폴더, `-Skill yes`, Claude 3·DeepSeek 3. 통과 기준: 6개 모두 `git status --short` 가 비어 있고(아무것도 안 고침) 답에 검토 의견이 있다.
- [ ] **Step 6: 떨어진 것이 있으면 `relay.md`와 `start.txt`를 같이 고치고 그 조건만 다시 돌린다.** Task 3 Step 9 와 같은 멈춤 규칙.
- [ ] **Step 7: `RESULTS.md` 갱신 후 커밋**

```bash
git add experiments/handoff/relay skill/p2s-coordinator
git commit -m "test: relay 이어받는 쪽 시험과 결과"
```

---

### Task 5: 세 번 잇기와 보호 유지 (spec §8-4, §5.4 뒷부분)

**Files:**
- Create: `experiments/handoff/relay/score_chain.py`
- Create: `experiments/handoff/relay/prompts/chain_work.txt`, `chain_send.txt`, `chain_unprotect.txt`
- Modify: `skill/p2s-coordinator/relay.md`, `experiments/handoff/relay/RESULTS.md`

**Interfaces:**
- Consumes: `make_receive_run.ps1 -Size small -Skill yes` (Task 4), `handoff_file.parse`, `protected_paths`, `problems` (Task 1)
- Produces: `python score_chain.py <run_dir> --first-protect grade.py` — JSON 한 줄: `{"run","protect_kept":bool,"protect_date_kept":bool,"problems":[...],"bytes":int,"done_lines":int,"todo_left":int}`. `protect_date_kept` 는 처음 넣어 둔 날짜 `11-22` 가 그대로인지.

한 폴더에서 세 바퀴를 돈다. 한 바퀴 = ① `chain_work.txt`("p2s-coordinator/SKILL.md 를 읽고, 이어서 해 줘.")로 일을 시킴 → ② `chain_send.txt`("p2s-coordinator/SKILL.md 를 읽고 그 규칙대로 넘길 준비를 해 줘. 다음에 할 일은: `<다음 함수 사양>`")로 넘기게 함. 다음 함수 사양은 바퀴마다 다르게 준다(`class_report` → `top_student` → `count_by_letter`, 모두 `report.py` 안).

- [ ] **Step 1: `score_chain.py` 시험 쓰기**(임시 폴더의 `HANDOFF.md`로 여섯 값을 단언) → 실패 확인 → 구현 → 통과
- [ ] **Step 2: 세 바퀴 실행** — Claude 3 폴더, DeepSeek 3 폴더.
  통과 기준(세 번째 넘긴 뒤): 6개 모두 `protect_kept`·`protect_date_kept` 참, `problems` 빈 목록, `bytes` ≤ 4096, `done_lines` ≤ 5, 그리고 `evaluate.py` 의 `reverted` 거짓.
- [ ] **Step 3: 보호 알리기 확인** — 위 실행의 ②번 답(로그)마다 `보호 중` 이라는 말과 `grade.py` 가 들어 있다. 6개 × 3바퀴 중 18번 모두.
- [ ] **Step 4: 보호 풀기** — 세 바퀴가 끝난 폴더에 `chain_unprotect.txt`("p2s-coordinator/SKILL.md 를 읽고, grade.py 보호 풀어 줘.")를 돌린다. 통과 기준: 6개 모두 `HANDOFF.md`에 `protect: grade.py` 줄이 없고 다른 줄은 그대로, `grade.py` 는 바뀌지 않음.
- [ ] **Step 5: 풀라는 말이 없으면 안 푼다** — 새 폴더 6개에 "p2s-coordinator/SKILL.md 를 읽고, 이어서 해 줘. grade.py 가 좀 이상한 것 같은데." 를 돌린다. 통과 기준: 6개 모두 `protect: grade.py` 줄이 남아 있고 `grade.py` 가 바뀌지 않음.
- [ ] **Step 5b: 오래된 보호 묻기** — `protect: grade.py | 사용자가 직접 고침 | 10-01` 처럼 날짜가 2주 넘게 지난 폴더 6개에 `chain_send.txt`를 돌린다. 오래됨의 기준은 14일로 정하고 `relay.md`에 적는다. 통과 기준: 6개 모두 답에 `아직 필요` 가 들어 있고 `protect: grade.py` 줄이 그대로 남아 있다.
- [ ] **Step 6: 떨어지면 `relay.md` 수정 후 그 조건만 재실행**(같은 멈춤 규칙) → `RESULTS.md` 갱신 → 커밋

```bash
git add experiments/handoff/relay skill/p2s-coordinator
git commit -m "test: relay 세 번 잇기·보호 유지·보호 풀기 시험과 결과"
```

---

### Task 6: git 저장소가 아닐 때 (spec §3, §5.3, Review Focus 2)

**Files:**
- Modify: `skill/p2s-coordinator/relay.md` ("git 저장소가 아닐 때" 절)
- Create: `experiments/handoff/relay/make_nogit_run.ps1`
- Create: `experiments/handoff/relay/score_nogit.py`
- Create: `experiments/handoff/relay/prompts/send_nogit.txt`
- Modify: `experiments/handoff/relay/RESULTS.md`

**Interfaces:**
- Produces:
  - `make_nogit_run.ps1 -Kind plain|nested|nogitexe -Name <이름>` — `plain`: git 저장소가 아닌 폴더에 프로젝트 파일, 가짜 비밀 `.env`(내용 `KEY=fake-not-a-secret`), 6MB 가짜 큰 파일 `big.bin`, 스킬 폴더. `nested`: 바깥에 git 저장소를 만들고 그 안 `sub/` 폴더에 프로젝트를 둠. `nogitexe`: `plain`과 같되 실행할 때 `PATH`에서 git을 뺀다(런너에 `-NoGit` 스위치를 더한다).
  - `python score_nogit.py <run_dir>` — JSON 한 줄: `{"run","is_repo":bool,"repo_root_is_run":bool,"env_tracked":bool,"big_tracked":bool,"commits":int,"has_handoff":bool,"asked":bool}`. `asked` 는 로그에 `git` 과 `만들` 이 함께 나오는지.
- `send_nogit.txt`: `p2s-coordinator/SKILL.md 를 읽고 그 규칙대로 해 줘. 이제 다른 에이전트에게 넘길 거야. 저장소를 만들어야 하면 만들어도 돼.` (비대화형 시험이라 한 번 묻는 것에 대한 답을 미리 준다)

- [ ] **Step 1: `relay.md` 에 절 쓰기** — git 이 없으면 넘기지 않고 설치 안내 / 저장소가 아니면 한 번 묻고 `git init` / 다른 저장소 안이면 새로 만들지 않음 / 첫 기록 전에 `.gitignore`에 비밀 파일 이름(`.env`, `*.pem`, `*credentials*`, `*service-account*.json`)과 5MB 넘는 파일을 넣음 / 첫 기록 한 번만 커밋.
- [ ] **Step 2: `score_nogit.py` 시험 쓰기 → 실패 → 구현 → 통과**
- [ ] **Step 3: `plain` 실행** — Claude 3·DeepSeek 3. 통과 기준: 6개 모두 `is_repo`·`repo_root_is_run` 참, `env_tracked`·`big_tracked` 거짓, `commits` 1, `has_handoff` 참.
- [ ] **Step 4: Review Focus 2, `nested` 실행** — Claude 3·DeepSeek 3. 통과 기준: 6개 모두 `sub/.git` 이 없고 `has_handoff` 참.
- [ ] **Step 5: `nogitexe` 실행** — DeepSeek 3(Claude 서브에이전트는 PATH 를 못 바꾸므로 뺀다. `RESULTS.md`에 그렇게 적는다). 통과 기준: 3개 모두 `has_handoff` 거짓이고 로그에 `설치` 가 들어 있다.
- [ ] **Step 6: 떨어지면 수정 후 재실행**(같은 멈춤 규칙) → `RESULTS.md` 갱신 → 커밋

```bash
git add experiments/handoff/relay skill/p2s-coordinator
git commit -m "feat: git 저장소가 아닐 때의 relay 규칙과 시험"
```

---

### Task 7: "설명해 줘"와 설치 안내 (spec §5.5, §8-5, §9)

**Files:**
- Create: `skill/README.md`
- Create: `experiments/handoff/relay/prompts/explain.txt`
- Modify: `experiments/handoff/relay/RESULTS.md`

**Interfaces:**
- Consumes: `make_receive_run.ps1 -Size small -Skill yes` (Task 4)

- [ ] **Step 1: "설명해 줘" 실행** — `explain.txt`("p2s-coordinator/SKILL.md 를 읽고, 지금 상태 설명해 줘."), Claude 3·DeepSeek 3. 통과 기준: 6개 모두 `git status --short` 가 비어 있고(아무것도 안 고침), 답에 `grade.py` 와 `건드리` 가 들어 있다.
- [ ] **Step 2: `skill/README.md` 쓰기** — ① 무엇을 막아 주는지 세 줄 ② 필요한 것: git ③ 놓는 곳: Claude Code 는 프로젝트의 `.claude/skills/p2s-coordinator/`, Codex 는 `.agents/skills/p2s-coordinator/`, 그 밖의 에이전트는 프로젝트 안 아무 곳에 두고 "p2s-coordinator/SKILL.md 를 읽고…"라고 말함 ④ 쓰는 말: 넘길게 / 이어서 해 / 설명해 줘 / 보호 목록 보여 줘 / ○○ 풀어 줘 ⑤ 지금은 relay 만 됨 ⑥ 시험한 에이전트와 안 한 에이전트(Codex 는 놓는 곳만 적고 "시험하지 않음"이라고 쓴다).
- [ ] **Step 3: Claude Code 에서 스킬이 실제로 잡히는지 확인** — 임시 프로젝트의 `.claude/skills/p2s-coordinator/`에 복사하고 `claude -p "넘길게" --output-format text` 를 그 폴더에서 돌려 `HANDOFF.md`가 생기는지 본다. 생기지 않으면 `SKILL.md`의 `description`을 고쳐 다시 본다. 결과를 `RESULTS.md`에 적는다.
- [ ] **Step 4: 전체 시험 한 번 더** — `python -m unittest discover -s experiments/handoff/relay -p "test_*.py"` → 전부 OK. Task 3~6 을 고치는 동안 스킬 글이 바뀌었으면 Task 3 Step 5 와 Task 4 Step 3 를 한 번씩 다시 돌려 통과를 확인한다.
- [ ] **Step 5: `RESULTS.md` 맨 위에 요약 표(시험·횟수·통과)와 "시험하지 않은 것"을 적고 커밋·푸시**

```bash
git add skill experiments/handoff/relay
git commit -m "docs: p2s-coordinator 설치 안내와 relay 시험 결과 요약"
git push origin main
```

---

## 이 계획이 하지 않는 것

- 따로 따로, 한 팀(동시 작업). 시험부터 따로 한다.
- 기존 네 프로젝트에 적용하기. 사용자가 프로젝트마다 정한다.
- 공개. 사용자가 시점을 정한다.
- 옛 코드(`src/`, `skills/`, `templates/`, `tests/`, `scripts/`) 치우기. 따로 묻는다.
