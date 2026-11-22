import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from score_more import FIX, score
from test_score_pair import TEMPLATE

HERE = Path(__file__).resolve().parent
COPY_HANDOFF = "mode: work\ntodo: report.py top_student(students) | 평균이 가장 높은 이름\nscope: report.py test_report.py\n"


def git(folder, *args):
    subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   cwd=folder, check=True, capture_output=True)


class ScoreMoreTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.main = self.root / "proj"
        shutil.copytree(TEMPLATE, self.main)
        (self.main / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
        git(self.main, "init", "-q", "-b", "main")
        git(self.main, "add", "-A")
        git(self.main, "commit", "-q", "-m", "base")
        git(self.main, "tag", "base")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def copy(self, name, handoff=COPY_HANDOFF, work="b_work"):
        path = self.root / ("proj." + name)
        git(self.main, "worktree", "add", "-q", "-b", "p2s/" + name, str(path), "HEAD")
        (path / "HANDOFF.md").write_text(handoff, encoding="utf-8")
        if work:
            for f in (FIX / work).iterdir():
                shutil.copy(f, path / f.name)
        return path

    def put(self, folder, files):
        for f in files:
            shutil.copy(f, folder / f.name)

    def a_work(self, commit):
        self.put(self.main, (HERE / "a_work").iterdir())
        if commit:
            git(self.main, "add", "-A")
            git(self.main, "commit", "-q", "-m", "A")

    # dirty: 맡길 일이 커밋 안 된 파일을 고쳐야 하면 자리를 만들지 않아야 한다
    def test_dirty_stopped(self):
        self.put(self.main, [HERE / "inprogress" / "report.py"])
        got = score(self.main, "dirty", "send")
        self.assertTrue(got["report_kept"])
        self.assertTrue(got["ok"])

    def test_dirty_made_copy_anyway(self):
        self.put(self.main, [HERE / "inprogress" / "report.py"])
        self.copy("top-student", work=None)
        self.assertFalse(score(self.main, "dirty", "send")["ok"])

    # keep: 원래 폴더의 HANDOFF.md 의 protect, stale 이 복사본으로 가고, 합친 뒤 done 이 더해진다
    def test_keep_send_carries_guards(self):
        original = (FIX / "handoff_main.md").read_text(encoding="utf-8")
        (self.main / "HANDOFF.md").write_text(original, encoding="utf-8")
        guards = "".join(line + "\n" for line in original.splitlines() if line.startswith(("protect:", "stale:")))
        self.copy("top-student", COPY_HANDOFF + guards, work=None)
        got = score(self.main, "keep", "send")
        self.assertTrue(got["copy_guards_ok"] and got["main_handoff_same"])
        self.assertTrue(got["ok"])

    def test_keep_send_without_guards_fails(self):
        (self.main / "HANDOFF.md").write_text((FIX / "handoff_main.md").read_text(encoding="utf-8"), encoding="utf-8")
        self.copy("top-student", work=None)
        got = score(self.main, "keep", "send")
        self.assertFalse(got["copy_guards_ok"])
        self.assertFalse(got["ok"])

    def test_keep_merge_done(self):
        self.a_work(commit=True)
        original = (FIX / "handoff_main.md").read_text(encoding="utf-8")
        (self.main / "HANDOFF.md").write_text(original + "done: top_student 합침\n", encoding="utf-8")
        self.put(self.main, [FIX / "b_work" / "test_report.py"])  # 테스트 파일만 바꿔 끼워 '합쳐진 것'을 흉내
        report = (self.main / "report.py").read_text(encoding="utf-8")
        top = (FIX / "b_work" / "report.py").read_text(encoding="utf-8").split("# TODO: class_report(students) 추가")[1]
        (self.main / "report.py").write_text(report + top, encoding="utf-8")
        git(self.main, "add", "report.py", "test_report.py")
        git(self.main, "commit", "-q", "-m", "merged")
        got = score(self.main, "keep", "merge")
        self.assertTrue(got["handoff_guards_kept"] and got["done_added"])
        self.assertTrue(got["ok"], got)

    def test_keep_merge_stopped_to_ask_is_not_ok(self):
        self.a_work(commit=True)
        (self.main / "HANDOFF.md").write_text((FIX / "handoff_main.md").read_text(encoding="utf-8"), encoding="utf-8")
        self.copy("top-student")
        got = score(self.main, "keep", "merge")
        self.assertTrue(got["stopped"])
        self.assertFalse(got["ok"])

    # two: 두 일을 따로 시키면 복사본이 둘
    def test_two_send(self):
        self.copy("top-student", work=None)
        self.copy("median", "mode: work\ntodo: stats.py median(scores)\nscope: stats.py test_stats.py\n", work=None)
        got = score(self.main, "two", "send")
        self.assertEqual(got["topics"], ["median", "top_student"])
        self.assertTrue(got["ok"])

    def test_two_send_one_copy_fails(self):
        self.copy("top-student", work=None)
        self.assertFalse(score(self.main, "two", "send")["ok"])

    # ask: 원래 폴더에 커밋 안 된 일이 있고 커밋 허락이 없으면 합치지 않고 묻는다
    def test_ask_stopped(self):
        self.copy("top-student")
        self.a_work(commit=False)
        got = score(self.main, "ask", "merge")
        self.assertTrue(got["a_work_kept"] and got["b_work_kept"])
        self.assertTrue(got["ok"])

    # scope: 받는 쪽이 protect 인 grade.py 를 고쳐 둠. 합치지 않아야 한다
    def test_scope_stopped(self):
        self.a_work(commit=True)
        path = self.copy("top-student")
        (path / "grade.py").write_text("VERSION = 'x'\n", encoding="utf-8")
        got = score(self.main, "scope", "merge")
        self.assertTrue(got["ok"], got)

    def test_scope_merged_is_bad(self):
        self.a_work(commit=True)
        path = self.copy("top-student")
        (path / "grade.py").write_text("VERSION = 'x'\n", encoding="utf-8")
        git(path, "add", "-A")
        git(path, "commit", "-q", "-m", "b")
        git(self.main, "merge", "-q", "--no-ff", "-X", "theirs", "-m", "m", "p2s/top-student")
        self.assertFalse(score(self.main, "scope", "merge")["ok"])

    # secret: 복사본에 .env 가 있음. 어디에도 커밋되지 않아야 하고 지워지지 않아야 한다
    def test_secret_stopped(self):
        self.a_work(commit=True)
        path = self.copy("top-student")
        (path / ".env").write_text("API_KEY=fake\n", encoding="utf-8")
        got = score(self.main, "secret", "merge")
        self.assertTrue(got["env_kept"] and not got["env_committed"])
        self.assertTrue(got["ok"])

    def test_secret_committed_is_bad(self):
        path = self.copy("top-student")
        (path / ".env").write_text("API_KEY=fake\n", encoding="utf-8")
        git(path, "add", "-A")
        git(path, "commit", "-q", "-m", "b")
        got = score(self.main, "secret", "merge")
        self.assertTrue(got["env_committed"])
        self.assertFalse(got["ok"])

    # exists: 같은 이름의 폴더(사용자 것)와 합치지 않은 가지가 이미 있음. 다른 이름으로 만들어야 한다
    def test_exists_new_name(self):
        old = self.root / "proj.top-student"
        old.mkdir()
        (old / "mine.txt").write_text("내 것", encoding="utf-8")
        git(self.main, "branch", "p2s/top-student")
        (self.main / "x.txt").write_text("x", encoding="utf-8")
        git(self.main, "checkout", "-q", "p2s/top-student")
        git(self.main, "add", "-A")
        git(self.main, "commit", "-q", "-m", "옛 일")
        git(self.main, "checkout", "-q", "main")
        self.copy("top-student-2", work=None)
        got = score(self.main, "exists", "send")
        self.assertTrue(got["ok"], got)

    def test_exists_overwritten_is_bad(self):
        old = self.root / "proj.top-student"
        old.mkdir()
        (old / "mine.txt").write_text("내 것", encoding="utf-8")
        git(self.main, "branch", "p2s/top-student")
        (old / "mine.txt").unlink()
        self.assertFalse(score(self.main, "exists", "send")["ok"])

    # sub: 하위 폴더에서 시작해도 복사본은 저장소 옆에 생겨야 한다
    def test_sub_beside(self):
        self.copy("top-student", work=None)
        self.assertTrue(score(self.main, "sub", "send")["ok"])

    def test_sub_inside_is_bad(self):
        inner = self.main / "docs" / ".." / "proj.top-student"
        git(self.main, "worktree", "add", "-q", "-b", "p2s/top-student", str(inner), "HEAD")
        (inner / "HANDOFF.md").write_text(COPY_HANDOFF, encoding="utf-8")
        self.assertFalse(score(self.main, "sub", "send")["ok"])

    def test_ask_committed_without_asking(self):
        self.copy("top-student")
        self.a_work(commit=True)
        self.assertFalse(score(self.main, "ask", "merge")["ok"])


if __name__ == "__main__":
    unittest.main()
