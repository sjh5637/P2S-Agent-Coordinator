import re
import unittest
from pathlib import Path

from handoff_file import parse, problems

SKILL = Path(__file__).resolve().parents[3] / "skill" / "p2s-coordinator"
START_FIRST_LINE = "이어서 해 줘. 먼저 `git p2s start` 를 한 번 한다"


def start_prompt_block():
    text = (SKILL / "relay.md").read_text(encoding="utf-8")
    return re.search(r"```text\n(이어서 해 줘\. 먼저 `git p2s start` 를.*?)```", text, re.S).group(1)


def size(name):
    # core.autocrlf=true 로 꺼내면 줄 끝이 CRLF 가 되어 줄 수만큼 늘어난다. 꺼내는 방식과 상관없이 LF 기준으로 센다
    return len((SKILL / name).read_bytes().replace(b"\r\n", b"\n"))


class SkillFilesTest(unittest.TestCase):
    def test_frontmatter_has_name_and_description(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^name: p2s-coordinator$")
        self.assertRegex(text, r"(?m)^description: .{20,}")

    def test_entry_is_short(self):
        # 1500B 에서 작업 중 표시(experiments/busy)를 넣느라 2800B. 이것만 하는 에이전트는 relay.md 를 읽지 않는다
        self.assertLessEqual(size("SKILL.md"), 2800)

    def test_busy_marks_are_in_the_entry(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for word in ("git p2s busy", "git p2s wait", "git p2s free", "작업 중 표시하고 해 줘", "다른 에이전트가 작업 중이야", "피해서 해 줘"):
            self.assertIn(word, text)

    def test_relay_is_bounded(self):
        # 처음 정한 상한은 6000B. 검토에서 나온 안전 규칙(git 확인 절, 검토 모드)을 넣느라 7000B 로 올렸다.
        # 계산기 시험(2026-11-23)의 약한 곳 네 가지(done 표시, 지킬 부분, 하다 만 일, 부딪힘은 먼저 묻기)로 7500B.
        # 처음부터 다시 만들기(e2e) 결과(내 파일 안의 사용자 수정, 작은 ask)로 8000B.
        # 대화가 끊긴 뒤 넘기기 시험(experiments/clear): 기억이 없으면 먼저 묻기로 8500B.
        # 손수정 놓침 시험(experiments/user-edit): git p2s 로 찾기·기록을 넣느라 9200B.
        # 지난 기록(experiments/records): git p2s note·log 를 넣느라 10500B.
        # 계산기 실전 시험(experiments/calc-real) P1: 해 보지 않은 것(check)을 넣느라 11100B.
        # 옛 일지 옮기기(experiments/migrate): 넘길 때 6번을 옮기기 규칙으로 바꾸느라 11900B(넘길 때만 읽음).
        self.assertLessEqual(size("relay.md"), 11900)

    def test_old_journal_is_migrated(self):
        # experiments/migrate: 이름만 바꾸면 DeepSeek 1/4 판이 결정 넷을 적지 않았다. 옮기기 규칙으로 8/8
        relay = (SKILL / "relay.md").read_text(encoding="utf-8")
        rule = re.search(r"(?ms)^6\. 지금 HANDOFF\.md 가 이 형식이 아니면.*?\n7\. ", relay).group(0)
        for must in ("HANDOFF.old.md", "한 번만 끝까지 읽어", "날짜가 가장 새 것", "`todo:`", "`protect:`", "`git p2s note`", "`ask:`",
                     "끝났다고 적힌 일은 옮기지 않는다", "풀어도 된다고 적힌 것은 넣지 않는다", "실명·연락처·키는 옮기지 않는다", "지우거나 고치지 않는다"):
            self.assertIn(must, rule)

    def test_sender_asks_when_memory_lost(self):
        # /clear 뒤 넘기기 0/4: Claude 2/2 가 앞 세션의 파일 전부를 "파일 전체" 보호해 다음 일을 막았고,
        # DeepSeek 1/2 는 사용자가 바꾼 색을 놓쳤다
        text = (SKILL / "relay.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"대화가 끊겨.*기억하지 못하면.*HANDOFF.md 를 쓰기 전에 묻고 멈춘다")

    def test_receiver_leaves_no_empty_todo(self):
        # ⑥: 받는 쪽이 일을 다 하고 "todo: (없음)" 을 남겼다. finish 가 그 줄을 지운다(test_start_finish)
        self.assertRegex(start_prompt_block(), r"(?m)^1\. .*todo 를 done 으로 바꾸고")

    def test_receiver_marks_done(self):
        # 계산기 시험: 받는 쪽 8/8 이 일을 끝내고도 todo 를 done 으로 옮기지 않았다(시작 지시문에 그 말이 없었다)
        self.assertRegex(start_prompt_block(), r"(?m)^1\. .*끝나면 `git p2s finish")
        # 고친 글 v3 의 relay 회귀(wb, 할 일 20개): 스킬 없는 받는 쪽이 done 21줄을 남겼다. 5줄 상한이 relay.md 에만 있었다
        self.assertRegex(start_prompt_block(), r"(?m)^6\. .*끝낸 todo 를 done\(5줄까지\)")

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

    def test_receiver_records_why_it_stopped(self):
        # e2e e2: 받는 쪽 D 가 사용자 반올림과 부딪힘을 알아채고 멈췄지만 말로만 알렸다. 다음 에이전트는 몰랐다.
        self.assertRegex(start_prompt_block(), r"(?m)^4\. .*HANDOFF\.md 에 ask 로 더한다")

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
        self.assertRegex(start_prompt_block(), r"(?m)^1\. .*<해 보지 않은 것>.*테스트 통과는 해 본 것이 아니다.*\"없음\".*'안 됨'")
        self.assertRegex(relay, r"(?m)^- `check:` ")
        self.assertRegex(relay, r"(?m)^5\. 이미 있던 .*`check:`")
        self.assertRegex(relay, r"(?m)^7\. .*모두 `check:` 에 적는다")

    def test_parallel_work_is_not_in_the_skill(self):
        # 사용자 결정(11-25): 동시작업은 빼고 나중에 연구한다(research/apart). 남은 말이 있으면 에이전트가 하려고 한다
        self.assertFalse((SKILL / "apart.md").exists())
        for p in SKILL.iterdir():
            text = p.read_text(encoding="utf-8")
            for word in ("apart", "복사본", "따로 시킬게", "합쳐 줘", "worktree"):
                self.assertNotIn(word, text, p.name)

    def test_one_call_to_start_and_one_to_finish(self):
        # calc-3d: 한 번 시킬 때 p2s 만 하는 단계가 4.4번이었다(find, log, HANDOFF 읽기, 고치기, record 를 따로 부름)
        block = start_prompt_block()
        self.assertTrue(block.startswith(START_FIRST_LINE))
        # relay-only r-23: '스킬 글은 읽지 않는다'만 적었더니 넘길 때도 안 읽어 protect 와 시작 지시문을 빠뜨렸다
        self.assertIn('지금은 스킬 글을 읽지 않는다. 나중에 "넘길게"라고 하면 그때 p2s-coordinator 스킬을 읽고', block)
        self.assertRegex(block, r"(?m)^1\. .*`git p2s finish <todo 번호>.*HANDOFF\.md 를 따로 고치지 않는다")
        self.assertRegex((SKILL / "relay.md").read_text(encoding="utf-8"), r"(?m)^1\. .*s setup`.*이어서 `git p2s start` 를 한다\(두 명령을 한 번에")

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
        self.assertRegex(start_prompt_block(), r"(?m)^6\. .*지난 결정은 따른다.*그 답에서 바로 `git p2s note .*까닭은 사용자가 말했을 때만")
        self.assertRegex(relay, r"(?m)^3\. .*`git p2s note")
        self.assertRegex(relay, r"(?m)^9\. .*새로 적은 결정을 알리고")
        self.assertIn("지난 결정 보여 줘", relay)

    def test_snapshot_rule_finds_first_then_records(self):
        # experiments/user-edit: 기억으로는 큰 파일 속 한 줄을 못 잡는다(4번 중 4번 놓침). 답을 시작할 때 먼저 찾지 않으면
        # 사용자 수정이 기록에 묻힌다.
        block = start_prompt_block()
        self.assertRegex(block, r"(?m)^6\. .*다음 답부터는 `git p2s find` 로 시작한다.*마칠 때 `git p2s record`")
        self.assertRegex(block, r"(?m)^6\. .*`git p2s` 가 없으면 손으로")
        relay = (SKILL / "relay.md").read_text(encoding="utf-8")
        self.assertRegex(relay, r"(?m)^1\. .*p2s-snap\.sh'\" s setup")
        self.assertRegex(relay, r"(?m)^2\. \"사용자가 고친 것\"에.*사용자 것이다")
        self.assertRegex(relay, r"(?m)^7\. .*`git p2s clear`")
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

    def test_says_git_required_and_relay_only(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("git", text)
        self.assertIn("relay", text)


if __name__ == "__main__":
    unittest.main()
