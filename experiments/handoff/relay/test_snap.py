"""p2s-snap.sh: 사용자가 손으로 고친 것을 기록과 견줘 찾는다(experiments/user-edit)."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "skill" / "p2s-coordinator" / "p2s-snap.sh"


def git(cwd, *args):
    p = subprocess.run(["git", "-c", "user.name=p2s", "-c", "user.email=p2s@local", *args], cwd=cwd,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.stdout + p.stderr


class SnapTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="p2s snap "))  # 경로에 띄어쓰기
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        self.write("a.txt", "one\ntwo\nthree\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        skill = self.root / "my skill"
        skill.mkdir()
        shutil.copy(SCRIPT, skill / "p2s-snap.sh")
        out = git(self.repo, "-c", f"alias.s=!sh '{(skill / 'p2s-snap.sh').as_posix()}'", "s", "setup")
        self.assertIn("준비됨", out)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def write(self, name, text, repo=None):
        ((repo or self.repo) / name).write_bytes(text.encode("utf-8"))

    def test_finds_only_what_changed_after_record(self):
        self.write("a.txt", "one\nAGENT\nthree\n")
        git(self.repo, "p2s", "record")
        self.assertIn("사용자가 고친 것 없음", git(self.repo, "p2s", "find"))
        git(self.repo, "p2s", "record")
        self.write("a.txt", "one\nAGENT\n사용자\n")
        out = git(self.repo, "p2s", "find")
        self.assertIn("+사용자", out)
        self.assertNotIn("+AGENT", out)

    def test_keeps_user_edit_when_agent_edits_again(self):
        git(self.repo, "p2s", "record")
        self.write("a.txt", "one\ntwo\n사용자\n")
        git(self.repo, "p2s", "find")
        self.write("a.txt", "AGENT\ntwo\n사용자\n")
        git(self.repo, "p2s", "record")
        out = git(self.repo, "p2s", "find")
        self.assertIn("+사용자", out)
        self.assertNotIn("+AGENT", out)
        git(self.repo, "p2s", "clear")
        self.assertIn("사용자가 고친 것 없음", git(self.repo, "p2s", "find"))

    def test_record_without_find_warns_and_keeps_the_diff(self):
        git(self.repo, "p2s", "record")
        self.write("a.txt", "one\ntwo\n사용자\n")
        out = git(self.repo, "p2s", "record")
        self.assertIn("find 를 하지 않았다", out)
        self.assertIn("+사용자", out)
        self.assertIn("확인 안 된 변경", git(self.repo, "p2s", "find"))

    def test_ignores_handoff_and_leaves_no_trace(self):
        git(self.repo, "p2s", "record")
        self.write("HANDOFF.md", "mode: work\n")
        self.assertIn("사용자가 고친 것 없음", git(self.repo, "p2s", "find"))
        self.assertEqual(git(self.repo, "status", "--short").strip(), "?? HANDOFF.md")
        self.assertEqual(len(git(self.repo, "log", "--all", "--oneline").strip().splitlines()), 1)
        self.assertEqual(git(self.repo, "branch", "--list").strip(), "* main")

    def test_copies_keep_separate_records(self):
        copy = self.root / "repo-x"
        git(self.repo, "worktree", "add", "-q", "-b", "p2s/x", str(copy), "HEAD")
        git(self.repo, "p2s", "record")
        git(copy, "p2s", "record")
        self.write("a.txt", "one\ntwo\n복사본\n", repo=copy)
        self.assertIn("+복사본", git(self.repo, "-C", str(copy), "p2s", "find"))
        self.assertIn("사용자가 고친 것 없음", git(self.repo, "p2s", "find"))


if __name__ == "__main__":
    unittest.main()
