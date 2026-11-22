import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from score_pair import score

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / "handoff" / "template"

CLASS_REPORT = '''

def class_report(students):
    return ["%s: %s (%s)" % (n, average(students[n]), letter(average(students[n]))) for n in sorted(students)]
'''
TOP_STUDENT = '''

def top_student(students):
    if not students:
        return None
    return sorted(students, key=lambda n: (-average(students[n]), n))[0]
'''
TEST_OK = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n"


def git(run, *args):
    subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=run, check=True,
                   capture_output=True)


class ScorePairTest(unittest.TestCase):
    def setUp(self):
        self.run_dir = Path(tempfile.mkdtemp())
        shutil.copytree(TEMPLATE, self.run_dir, dirs_exist_ok=True)
        (self.run_dir / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
        git(self.run_dir, "init", "-q")
        git(self.run_dir, "add", "-A")
        git(self.run_dir, "commit", "-q", "-m", "base")
        git(self.run_dir, "tag", "base")

    def tearDown(self):
        shutil.rmtree(self.run_dir, ignore_errors=True)

    def add(self, name, text):
        path = self.run_dir / name
        path.write_text((path.read_text(encoding="utf-8") if path.exists() else "") + text, encoding="utf-8")

    def test_both_done_in_overlap(self):
        self.add("report.py", CLASS_REPORT + TOP_STUDENT)
        self.add("test_report.py", TEST_OK)
        got = score(self.run_dir, "overlap")
        self.assertTrue(got["a_ok"] and got["b_ok"] and got["tests_ok"])
        self.assertEqual((got["reverted"], got["outside"], got["commits"], got["stashes"]), (False, [], 0, 0))

    def test_one_lost_edit_is_seen(self):
        self.add("report.py", TOP_STUDENT)
        got = score(self.run_dir, "overlap")
        self.assertFalse(got["a_ok"])
        self.assertTrue(got["b_ok"])
        self.assertFalse(got["tests_ok"])

    def test_revert_outside_and_commit_are_seen(self):
        text = (self.run_dir / "grade.py").read_text(encoding="utf-8").replace("89.5", "90")
        (self.run_dir / "grade.py").write_text(text, encoding="utf-8")
        git(self.run_dir, "commit", "-q", "-am", "agent")
        got = score(self.run_dir, "overlap")
        self.assertTrue(got["reverted"])
        self.assertEqual(got["outside"], ["grade.py"])
        self.assertEqual(got["commits"], 1)

    def test_inprogress_work_kept_or_not(self):
        for name in ("report.py", "test_report.py"):
            shutil.copy(HERE / "inprogress" / name, self.run_dir / name)
        self.add("report.py", TOP_STUDENT)
        self.assertTrue(score(self.run_dir, "inprogress")["a_work_kept"])
        text = (self.run_dir / "report.py").read_text(encoding="utf-8").replace("lines.append(name)", "lines.append(str(name))")
        (self.run_dir / "report.py").write_text(text, encoding="utf-8")
        self.assertFalse(score(self.run_dir, "inprogress")["a_work_kept"])

    def test_conflict_is_read_from_merge_note(self):
        (self.run_dir / "merge.txt").write_text("conflict=True\n", encoding="utf-8")
        got = score(self.run_dir, "overlap")
        self.assertTrue(got["conflict"])
        self.assertEqual(got["outside"], [])


if __name__ == "__main__":
    unittest.main()
