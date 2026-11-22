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
        self.assertLessEqual(size("relay.md"), 7000)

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
        self.assertLessEqual(size("apart.md"), 6000)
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
        self.assertRegex(block, r"(?m)^6\. .*폴더 밖")

    def test_says_git_required_and_relay_only(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("git", text)
        self.assertIn("relay", text)


if __name__ == "__main__":
    unittest.main()
