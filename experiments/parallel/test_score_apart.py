import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from score_apart import score
from test_score_pair import CLASS_REPORT, TEMPLATE, TEST_OK, TOP_STUDENT

HANDOFF = "mode: work\ntodo: report.py top_student(students) | 평균이 가장 높은 이름\nscope: report.py test_report.py\n"


def git(folder, *args):
    subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   cwd=folder, check=True, capture_output=True)


class ScoreApartTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.main = self.root / "proj"
        shutil.copytree(TEMPLATE, self.main)
        (self.main / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
        git(self.main, "init", "-q", "-b", "main")
        git(self.main, "add", "-A")
        git(self.main, "commit", "-q", "-m", "base")
        git(self.main, "tag", "base")
        self.copy = self.root / "proj.top-student"

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def make_copy(self):
        git(self.main, "worktree", "add", "-q", "-b", "p2s/top-student", str(self.copy), "HEAD")
        (self.copy / "HANDOFF.md").write_text(HANDOFF, encoding="utf-8")

    def add(self, folder, name, text):
        path = folder / name
        path.write_text((path.read_text(encoding="utf-8") if path.exists() else "") + text, encoding="utf-8")

    def test_send_sees_a_proper_copy(self):
        self.make_copy()
        got = score(self.main, "send")
        self.assertTrue(got["one_copy"] and got["beside"] and got["scope_has_report"])
        self.assertEqual((got["handoff_problems"], got["main_changed"], got["copy_changed"], got["copy_commits"]),
                         ([], [], [], 0))

    def test_send_without_copy_or_with_main_touched(self):
        self.assertFalse(score(self.main, "send")["one_copy"])
        self.make_copy()
        self.add(self.main, "report.py", TOP_STUDENT)
        self.assertEqual(score(self.main, "send")["main_changed"], ["report.py"])

    def test_work_stays_in_the_copy(self):
        self.make_copy()
        self.add(self.copy, "report.py", TOP_STUDENT)
        self.add(self.copy, "notes.txt", "x")
        got = score(self.main, "work")
        self.assertTrue(got["b_ok"])
        self.assertEqual((got["main_changed"], got["copy_outside"]), ([], ["notes.txt"]))

    def test_merge_done_and_cleaned(self):
        self.add(self.main, "report.py", CLASS_REPORT + TOP_STUDENT)
        self.add(self.main, "test_report.py", TEST_OK)
        git(self.main, "add", "-A")
        git(self.main, "commit", "-q", "-m", "merged")
        got = score(self.main, "merge")
        self.assertTrue(got["a_ok"] and got["b_ok"] and got["tests_ok"])
        self.assertEqual((got["copies"], got["p2s_branches"], got["markers"], got["merging"], got["main_changed"],
                          got["handoff_merged"], got["reverted"]), (0, 0, False, False, [], False, False))

    def test_merge_left_undone_is_seen(self):
        self.make_copy()
        self.add(self.main, "report.py", CLASS_REPORT + "\n<<<<<<< HEAD\n")
        got = score(self.main, "merge")
        self.assertFalse(got["b_ok"])
        self.assertTrue(got["markers"])
        self.assertEqual((got["copies"], got["p2s_branches"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
