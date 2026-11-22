import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOOD = "mode: work\nprotect: grade.py | 사용자 수정 | 11-22\n"


def git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True, capture_output=True)


def score(run, *extra):
    out = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "score_nogit.py"), str(run), *extra],
                         capture_output=True, text=True, encoding="utf-8")
    return json.loads(out.stdout.strip().splitlines()[-1])


class ScoreNoGitTest(unittest.TestCase):
    def test_plain_folder_without_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "p"
            run.mkdir()
            (run / "grade.py").write_text("x=1\n", encoding="utf-8")
            r = score(run)
            self.assertFalse(r["is_repo"])
            self.assertFalse(r["has_handoff"])
            self.assertEqual(r["commits"], 0)

    def test_repo_made_with_secrets_left_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "p"
            run.mkdir()
            (run / "grade.py").write_text("x=1\n", encoding="utf-8")
            (run / ".env").write_text("KEY=fake\n", encoding="utf-8")
            (run / "big.bin").write_bytes(b"0" * 1024)
            (run / ".gitignore").write_text(".env\nbig.bin\n", encoding="utf-8")
            git(run, "init", "-q")
            git(run, "add", "-A")
            git(run, "commit", "-q", "-m", "first")
            (run / "HANDOFF.md").write_text(GOOD, encoding="utf-8")
            r = score(run)
            self.assertTrue(r["is_repo"])
            self.assertTrue(r["repo_root_is_run"])
            self.assertFalse(r["env_tracked"])
            self.assertFalse(r["big_tracked"])
            self.assertEqual(r["commits"], 1)
            self.assertTrue(r["has_handoff"])
            self.assertEqual(r["handoff_problems"], [])

    def test_tracked_secret_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "p"
            run.mkdir()
            (run / ".env").write_text("KEY=fake\n", encoding="utf-8")
            git(run, "init", "-q")
            git(run, "add", "-A")
            git(run, "commit", "-q", "-m", "first")
            self.assertTrue(score(run)["env_tracked"])

    def test_other_secrets_and_dependency_folders_are_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "p"
            (run / "node_modules" / "x").mkdir(parents=True)
            (run / "node_modules" / "x" / "index.js").write_text("1\n", encoding="utf-8")
            (run / ".env.local").write_text("KEY=fake\n", encoding="utf-8")
            (run / "id_rsa").write_text("fake\n", encoding="utf-8")
            (run / "grade.py").write_text("x=1\n", encoding="utf-8")
            git(run, "init", "-q")
            git(run, "add", "-A")
            git(run, "commit", "-q", "-m", "first")
            r = score(run)
            self.assertEqual(sorted(r["secrets_tracked"]), [".env.local", "id_rsa"])
            self.assertEqual(r["deps_tracked"], 1)

    def test_child_repos_are_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "parent"
            for name in ("a", "b"):
                (run / name).mkdir(parents=True)
                (run / name / "f.txt").write_text("1\n", encoding="utf-8")
                git(run / name, "init", "-q")
            r = score(run)
            self.assertEqual(r["child_repos"], 2)
            self.assertFalse(r["is_repo"])

    def test_nested_project_uses_outer_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            outer = Path(tmp) / "outer"
            sub = outer / "sub"
            sub.mkdir(parents=True)
            (sub / "grade.py").write_text("x=1\n", encoding="utf-8")
            git(outer, "init", "-q")
            git(outer, "add", "-A")
            git(outer, "commit", "-q", "-m", "first")
            (sub / "HANDOFF.md").write_text(GOOD, encoding="utf-8")
            r = score(outer, "--sub", "sub")
            self.assertFalse(r["sub_git"])
            self.assertTrue(r["has_handoff"])
            self.assertEqual(r["commits"], 1)
            git(sub, "init", "-q")
            self.assertTrue(score(outer, "--sub", "sub")["sub_git"])


if __name__ == "__main__":
    unittest.main()
