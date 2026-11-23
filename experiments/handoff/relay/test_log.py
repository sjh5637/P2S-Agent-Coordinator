"""p2s-snap.sh 의 지난 기록(note, log, 옮기기): experiments/records."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "skill" / "p2s-coordinator" / "p2s-snap.sh"
KEEP = ("CLAUDE_CODE_SESSION_ID", "OPENCODE_SESSION_ID", "CODEX_THREAD_ID")


def git(cwd, *args, env=None):
    e = {k: v for k, v in os.environ.items() if k not in KEEP}
    e.update(env or {})
    p = subprocess.run(["git", "-c", "user.name=p2s", "-c", "user.email=p2s@local", *args], cwd=cwd, env=e,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.stdout + p.stderr


class LogTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="p2s log "))
        self.repo = self.root / "내 앱"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "a.txt").write_bytes(b"one\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        git(self.repo, "-c", f"alias.s=!sh '{SCRIPT.as_posix()}'", "s", "setup")
        self.log = self.repo / ".p2s" / "log.md"

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def p2s(self, *a, **k):
        return git(k.pop("cwd", self.repo), "p2s", *a, **k)

    def handoff(self, *done, nl="\n", rest=("todo: 다음 일", "scope: a.txt")):
        lines = ["mode: work", *(f"done: {d}" for d in done), *rest]
        (self.repo / "HANDOFF.md").write_bytes((nl.join(lines) + nl).encode("utf-8"))

    def text(self):
        return self.log.read_text(encoding="utf-8") if self.log.exists() else ""

    def dones(self):
        return [x[6:] for x in (self.repo / "HANDOFF.md").read_text(encoding="utf-8").splitlines() if x.startswith("done: ")]

    def fill(self, n=25):
        self.log.parent.mkdir(exist_ok=True)
        self.log.write_bytes("".join(f"- 2026-01-01 채움 {i}: 그냥 둠\n" for i in range(n)).encode("utf-8"))

    def test_small_log_shows_every_decision(self):
        # 여섯 세션 시험(git-2): 함수 이름으로만 찾아 '종이 이름 가림'을 놓쳤다. 적을 때는 다 보여 준다
        self.p2s("note", "표시: 종이로 나가는 것은 이름을 가린다")
        self.handoff(*[f"일 {i}" for i in range(1, 9)])
        self.p2s("record")
        out = self.p2s("log", "poster", "wall_list")
        self.assertIn("이름을 가린다", out)
        self.assertNotIn("일 1", out)

    def test_note_then_log_finds_it(self):
        self.fill()
        self.p2s("note", "CSV 내보내기: 쉼표 구분")
        self.p2s("note", "CSV 내보내기: 세미콜론 구분. 까닭: 학교 프로그램이 쉼표를 못 읽음")
        self.p2s("note", "버튼: 초록")
        out = self.p2s("log", "export", "csv")
        self.assertLess(out.index("쉼표 구분"), out.index("세미콜론"))
        self.assertNotIn("초록", out.split("기록에 있는 주제")[0])
        self.assertIn("기록에 있는 주제: ", out)
        self.assertIn("버튼", out)

    def test_log_without_match_still_shows_topics(self):
        self.fill()
        self.p2s("note", "출력물의 이름 표기: 첫 글자만 남김")
        out = self.p2s("log", "zzz")
        self.assertIn("맞는 기록 없음", out)
        self.assertIn("출력물의 이름 표기", out)

    def test_rare_word_wins_over_common_words(self):
        self.p2s("note", "통과 기준: 평균 점수 65 이상")
        for i in range(30):
            self.p2s("note", f"점수 칸 {i}: 점수를 가운데로")
        out = self.p2s("log", "is_pass", "통과", "점수")
        self.assertIn("65", out)
        self.assertLessEqual(sum(x.startswith("- ") for x in out.splitlines()), 8)

    def test_note_needs_topic_and_refuses_contacts(self):
        self.assertIn("주제", self.p2s("note", "그냥 글"))
        self.assertIn("연락처", self.p2s("note", "문의처: 010-0000-1234 로 함"))
        self.assertIn("연락처", self.p2s("note", "문의처: a.b@example.com 으로 함"))
        self.assertEqual(self.text(), "")

    def test_note_keeps_special_characters_and_one_line(self):
        self.p2s("note", "이름 표기: 100% \\n 은 * 로, $HOME 'a' \"b\"\n둘째 줄")
        self.assertEqual(len(self.text().splitlines()), 1)
        self.assertIn("100% \\n 은 * 로, $HOME 'a' \"b\" 둘째 줄", self.text())

    def test_note_remembers_which_conversation_but_log_hides_it(self):
        self.p2s("note", "색: 초록", env={"CLAUDE_CODE_SESSION_ID": "4c38614c-e37b-4a07"})
        self.assertIn("[claude 4c38614c]", self.text())
        self.assertNotIn("4c38614c", self.p2s("log", "색"))
        self.assertIn("4c38614c", self.p2s("log", "--all"))

    def test_record_moves_old_done_lines(self):
        self.handoff(*[f"일 {i}" for i in range(1, 9)])
        self.p2s("find")
        self.p2s("record")
        self.assertEqual(self.dones(), [f"일 {i}" for i in range(4, 9)])
        for i in (1, 2, 3):
            self.assertIn(f"(한 일) 일 {i}\n", self.text())
        self.assertNotIn("(한 일) 일 4", self.text())

    def test_move_keeps_crlf_and_other_lines(self):
        self.handoff(*[f"일 {i}" for i in range(1, 8)], nl="\r\n", rest=("todo: 다음 일", "protect: a.txt | 지킬 것 | 11-23"))
        self.p2s("record")
        raw = (self.repo / "HANDOFF.md").read_bytes()
        self.assertEqual(raw.count(b"\r\n"), raw.count(b"\n"))
        self.assertIn("protect: a.txt | 지킬 것 | 11-23", raw.decode("utf-8"))
        self.assertNotIn("\r", self.log.read_bytes().decode("utf-8"))

    def test_dropped_or_merged_done_lines_are_kept(self):
        self.handoff("가 만듦", "나 만듦", "다 만듦")
        self.p2s("find")
        self.handoff("가·나 만듦", "다 만듦")  # 에이전트가 묶음
        self.p2s("record")
        self.assertIn("(한 일) 가 만듦", self.text())
        self.assertIn("(한 일) 나 만듦", self.text())
        self.handoff("새로 씀")  # 넘기면서 덮어씀
        self.p2s("clear")
        self.assertIn("(한 일) 다 만듦", self.text())
        n = len(self.text().splitlines())
        self.p2s("find")
        self.p2s("record")
        self.assertEqual(len(self.text().splitlines()), n)

    def test_todo_protect_ask_are_never_moved(self):
        self.handoff("가", rest=tuple(f"todo: 할 일 {i}" for i in range(9)) + tuple(f"ask: 물음 {i}" for i in range(9)))
        before = (self.repo / "HANDOFF.md").read_bytes()
        self.p2s("find")
        self.p2s("record")
        self.assertEqual((self.repo / "HANDOFF.md").read_bytes(), before)

    def test_clear_shows_new_decisions_once(self):
        self.p2s("note", "버튼: 초록")
        out = self.p2s("clear")
        self.assertIn("새로 적은 결정 1개", out)
        self.assertIn("버튼: 초록", out)
        self.assertNotIn("버튼", self.p2s("clear"))

    def test_find_points_to_log_only_when_there_is_one(self):
        self.assertNotIn("git p2s log", self.p2s("find"))
        self.p2s("note", "버튼: 초록")
        self.assertIn("git p2s log", self.p2s("find"))

    def test_topics_come_from_decisions_only(self):
        self.handoff(*[f"일 {i}: 자세히" for i in range(1, 9)])
        self.p2s("record")
        self.log.write_bytes((self.text() + "".join(f"- 2026-01-01 버튼: 초록 {i}\n" for i in range(25))).encode("utf-8"))
        topics = self.p2s("log", "zzz").split("기록에 있는 주제: ")[1].splitlines()[0]
        self.assertEqual(topics, "버튼")

    def test_nothing_is_written_into_git_dir(self):
        # Codex 샌드박스는 .git 쓰기를 막는다(세션 4 이어받기에서 find·record 가 Permission denied)
        def state():
            # git 은 있는 파일 내용의 시각만 새로 찍기도 한다(막혀 있으면 .p2s 에 쓴다). 이름과 내용만 견준다
            return sorted((p.relative_to(self.repo).as_posix(), p.read_bytes()) for p in (self.repo / ".git").rglob("*") if p.is_file())
        before = state()
        self.handoff(*[f"일 {i}" for i in range(1, 9)])
        for a in (("find",), ("note", "버튼: 초록"), ("log", "버튼"), ("record",), ("find",), ("record",), ("clear",)):
            self.p2s(*a)
            (self.repo / "a.txt").write_bytes(a[0].encode() + b"\n")
        self.assertEqual(state(), before)

    def test_works_without_the_alias(self):
        # Codex 가 처음 넘기면 setup 이 .git/config 에 쓰지 못한다. 스킬 폴더의 스크립트로 바로 부를 수 있어야 한다
        git(self.repo, "config", "--unset", "alias.p2s")
        call = ("-c", f"alias.p2s=!sh '{SCRIPT.as_posix()}'", "p2s")
        git(self.repo, *call, "record")
        (self.repo / "a.txt").write_bytes("사용자\n".encode())
        self.assertIn("+사용자", git(self.repo, *call, "find"))

    def test_state_folder_stays_out_of_commits(self):
        self.p2s("record")
        self.assertEqual(git(self.repo, "status", "--short").strip(), "")
        git(self.repo, "add", "-A")
        self.assertEqual(git(self.repo, "diff", "--cached", "--name-only").strip(), "")

    def test_take_brings_decisions_of_a_copy_once(self):
        self.p2s("note", "버튼: 초록")
        copy = self.root / "내 앱-x"
        git(self.repo, "worktree", "add", "-q", "-b", "p2s/x", str(copy), "HEAD")
        self.p2s("note", "글꼴: 맑은 고딕", cwd=copy)
        self.assertIn("초록", self.p2s("log", "버튼", cwd=copy))
        self.assertNotIn("맑은", self.text())
        self.assertIn("1개", self.p2s("take", str(copy)))
        self.p2s("take", str(copy))
        self.assertEqual(self.text().count("맑은"), 1)
        self.assertIn("맑은", self.p2s("clear"))

    def test_big_state_is_trimmed_on_clear_and_still_works(self):
        self.p2s("record")
        for i in range(30):
            (self.repo / "a.txt").write_bytes(f"{i}\n".encode())
            self.p2s("record")
        n = sum(1 for p in (self.repo / ".p2s" / "objects").rglob("*") if p.is_file())
        git(self.repo, "-c", "p2s.maxobjects=10", "p2s", "clear")
        self.assertLess(sum(1 for p in (self.repo / ".p2s" / "objects").rglob("*") if p.is_file()), n)
        self.assertIn("사용자가 고친 것 없음", self.p2s("find"))
        (self.repo / "a.txt").write_bytes("사용자\n".encode())
        self.assertIn("+사용자", self.p2s("find"))

    def test_note_and_log_leave_no_trace(self):
        self.p2s("note", "버튼: 초록")
        self.p2s("log", "버튼")
        self.assertEqual(git(self.repo, "status", "--short").strip(), "")


if __name__ == "__main__":
    unittest.main()
