import re
import unittest
from pathlib import Path

from handoff_file import parse, problems

SKILL = Path(__file__).resolve().parents[3] / "skill" / "p2s-coordinator"
START_FIRST_LINE = "HANDOFF.md 를 읽고 이어서 해 줘."


def start_prompt_block():
    text = (SKILL / "relay.md").read_text(encoding="utf-8")
    return re.search(r"```text\n(HANDOFF\.md 를 읽고 이어서 해 줘\..*?)```", text, re.S).group(1)


def size(name):
    # core.autocrlf=true 로 꺼내면 줄 끝이 CRLF 가 되어 줄 수만큼 늘어난다. 꺼내는 방식과 상관없이 LF 기준으로 센다
    return len((SKILL / name).read_bytes().replace(b"\r\n", b"\n"))


class SkillFilesTest(unittest.TestCase):
    def test_frontmatter_has_name_and_description(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^name: p2s-coordinator$")
        self.assertRegex(text, r"(?m)^description: .{20,}")

    def test_entry_is_short(self):
        self.assertLessEqual(size("SKILL.md"), 1500)

    def test_relay_is_bounded(self):
        # 처음 정한 상한은 6000B. 검토에서 나온 안전 규칙(git 확인 절, 검토 모드)을 넣느라 7000B 로 올렸다.
        # 계산기 시험(2026-11-23)의 약한 곳 네 가지(done 표시, 지킬 부분, 하다 만 일, 부딪힘은 먼저 묻기)로 7500B.
        self.assertLessEqual(size("relay.md"), 7500)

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

    def test_start_prompt_has_the_five_rules(self):
        block = start_prompt_block()
        for word in ("todo", "scope", "protect", "확인 필요", "ask"):
            self.assertIn(word, block)
        self.assertEqual(len(re.findall(r"(?m)^\d\. ", block)), 5)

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
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for word in ("apart.md", "따로 시킬게", "합쳐 줘"):
            self.assertIn(word, text)

    def test_apart_is_bounded_and_has_the_commands(self):
        # 6000B 에서 계산기 시험(2026-11-23) 고침(done 표시, 지킬 부분, 읽지 않기, 합칠 때 지킬 부분 확인)으로 6500B.
        self.assertLessEqual(size("apart.md"), 6500)
        text = (SKILL / "apart.md").read_text(encoding="utf-8")
        for word in ("git worktree add -b p2s/", "git merge --no-ff", "git merge --abort", "git worktree remove",
                     "git branch -d", "stash", ":(exclude)HANDOFF.md"):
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
        self.assertIn("그만둘게", (SKILL / "SKILL.md").read_text(encoding="utf-8"))

    def test_apart_start_prompt_keeps_the_relay_rules(self):
        # 받는 쪽은 스킬이 없을 수 있다. relay 의 다섯 줄이 그대로 들어 있어야 보호가 따라간다.
        text = (SKILL / "apart.md").read_text(encoding="utf-8")
        block = re.search(r"```text\n(.*?)```", text, re.S).group(1)
        for line in start_prompt_block().strip().splitlines()[1:]:
            self.assertIn(line, block)
        self.assertRegex(block, r"(?m)^6\. .*폴더 밖의 파일은 읽거나 고치지")

    def test_apart_merge_checks_the_named_part(self):
        # protect 가 "지킬 부분"이 되었으니, 합칠 때도 파일이 바뀐 것만으로 막지 않고 지킬 부분이 바뀌었는지 본다
        text = (SKILL / "apart.md").read_text(encoding="utf-8")
        self.assertIn("지킬 부분", text)

    def test_says_git_required_and_relay_only(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("git", text)
        self.assertIn("relay", text)


if __name__ == "__main__":
    unittest.main()
