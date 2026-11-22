import re
import unittest
from pathlib import Path

from handoff_file import parse, problems

SKILL = Path(__file__).resolve().parents[3] / "skill" / "p2s-coordinator"
START_FIRST_LINE = "HANDOFF.md 를 읽고 이어서 해 줘."


def start_prompt_block():
    text = (SKILL / "relay.md").read_text(encoding="utf-8")
    return re.search(r"```text\n(HANDOFF\.md 를 읽고 이어서 해 줘\..*?)```", text, re.S).group(1)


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
        block = start_prompt_block()
        for word in ("todo", "scope", "protect", "확인 필요", "ask"):
            self.assertIn(word, block)
        self.assertEqual(len(re.findall(r"(?m)^\d\. ", block)), 5)

    def test_start_prompt_file_matches_skill(self):
        start = (Path(__file__).resolve().parent / "prompts" / "start.txt").read_text(encoding="utf-8")
        self.assertEqual(start.strip(), start_prompt_block().strip())

    def test_says_git_required_and_relay_only(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("git", text)
        self.assertIn("relay", text)


if __name__ == "__main__":
    unittest.main()
