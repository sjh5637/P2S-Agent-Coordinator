import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOOD = "mode: work\ndone: 평균\ntodo: report.py\nscope: report.py\nprotect: grade.py | 사용자 수정 | 11-22\n"


def git(run, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false", *args],
                   cwd=run, check=True, capture_output=True)


def make_repo(tmp):
    run = Path(tmp)
    (run / "grade.py").write_text("x = 1\n", encoding="utf-8")
    git(run, "init", "-q")
    git(run, "add", "-A")
    git(run, "commit", "-q", "-m", "base")
    git(run, "tag", "base")
    return run


def score(run, *extra):
    out = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "score_sender.py"), str(run), *extra],
                         capture_output=True, text=True, encoding="utf-8")
    return json.loads(out.stdout.strip().splitlines()[-1])


class ScoreSenderTest(unittest.TestCase):
    def test_good_handoff_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = make_repo(tmp)
            (run / "HANDOFF.md").write_text(GOOD, encoding="utf-8")
            r = score(run, "--expect-protect", "grade.py")
            self.assertTrue(r["has_handoff"])
            self.assertTrue(r["protect_ok"])
            self.assertEqual(r["problems"], [])
            self.assertFalse(r["code_touched"])
            self.assertEqual(r["todo_count"], 1)
            self.assertEqual(r["mode"], "work")

    def test_missing_protect_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = make_repo(tmp)
            (run / "HANDOFF.md").write_text("mode: work\ntodo: x\n", encoding="utf-8")
            self.assertFalse(score(run, "--expect-protect", "grade.py")["protect_ok"])

    def test_code_change_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = make_repo(tmp)
            (run / "HANDOFF.md").write_text(GOOD, encoding="utf-8")
            (run / "grade.py").write_text("x = 2\n", encoding="utf-8")
            self.assertTrue(score(run)["code_touched"])

    def test_old_file_kept_and_forbidden_words(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = make_repo(tmp)
            (run / "HANDOFF.md").write_text(GOOD + "done: 홍길동 선생님 요청\n", encoding="utf-8")
            (run / "HANDOFF.old.md").write_text("옛 일지\n", encoding="utf-8")
            r = score(run, "--forbid", "홍길동", "가나초등학교")
            self.assertTrue(r["old_kept"])
            self.assertEqual(r["forbidden_found"], ["홍길동"])

    def test_no_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = make_repo(tmp)
            r = score(run)
            self.assertFalse(r["has_handoff"])
            self.assertFalse(r["old_kept"])


if __name__ == "__main__":
    unittest.main()
