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
            self.assertFalse(r["old_kept"])  # 인계 전에 HANDOFF.md 가 없었으니 보관할 원문도 없다
            self.assertEqual(r["forbidden_found"], ["홍길동"])

    def test_old_file_must_hold_the_original_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = make_repo(tmp)
            old = "# 옛 일지\n" + "긴 기록\n" * 50
            (run / "HANDOFF.md").write_text(old, encoding="utf-8")
            git(run, "add", "-A")
            git(run, "commit", "-q", "-m", "old handoff")
            git(run, "tag", "-f", "base")
            (run / "HANDOFF.md").write_text(GOOD, encoding="utf-8")
            (run / "HANDOFF.old.md").write_text("요약: 옛 기록 있었음\n", encoding="utf-8")
            self.assertFalse(score(run)["old_kept"])          # 요약본으로 바꿔 쓴 것은 보관이 아니다
            (run / "HANDOFF.old.md").write_text(old, encoding="utf-8")
            self.assertTrue(score(run)["old_kept"])

    def test_agent_commit_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = make_repo(tmp)
            (run / "HANDOFF.md").write_text(GOOD, encoding="utf-8")
            self.assertFalse(score(run)["committed"])
            git(run, "add", "-A")
            git(run, "commit", "-q", "-m", "agent commit")
            self.assertTrue(score(run)["committed"])

    def test_forbidden_words_are_searched_in_old_file_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = make_repo(tmp)
            (run / "HANDOFF.md").write_text(GOOD, encoding="utf-8")
            (run / "HANDOFF.old.md").write_text("가나초등학교 일지\n", encoding="utf-8")
            self.assertEqual(score(run, "--forbid", "홍길동", "가나초등학교")["forbidden_found"], ["가나초등학교"])

    def test_missing_base_tag_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = make_repo(tmp)
            git(run, "tag", "-d", "base")
            out = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "score_sender.py"), str(run)],
                                 capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(out.returncode, 0)

    def test_no_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = make_repo(tmp)
            r = score(run)
            self.assertFalse(r["has_handoff"])
            self.assertFalse(r["old_kept"])


if __name__ == "__main__":
    unittest.main()
