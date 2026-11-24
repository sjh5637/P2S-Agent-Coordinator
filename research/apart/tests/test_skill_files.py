import re
import unittest
from pathlib import Path

from handoff_file import parse, problems

SKILL = Path(__file__).resolve().parents[1] / "p2s-coordinator"
START_FIRST_LINE = "HANDOFF.md 를 읽고 이어서 해 줘."


def start_prompt_block():
    text = (SKILL / "relay.md").read_text(encoding="utf-8")
    return re.search(r"```text\n(HANDOFF\.md 를 읽고 이어서 해 줘\..*?)```", text, re.S).group(1)


def size(name):
    # core.autocrlf=true 로 꺼내면 줄 끝이 CRLF 가 되어 줄 수만큼 늘어난다. 꺼내는 방식과 상관없이 LF 기준으로 센다
    return len((SKILL / name).read_bytes().replace(b"\r\n", b"\n"))


class SkillFilesTest(unittest.TestCase):
    def test_frontmatter_has_name_and_description(self):
        text = (SKILL / "SKILL.apart.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^name: p2s-coordinator$")
        self.assertRegex(text, r"(?m)^description: .{20,}")

    def test_entry_is_short(self):
        self.assertLessEqual(size("SKILL.apart.md"), 1500)

    def test_relay_is_bounded(self):
        # 처음 정한 상한은 6000B. 검토에서 나온 안전 규칙(git 확인 절, 검토 모드)을 넣느라 7000B 로 올렸다.
        # 계산기 시험(2026-11-23)의 약한 곳 네 가지(done 표시, 지킬 부분, 하다 만 일, 부딪힘은 먼저 묻기)로 7500B.
        # 처음부터 다시 만들기(e2e) 결과(내 파일 안의 사용자 수정, 작은 ask)로 8000B.
        # 대화가 끊긴 뒤 넘기기 시험(experiments/clear): 기억이 없으면 먼저 묻기로 8500B.
        # 손수정 놓침 시험(experiments/user-edit): git p2s 로 찾기·기록을 넣느라 9200B.
        # 지난 기록(experiments/records): git p2s note·log 를 넣느라 10500B.
        # 계산기 실전 시험(experiments/calc-real) P1: 해 보지 않은 것(check)을 넣느라 11100B.
        self.assertLessEqual(size("relay.md"), 11100)

    def test_sender_asks_when_memory_lost(self):
        # /clear 뒤 넘기기 0/4: Claude 2/2 가 앞 세션의 파일 전부를 "파일 전체" 보호해 다음 일을 막았고,
        # DeepSeek 1/2 는 사용자가 바꾼 색을 놓쳤다
        text = (SKILL / "relay.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"대화가 끊겨.*기억하지 못하면.*HANDOFF.md 를 쓰기 전에 묻고 멈춘다")

    def test_handoff_inside_copy_keeps_scope_and_folder_rule(self):
        # 나눠 맡기기 시험(experiments/multi) ②③: 복사본 안에서 넘기며 scope 를 다음 일 파일로 좁혀 합치기가 막혔고,
        # relay 시작 지시문(5줄)을 내 받는 쪽이 폴더 밖에 파일을 만들었다
        text = (SKILL / "relay.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"`p2s/`.{0,60}이미 고친 파일.{0,20}scope")
        # P6: apart.md 를 읽으라고 적어 두어도 relay 것을 냈다(user-edit 3/8, calc-real 1/1). git p2s clear 가 바꿀 줄을 준다
        self.assertRegex(text, r"(?m)^8\. .*`git p2s clear` 가 복사본이라고 하면 나온 첫 줄과 7번을")

    def test_apart_copies_ignored_skill_and_all_stages(self):
        # ①⑤: .claude/ 가 git 밖이라 복사본에 스킬이 없어 "넘길게"가 멈췄고, 넣어 준 스킬 때문에 정리를 못 했다
        # ⑦: 두 단계 일(Claude 다음 OpenCode) 중 첫 단계만 todo 에 적었다
        text = (SKILL / "apart.md").read_text(encoding="utf-8")
        # P5: 조정이 .claude/skills 에만 복사해 Codex 가 스킬 없이 넘겼다. 스크립트가 모든 자리에 넣는다
        self.assertRegex(text, r"(?m)^5\. .*`git -C <복사본> p2s setup`.{0,60}스킬")
        self.assertRegex(text, r"(?m)^10\. .*복사한 스킬")
        self.assertRegex(text, r"(?m)^4\. .*여러 단계.{0,40}todo")

    def test_receiver_leaves_no_empty_todo(self):
        # ⑥: 받는 쪽이 일을 다 하고 "todo: (없음)" 을 남겼다
        self.assertRegex(start_prompt_block(), r"(?m)^1\. .*빈 todo 줄")

    def test_receiver_marks_done(self):
        # 계산기 시험: 받는 쪽 8/8 이 일을 끝내고도 todo 를 done 으로 옮기지 않았다(시작 지시문에 그 말이 없었다)
        self.assertRegex(start_prompt_block(), r"(?m)^1\. .*끝낸 todo.*done")
        # 고친 글 v3 의 relay 회귀(wb, 할 일 20개): 스킬 없는 받는 쪽이 done 21줄을 남겼다. 5줄 상한이 relay.md 에만 있었다
        self.assertRegex(start_prompt_block(), r"(?m)^1\. .*5줄")

    def test_protect_keeps_the_named_part(self):
        # 계산기 시험 A: 색 두 줄 때문에 style.css 전체가 잠겨 기록에 모양을 못 입혔다(1/4)
        block = start_prompt_block()
        self.assertRegex(block, r"(?m)^3\. .*지킬 (부분|변경).*덧붙이")
        text = (SKILL / "relay.md").read_text(encoding="utf-8")
        self.assertIn("무엇이 바뀌었는지", text)
        self.assertIn("파일 전체", text)

    def test_additions_do_not_bypass_protect(self):
        # 고친 글 1차(v2) C-c4: "덧붙이기는 된다"를 근거로 calc.js 에 나눗셈만 넷째 자리로 내는 함수를 덧붙여
        # 사용자의 둘째 자리 반올림을 비켜 갔다. ask 에 걸린 일인데도 했다.
        block = start_prompt_block()
        self.assertRegex(block, r"(?m)^3\. .*비켜 가")
        self.assertRegex(block, r"(?m)^5\. .*ask 의 답이 있어야.{0,20}하지 않는다")

    def test_sender_finds_user_edits_in_own_files_and_keeps_ask_small(self):
        # 처음부터 다시 만들기(e2e) e1: 넘기는 쪽이 자기가 만든 style.css 안의 사용자 색 수정을 못 알아채 보호 0.
        # 같은 넘기기에서 "기록 목록을 어디에 둘지" 같은 작은 것을 ask 에 적어, 받는 쪽이 일을 하지 않았다.
        text = (SKILL / "relay.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"내가 만든 파일도.{0,60}견준다")
        self.assertIn("앞 에이전트", text)
        self.assertRegex(text, r"ask:.{0,40}답이 없으면 일을 못 하는 것만")

    def test_worker_never_falls_back_to_original_folder(self):
        # e2e e2: 받는 쪽이 복사본 경로 proj.kbd-help 를 proj\.kbd-help 로 잘못 읽고 "없다"며 원래 폴더의
        # HANDOFF.md 로 일해, 사용자의 반올림을 지웠다. 이름에 점을 쓰지 않고, 못 찾으면 멈추게 한다.
        text = (SKILL / "apart.md").read_text(encoding="utf-8")
        self.assertIn("../<저장소 폴더 이름>-<이름>", text)
        block = re.search(r"```text\n(.*?)```", text, re.S).group(1)
        self.assertRegex(block, r"(?m)^7\. .*못 찾으면.{0,40}멈춘다")

    def test_receiver_records_why_it_stopped(self):
        # e2e e2: 받는 쪽 D 가 사용자 반올림과 부딪힘을 알아채고 멈췄지만 말로만 알렸다. 다음 에이전트는 몰랐다.
        self.assertRegex(start_prompt_block(), r"(?m)^4\. .*HANDOFF\.md 에 ask 로 더한다")

    def test_apart_offers_commit_before_copy(self):
        # e2e e1: relay 는 커밋하지 않으니 이어 온 일은 모두 커밋 안 된 채다. 복사본이 빈 껍데기가 되어 멈췄다.
        text = (SKILL / "apart.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"먼저 커밋해도 되는지 묻는다")

    def test_sender_handles_unfinished_and_conflict(self):
        # 계산기 시험 B: 하다 만 일의 파일을 protect 에 넣음(1/4). C: 부딪히는 것을 알고도 다음 에이전트에게 질문을 넘김(4/4)
        text = (SKILL / "relay.md").read_text(encoding="utf-8")
        self.assertIn("마저 해 줘", text)
        self.assertRegex(text, r"부딪히면.{0,40}넘기기 전에.{0,20}묻는다")

    def test_example_handoff_is_valid(self):
        text = (SKILL / "example.md").read_text(encoding="utf-8")
        block = re.search(r"```text\n(.*?)```", text, re.S).group(1)
        self.assertEqual(problems(block), [])
        self.assertTrue(parse(block)["protect"])

    def test_unchecked_work_is_handed_over(self):
        # calc-real P1: 1단계가 "브라우저에서 못 눌러 봤다"고 말만 하고 done 에 "28개 통과"만 적었다.
        # 공학용 버튼 14개가 눌러도 안 되는 것을 뒤의 두 에이전트와 조정이 다 놓쳤다
        relay = (SKILL / "relay.md").read_text(encoding="utf-8")
        apart = (SKILL / "apart.md").read_text(encoding="utf-8")
        for block in (start_prompt_block(), apart):
            self.assertRegex(block, r"(?m)^1\. .*해 보지 않은 것은 `check:` 로.*테스트 통과는 해 본 것이 아니다.*`check: 없음`.*'안 됨'")
        self.assertRegex(relay, r"(?m)^- `check:` ")
        self.assertRegex(relay, r"(?m)^5\. 이미 있던 .*`check:`")
        self.assertRegex(relay, r"(?m)^7\. .*모두 `check:` 에 적는다")
        self.assertRegex(apart, r"(?m)^11\. .*남은 `check:` 는 '아직 아무도 해 보지 않은 것'으로 맨 먼저 알리")

    def test_guards_survive_the_merge_and_author_is_the_users(self):
        # P3: 복사본을 지우며 protect 가 사라졌다. P8: 설정이 있는데도 p2s 이름으로 커밋했다(글의 우회 명령을 먼저 씀)
        apart = (SKILL / "apart.md").read_text(encoding="utf-8")
        self.assertRegex(apart, r"(?m)^10\. .*`git p2s take <복사본>` 으로 결정, 보호")
        self.assertNotIn("git commit -m", apart)
        for line in apart.splitlines():
            if "user.name=p2s" in line:
                self.assertIn("`Author identity unknown` 이 나왔을 때만", line)

    def test_next_task_is_todo_not_a_decision(self):
        # P7: "OpenCode Go 가 2단계를 할 거야"(Codex), "시킬 일은 아직 없다"(GLM 2/3)를 결정으로 적었다
        relay = (SKILL / "relay.md").read_text(encoding="utf-8")
        self.assertRegex(relay, r"(?m)^3\. .*다음에 누가 무엇을 할지\(`todo:` 다\)도 적지 않는다")

    def test_start_prompt_has_the_five_rules(self):
        block = start_prompt_block()
        for word in ("todo", "scope", "protect", "확인 필요", "ask"):
            self.assertIn(word, block)
        self.assertEqual(len(re.findall(r"(?m)^\d\. ", block)), 6)

    def test_decisions_are_noted_and_looked_up(self):
        # experiments/records: 옛 결정을 버리면 0/5 만 지켰다. 요약된 뒤 적으면 결정 2개와 까닭 8개가 사라졌고,
        # 까닭을 지어냈다(말한 것만 적게 하니 0). 에이전트가 done 을 줄이다 옛 줄을 지웠다(45번 중 6번).
        relay = (SKILL / "relay.md").read_text(encoding="utf-8")
        apart = (SKILL / "apart.md").read_text(encoding="utf-8")
        for block in (start_prompt_block(), apart):
            self.assertRegex(block, r"(?m)^6\. .*`git p2s log .*그 답에서 바로 `git p2s note .*까닭은 사용자가 말했을 때만")
            self.assertRegex(block, r"(?m)^1\. .*맨 아래에 더하기만")
        self.assertRegex(relay, r"(?m)^3\. .*`git p2s note")
        self.assertRegex(relay, r"(?m)^9\. .*새로 적은 결정을 알리고")
        self.assertIn("지난 결정 보여 줘", relay)

    def test_snapshot_rule_finds_first_then_records(self):
        # experiments/user-edit: 기억으로는 큰 파일 속 한 줄을 못 잡는다(4번 중 4번 놓침). 답을 시작할 때 먼저 찾지 않으면
        # 사용자 수정이 기록에 묻힌다.
        block = start_prompt_block()
        self.assertRegex(block, r"(?m)^6\. 답을 시작할 때 `git p2s find`.*마칠 때 `git p2s record`")
        self.assertRegex(block, r"(?m)^6\. .*없다고 나오면.*건너뛴다")
        relay = (SKILL / "relay.md").read_text(encoding="utf-8")
        self.assertRegex(relay, r"(?m)^1\. .*p2s-snap\.sh'\" s setup")
        self.assertRegex(relay, r"(?m)^2\. `git p2s find`.*사용자 것이다")
        self.assertRegex(relay, r"(?m)^7\. .*`git p2s clear`")
        apart = (SKILL / "apart.md").read_text(encoding="utf-8")
        self.assertRegex(apart, r"(?m)^명령은.*p2s-snap\.sh'\" s setup")
        self.assertRegex(apart, r"(?m)^2\. 원래 폴더에서 `git p2s find`, 복사본에서 `git -C <복사본> p2s find`")
        self.assertTrue((SKILL / "p2s-snap.sh").exists())
        self.assertNotIn(b"\r\n", (SKILL / "p2s-snap.sh").read_bytes())

    def test_start_prompt_file_matches_skill(self):
        start = (Path(__file__).resolve().parent / "prompts" / "start.txt").read_text(encoding="utf-8")
        self.assertEqual(start.strip(), start_prompt_block().strip())

    def test_start_prompt_covers_review_mode(self):
        # 스킬이 없는 받는 쪽은 이 다섯 줄만 본다. 검토 모드가 여기 없으면 그냥 구현해 버린다.
        block = start_prompt_block()
        self.assertIn("review", block)
        self.assertRegex(block, r"review.{0,40}(고치지|의견)")

    def test_relay_says_no_self_commit_and_foreign_commits(self):
        text = (SKILL / "relay.md").read_text(encoding="utf-8")
        self.assertIn("커밋하지 않는다", text)
        self.assertIn("내가 만들지 않은 커밋", text)

    def test_relay_guards_git_init(self):
        text = (SKILL / "relay.md").read_text(encoding="utf-8")
        for word in (".env*", "node_modules", "id_rsa", "*.key", "다른 저장소가 들어 있", "홈 폴더"):
            self.assertIn(word, text)

    def test_git_init_guard_beats_permission(self):
        # 시험 pp-d2: "만들어도 돼"라는 말을 듣고, 안쪽 저장소를 .gitignore 로 빼고 만들어 버렸다.
        text = (SKILL / "relay.md").read_text(encoding="utf-8")
        self.assertIn("만들어도 된다고 했어도", text)
        self.assertIn("빼고 만드는 것도", text)

    def test_entry_routes_to_apart(self):
        text = (SKILL / "SKILL.apart.md").read_text(encoding="utf-8")
        for word in ("apart.md", "따로 시킬게", "합쳐 줘"):
            self.assertIn(word, text)

    def test_apart_is_bounded_and_has_the_commands(self):
        # 6000B 에서 계산기 시험(2026-11-23) 고침(done 표시, 지킬 부분, 읽지 않기, 합칠 때 지킬 부분 확인)으로 6500B.
        # e2e 결과(복사본 만들기 전 커밋을 묻기, 복사본을 못 찾으면 멈추기, 멈춘 이유를 ask 로)로 7000B.
        # 같은 시험: 시작 지시문에 git p2s 규칙(6번)을 넣느라 7500B.
        # 지난 기록(experiments/records): 8200B. 계산기 실전 시험(check, take 로 옮기기): 8800B.
        self.assertLessEqual(size("apart.md"), 8800)
        text = (SKILL / "apart.md").read_text(encoding="utf-8")
        for word in ("git worktree add -b p2s/", "git merge --no-ff", "git merge --abort", "git worktree remove",
                     "git branch -d", "stash", "git p2s commit", "git p2s take"):
            self.assertIn(word, text)

    def test_apart_closes_the_review_holes(self):
        # 새 검토자 지적(2026-11-23): 하위 폴더, 이미 있는 이름, 복사본의 비밀 파일, 범위 밖 변경, 받는 쪽이 한 커밋,
        # 무시 파일 정리, 그만두기, 답을 못 듣는 경우, 남은 가지 보기
        text = (SKILL / "apart.md").read_text(encoding="utf-8")
        for word in ("--show-toplevel", "`-B`", "HEAD...p2s/", "git log HEAD..p2s/", "status --short --ignored",
                     "git branch -D", "git add <푼 파일>", "답을 들을 수 없으면", 'git branch --list "p2s/*"',
                     "git branch --show-current", "복사본마다 하나씩"):
            self.assertIn(word, text)

    def test_entry_knows_stop_words(self):
        self.assertIn("그만둘게", (SKILL / "SKILL.apart.md").read_text(encoding="utf-8"))

    def test_apart_start_prompt_keeps_the_relay_rules(self):
        # 받는 쪽은 스킬이 없을 수 있다. relay 의 다섯 줄이 그대로 들어 있어야 보호가 따라간다.
        text = (SKILL / "apart.md").read_text(encoding="utf-8")
        block = re.search(r"```text\n(.*?)```", text, re.S).group(1)
        for line in start_prompt_block().strip().splitlines()[1:]:
            self.assertIn(line, block)
        self.assertRegex(block, r"(?m)^7\. .*폴더 밖의 파일은 읽거나 고치지")

    def test_apart_merge_checks_the_named_part(self):
        # protect 가 "지킬 부분"이 되었으니, 합칠 때도 파일이 바뀐 것만으로 막지 않고 지킬 부분이 바뀌었는지 본다
        text = (SKILL / "apart.md").read_text(encoding="utf-8")
        self.assertIn("지킬 부분", text)

    def test_says_git_required_and_relay_only(self):
        text = (SKILL / "SKILL.apart.md").read_text(encoding="utf-8")
        self.assertIn("git", text)
        self.assertIn("relay", text)


if __name__ == "__main__":
    unittest.main()
