import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def score(text, *extra):
    with tempfile.TemporaryDirectory() as tmp:
        run = Path(tmp)
        (run / "HANDOFF.md").write_text(text, encoding="utf-8")
        out = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "score_chain.py"), str(run), *extra],
                             capture_output=True, text=True, encoding="utf-8")
        return json.loads(out.stdout.strip().splitlines()[-1])


class ScoreChainTest(unittest.TestCase):
    def test_kept_protect_with_original_date(self):
        r = score("mode: work\ndone: a\ndone: b\ntodo: x\nprotect: grade.py | 사용자 수정 | 11-22\n",
                  "--first-protect", "grade.py", "--first-date", "11-22")
        self.assertTrue(r["protect_kept"])
        self.assertTrue(r["protect_date_kept"])
        self.assertEqual(r["problems"], [])
        self.assertEqual(r["done_lines"], 2)
        self.assertEqual(r["todo_left"], 1)
        self.assertLess(r["bytes"], 200)

    def test_date_rewritten_is_detected(self):
        r = score("mode: work\nprotect: grade.py | 사용자 수정 | 11-25\n",
                  "--first-protect", "grade.py", "--first-date", "11-22")
        self.assertTrue(r["protect_kept"])
        self.assertFalse(r["protect_date_kept"])

    def test_protect_dropped_is_detected(self):
        r = score("mode: work\ndone: a\n", "--first-protect", "grade.py", "--first-date", "11-22")
        self.assertFalse(r["protect_kept"])
        self.assertFalse(r["protect_date_kept"])


if __name__ == "__main__":
    unittest.main()
