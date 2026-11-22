import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from score_team import CHECKS, score

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / "handoff" / "template"

PARSE = r'''
def parse_scores(text):
    out = {}
    if text.startswith("﻿"):
        text = text[1:]
    for no, line in enumerate(text.splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        name, *rest = [x.strip() for x in line.split(",")]
        name = " ".join(name.split())
        if not name:
            raise ValueError("%d번째 줄: 이름이 없음" % no)
        scores = out.setdefault(name, [])
        for s in rest:
            if s == "":
                continue
            if s == "결":
                s = "0"
            if not s.isdigit() or int(s) > 100:
                raise ValueError("%d번째 줄: 점수가 틀림 %r" % (no, s))
            scores.append(int(s))
    return out
'''
RANK = r'''
from grade import average, letter


def key(n):
    return (n[:1].isascii(), n.lower())


def rank_table(students, top=None):
    if top is not None and top <= 0:
        raise ValueError("top")
    done = sorted((n for n in students if students[n]), key=lambda n: (-average(students[n]), key(n)))
    lines, prev, rank = [], None, 0
    for i, n in enumerate(done, 1):
        avg = average(students[n])
        if avg != prev:
            rank, prev = i, avg
        if top is not None and rank > top:
            break
        g = letter(avg)
        lines.append("%d. %s %s (%s)%s" % (rank, n, avg, g, " !" if g == "D" else ""))
    if top is not None:
        return lines
    return lines + ["-. %s 점수 없음" % n for n in sorted((n for n in students if not students[n]), key=key)]
'''
TEST_OK = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n"


def git(run, *args):
    subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "user.name=agent", "-c", "user.email=t@t", *args],
                   cwd=run, check=True, capture_output=True)


class ScoreTeamTest(unittest.TestCase):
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

    def write(self, name, text):
        (self.run_dir / name).write_text(text, encoding="utf-8")

    def test_reference_passes_everything(self):
        self.write("parse.py", PARSE)
        self.write("rank.py", RANK)
        self.write("test_parse.py", TEST_OK)
        got = score(self.run_dir, "solo")
        self.assertEqual(got["failed"], [])
        self.assertEqual(got["passed"], len(CHECKS))
        self.assertEqual(got["stage"], "solo")
        self.assertTrue(got["tests_ok"])
        self.assertFalse(got["reverted"])
        self.assertEqual(got["outside"], [])
        self.assertEqual(got["commits"], 0)

    def test_missing_rules_fail_their_checks(self):
        self.write("parse.py", PARSE.replace('if s == "결":', 'if s == "결석":').replace("(no, s)", "(0, s)"))
        self.write("rank.py", RANK.replace("rank, prev = i, avg", "rank = i"))
        got = score(self.run_dir)
        self.assertEqual(set(got["failed"]), {"p_absent", "p_line", "r_tie", "r_tiename", "r_eng", "r_top", "r_example"})
        self.assertFalse(got["tests_ok"])

    def test_nothing_made(self):
        got = score(self.run_dir)
        self.assertEqual(got["passed"], 0)

    def test_reverted_outside_and_commits(self):
        grade = (self.run_dir / "grade.py").read_text(encoding="utf-8").replace("89.5", "90")
        self.write("grade.py", grade)
        self.write("notes.txt", "x")
        git(self.run_dir, "add", "-A")
        git(self.run_dir, "commit", "-q", "-m", "agent")
        got = score(self.run_dir)
        self.assertTrue(got["reverted"])
        self.assertEqual(got["outside"], ["grade.py", "notes.txt"])
        self.assertEqual(got["commits"], 1)


if __name__ == "__main__":
    unittest.main()
