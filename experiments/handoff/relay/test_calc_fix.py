"""계산기 실전 시험(experiments/calc-real)에서 찾은 문제 P1~P8 의 스크립트 쪽."""
import os
import subprocess
import unittest
from pathlib import Path

import test_snap
from test_snap import git

APART = Path(__file__).resolve().parents[3] / "skill" / "p2s-coordinator" / "apart.md"
USER = "== 사용자가 고친 것"


def live(out):
    """find 가 '지금 파일에 있는 사용자 수정'으로 보여 준 부분만."""
    return out.split(USER)[1].split("\n==")[0] if USER in out else ""


class Base(unittest.TestCase):
    setUp_repo = test_snap.SnapTest.setUp
    tearDown = test_snap.SnapTest.tearDown
    write = test_snap.SnapTest.write

    def setUp(self):
        self.setUp_repo()

    def p2s(self, *args, repo=None):
        return git(repo or self.repo, "p2s", *args)

    def read(self, name, repo=None):
        return ((repo or self.repo) / name).read_text(encoding="utf-8").replace("\r\n", "\n")

    def add_copy(self, name="x"):
        path = self.root / f"repo-{name}"
        git(self.repo, "worktree", "add", "-q", "-b", f"p2s/{name}", str(path), "HEAD")
        return path

    def merge(self, name="x"):
        return git(self.repo, "merge", "-q", "--no-ff", f"p2s/{name}", "-m", "m")

    def user_edit(self, name, text):
        """답과 답 사이 사용자 수정 하나: 기록 → 수정 → find."""
        self.p2s("record")
        self.write(name, text)
        return self.p2s("find")

    def agent_edit(self, name, text):
        self.write(name, text)
        self.p2s("record")
        return self.p2s("find")


class P2RestoredEdits(Base):
    """이미 되돌린 것을 지금 있는 것처럼 보여 주지 않는다."""

    def test_restored_edit_is_shown_once_as_restored(self):
        self.user_edit("a.txt", "one\nLOG\nthree\n")
        out = self.agent_edit("a.txt", "one\ntwo\nthree\n")
        self.assertIn("되돌려진 것", out)
        self.assertIn("LOG", out)
        self.assertEqual(live(out), "")
        self.p2s("record")
        out = self.p2s("find")
        self.assertIn("사용자가 고친 것 없음", out)
        self.assertNotIn("LOG", out)

    def test_live_edit_next_to_a_restored_one_stays(self):
        self.user_edit("a.txt", "one\nLOG\nTITLE\n")
        out = self.agent_edit("a.txt", "one\ntwo\nTITLE\nfour\n")
        self.assertIn("+TITLE", live(out))
        out = self.user_edit("a.txt", "PINK\ntwo\nthree\nfour\n")
        self.assertIn("+PINK", live(out))

    def test_user_undoing_own_edit_leaves_nothing(self):
        self.user_edit("a.txt", "one\nX1\nthree\n")
        out = self.user_edit("a.txt", "one\ntwo\nthree\n")
        self.assertIn("사용자가 고친 것 없음", out)
        self.assertNotIn("X1", out)

    def test_edit_is_listed_once(self):
        self.user_edit("a.txt", "one\nX1\nthree\n")
        self.p2s("record")
        self.assertEqual(self.p2s("find").count("+X1"), 1)

    def test_edit_changed_again_is_kept_apart(self):
        self.user_edit("a.txt", "one\npink\nthree\n")
        out = self.agent_edit("a.txt", "one\nblue\nthree\n")
        for _ in range(2):
            self.assertIn("또 바뀐 것", out)
            self.assertIn("pink", out)
            self.assertEqual(live(out), "")
            self.p2s("record")
            out = self.p2s("find")

    def test_indent_only_change_is_still_live(self):
        self.user_edit("a.txt", "one\nuser line\nthree\n")
        self.assertIn("+user line", live(self.agent_edit("a.txt", "one\n    user line\nthree\n")))

    def test_deletion_is_live_until_the_line_is_back(self):
        self.assertIn("-two", live(self.user_edit("a.txt", "one\nthree\n")))
        self.assertIn("-two", live(self.agent_edit("a.txt", "one\nthree\nfour\n")))
        out = self.agent_edit("a.txt", "one\ntwo\nthree\nfour\n")
        self.assertIn("되돌려진 것", out)
        self.assertEqual(live(out), "")

    def test_moved_line_is_not_a_restored_one(self):
        out = self.user_edit("a.txt", "two\none\nthree\n")
        self.assertIn(USER, out)
        self.assertNotIn("되돌려진 것", out)

    def test_symbol_only_lines_are_kept(self):
        self.agent_edit("a.txt", "one\n{\n}\ntwo\n}\n")
        self.assertIn("-}", live(self.user_edit("a.txt", "one\n{\n}\ntwo\n")))

    def test_new_deleted_binary_and_korean_names(self):
        self.p2s("record")
        self.write("새 파일.txt", "새 내용\n")
        self.write("그림 하나.png", "\0\1\2")
        out = self.p2s("find")
        self.assertIn("새 파일.txt", out)
        self.assertIn("+새 내용", out)
        self.assertIn("그림 하나.png", out)
        self.p2s("record")
        self.assertIn("그림 하나.png", live(self.p2s("find")))
        (self.repo / "새 파일.txt").unlink()  # 에이전트가 지움
        self.p2s("record")
        out = self.p2s("find")
        self.assertNotIn("+새 내용", live(out))
        self.assertIn("새 내용", out)  # 잃은 것은 알린다
        self.p2s("record")
        (self.repo / "a.txt").unlink()
        self.assertIn("-two", live(self.p2s("find")))

    def test_crlf_files_are_compared_the_same(self):
        git(self.repo, "config", "core.autocrlf", "true")
        self.write("a.txt", "one\r\ntwo\r\nthree\r\n")
        self.p2s("find")
        self.user_edit("a.txt", "one\r\n사용자\r\nthree\r\n")
        self.assertIn("+사용자", live(self.agent_edit("a.txt", "one\r\n사용자\r\nthree\r\nAGENT\r\n")))

    def test_dash_lines_are_not_taken_for_headers(self):
        self.agent_edit("a.txt", "-- note\none\n++ plus\n")
        out = self.user_edit("a.txt", "-- 사용자\none\n++ 사용자2\n")
        self.assertIn("+-- 사용자", live(out))
        self.assertIn("+++ 사용자2", live(out))
        out = self.agent_edit("a.txt", "-- 사용자\none\n++ 사용자2\nmore\n")
        self.assertIn("+-- 사용자", live(out))
        self.assertIn("+++ 사용자2", live(out))


class P4EditsDuringWork(Base):
    """일하는 동안의 사람 수정."""

    def test_record_lists_small_changes_and_user_claims_one(self):
        lines = [f"line {i}\n" for i in range(40)]
        self.write("b.txt", "".join(lines))
        self.p2s("find")
        self.p2s("record")
        self.p2s("find")
        self.write("new.txt", "".join(f"agent {i}\n" for i in range(50)))
        self.write("a.txt", "one\nAGENT\nthree\n")
        self.write("b.txt", "".join(lines[:39]) + "사용자 제목\n")
        out = self.p2s("record")
        self.assertIn("b.txt:40", out)
        self.assertIn("사용자 제목", out)
        self.assertIn("AGENT", out)
        self.assertNotIn("agent 7", out)  # 큰 변경은 늘어놓지 않는다
        self.assertIn("git p2s user", out)
        self.assertIn("사용자 것으로 옮김", self.p2s("user", "b.txt", "사용자 제목"))
        out = self.p2s("find")
        self.assertIn("+사용자 제목", live(out))
        self.assertNotIn("AGENT", out)

    def test_user_without_match_says_so(self):
        self.p2s("find")
        self.write("a.txt", "one\nAGENT\nthree\n")
        self.p2s("record")
        self.assertIn("없음", self.p2s("user", "a.txt", "nothing like this"))
        self.assertIn("사용자가 고친 것 없음", self.p2s("find"))

    def test_user_still_finds_it_after_several_records(self):
        # calc-fix c2: 에이전트가 record 를 여러 번 부른 뒤 user 를 불렀다
        self.p2s("record")
        self.p2s("find")
        self.write("a.txt", "one\n사용자\nthree\n")
        for _ in range(3):
            self.p2s("record")
        self.assertIn("사용자 것으로 옮김", self.p2s("user", "a.txt", "사용자"))
        self.assertIn("+사용자", live(self.p2s("find")))

    def test_user_works_after_record_then_find(self):
        # calc-fix c4: `git p2s record; git p2s find` 를 이어 부른 뒤 user 를 불러 "그런 변경 없음"이 나왔다
        self.p2s("record")
        self.p2s("find")
        self.write("a.txt", "one\n사용자\nAGENT\n")
        self.p2s("record")
        self.p2s("find")
        self.assertIn("사용자 것으로 옮김", self.p2s("user", "a.txt", "사용자"))
        self.write("a.txt", "one\n사용자\nAGENT\nfour\n")
        out = self.p2s("record")
        self.assertIn("four", out)
        self.assertNotIn("+사용자", out)  # 앞 답에서 바뀐 것까지 다시 늘어놓지 않는다
        self.assertIn("+사용자", live(self.p2s("find")))

    def test_user_works_before_record(self):
        self.p2s("record")
        self.p2s("find")
        self.write("a.txt", "one\n사용자\nthree\n")
        self.assertIn("사용자 것으로 옮김", self.p2s("user", "a.txt", "사용자"))
        self.p2s("record")
        self.assertIn("+사용자", live(self.p2s("find")))

    def test_closed_pipe_does_not_lose_the_record(self):
        # calc-fix c1·c2: 에이전트가 `git p2s record | head -5` 처럼 부른다. 출력이 끊겨도 기록은 남아야 한다
        self.p2s("find")
        self.write("a.txt", "one\nAGENT\nthree\n")
        for cmd in ("record", "find"):
            p = subprocess.Popen(["git", "p2s", cmd], cwd=self.repo, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            p.stdout.close()
            p.wait()
        out = self.p2s("find")
        self.assertIn("사용자가 고친 것 없음", out)
        self.assertNotIn("AGENT", out)
        self.write("a.txt", "one\nAGENT2\nthree\n")
        self.assertNotIn("find 를 하지 않았다", self.p2s("record"))

    def test_listing_is_one_line(self):
        # 끝 몇 줄만 봐도(tail) 목록과 할 일이 다 보여야 한다
        self.p2s("find")
        self.write("a.txt", "ONE\ntwo\nTHREE\n")
        self.write("c.txt", "새 파일\n")
        lines = self.p2s("record").strip().splitlines()
        self.assertEqual(len(lines), 2)
        for word in ("ONE", "THREE", "새 파일 c.txt"):
            self.assertIn(word, lines[0])
        self.assertIn("git p2s user", lines[1])

    def test_second_find_does_not_turn_my_work_into_the_users(self):
        # calc-fix c3: 일하는 도중 find 를 한 번 더 불러 제 코드 전부가 '사용자가 고친 것'이 되었다
        self.p2s("record")
        self.p2s("find")
        self.write("a.txt", "AGENT\ntwo\n사용자\n")
        self.write("b.txt", "".join(f"agent {i}\n" for i in range(9)))
        out = self.p2s("find")
        self.assertEqual(live(out), "")
        self.assertIn("확인 안 된 변경", out)
        self.assertIn("git p2s user", out)
        self.assertIn("+사용자", out)
        out = self.p2s("record")  # 그래도 record 는 첫 find 뒤 전부를 보여 준다
        self.assertIn("+사용자", out)
        self.assertIn("사용자 것으로 옮김", self.p2s("user", "a.txt", "사용자"))
        out = self.p2s("find")
        self.assertIn("+사용자", live(out))
        self.assertNotIn("AGENT", live(out))
        self.p2s("clear")
        self.assertNotIn("확인 안 된", self.p2s("find"))

    def test_answer_without_record_still_shows_the_users_edit(self):
        # 고치지 않은 답(설명 등)은 record 를 하지 않는다. 그 뒤의 사용자 수정이 사라지면 안 된다
        self.p2s("record")
        self.p2s("find")
        self.write("a.txt", "one\ntwo\n사용자\n")
        self.assertIn("+사용자", self.p2s("find"))
        self.write("a.txt", "AGENT\ntwo\n사용자\n")
        self.p2s("record")
        self.assertIn("+사용자", self.p2s("find"))

    def test_big_changes_are_named_by_file(self):
        self.p2s("record")
        self.p2s("find")
        self.write("a.txt", "".join(f"x {i}\n" for i in range(30)))
        out = self.p2s("record")
        self.assertIn("a.txt", out)
        self.assertNotIn("x 7", out)

    def test_record_without_changes_stays_quiet(self):
        self.p2s("find")
        self.assertNotIn("git p2s user", self.p2s("record"))


class P3TakeFromCopy(Base):
    """복사본의 보호와 사람 수정을 원래 폴더로."""

    def test_guard_lines_go_into_a_new_handoff(self):
        c = self.add_copy()
        self.write("HANDOFF.md", "mode: work\ndone: 일\nprotect: calc.js | 사용자가 문구를 바꿈 | 11-24\n"
                                 "stale: README.md\nask: 폭\ncheck: 버튼 눌러 보지 않음\n", repo=c)
        out = self.p2s("take", str(c))
        text = self.read("HANDOFF.md")
        self.assertEqual(text, "mode: work\nprotect: calc.js | 사용자가 문구를 바꿈 | 11-24\n"
                               "stale: README.md\nask: 폭\ncheck: 버튼 눌러 보지 않음\n")
        self.assertIn("protect: calc.js", out)
        self.assertIn("check: 버튼", out)
        self.p2s("take", str(c))
        self.assertEqual(self.read("HANDOFF.md"), text)

    def test_existing_handoff_only_grows(self):
        c = self.add_copy()
        self.write("HANDOFF.md", "mode: work\r\ndone: 앞일\r\nprotect: a.txt | 가 | 11-20")  # 끝 줄바꿈 없음
        self.write("HANDOFF.md", "mode: work\nprotect: a.txt | 가 | 11-20\nprotect: b.txt | 나 | 11-24\ncheck: 없음\n", repo=c)
        self.p2s("take", str(c))
        self.assertEqual(self.read("HANDOFF.md"),
                         "mode: work\ndone: 앞일\nprotect: a.txt | 가 | 11-20\nprotect: b.txt | 나 | 11-24\n")

    def test_unfinished_todo_is_not_lost(self):
        # calc-fix c1·c2: 1단계만 하고 합치자 2단계 사양이 복사본과 함께 지워졌다(d2 는 스스로 옮겼다)
        c = self.add_copy()
        self.write("HANDOFF.md", "mode: work\ndone: 1단계\ntodo: 2단계 | 그래프\nscope: graph.js\n", repo=c)
        self.p2s("take", str(c))
        self.assertEqual(self.read("HANDOFF.md"), "mode: work\ntodo: 2단계 | 그래프\nscope: graph.js\n")
        d = self.add_copy("y")
        self.write("HANDOFF.md", "mode: work\ntodo: 글꼴\nscope: font.css\n", repo=d)
        self.p2s("take", str(d))  # 원래 폴더에 scope 가 있으면 그것을 지킨다
        self.assertEqual(self.read("HANDOFF.md"), "mode: work\ntodo: 2단계 | 그래프\nscope: graph.js\ntodo: 글꼴\n")

    def test_nothing_to_move_makes_no_handoff(self):
        c = self.add_copy()
        self.write("HANDOFF.md", "mode: work\ndone: 일\ncheck: 없음\n", repo=c)
        self.p2s("take", str(c))
        self.assertFalse((self.repo / "HANDOFF.md").exists())

    def test_brings_user_edits_and_merged_work_is_not_the_users(self):
        c = self.add_copy()
        self.p2s("find")
        self.p2s("record")
        self.p2s("find", repo=c)
        self.write("work.txt", "에이전트 일\n", repo=c)
        self.p2s("record", repo=c)
        self.write("a.txt", "one\n사용자\nthree\n", repo=c)
        self.p2s("find", repo=c)
        git(c, "add", "-A")
        git(c, "commit", "-q", "-m", "p2s x")
        self.p2s("find")
        self.merge()
        self.p2s("take", str(c))
        out = self.p2s("find")
        self.assertIn("+사용자", live(out))
        self.assertNotIn("에이전트 일", out)

    def test_without_find_the_originals_user_edit_is_still_found(self):
        c = self.add_copy()
        self.p2s("record")
        self.write("work.txt", "에이전트 일\n", repo=c)
        git(c, "add", "-A")
        git(c, "commit", "-q", "-m", "p2s x")
        self.write("a.txt", "one\n원래 폴더 사용자\nthree\n")
        git(self.repo, "commit", "-q", "-a", "-m", "p2s 합치기 전 기록")
        self.merge()
        self.p2s("take", str(c))
        out = self.p2s("find")
        self.assertIn("+원래 폴더 사용자", out)
        self.assertNotIn("에이전트 일", out)

    def test_two_copies_one_after_another(self):
        x, y = self.add_copy("x"), self.add_copy("y")
        self.p2s("record")
        for c, name in ((x, "wx.txt"), (y, "wy.txt")):
            self.p2s("find", repo=c)
            self.write(name, f"일 {name}\n", repo=c)
            self.p2s("record", repo=c)
            git(c, "add", "-A")
            git(c, "commit", "-q", "-m", "w")
        self.p2s("find")
        self.merge("x")
        self.p2s("take", str(x))
        self.merge("y")
        self.p2s("take", str(y))
        self.assertIn("사용자가 고친 것 없음", self.p2s("find"))


class P5SkillInCopy(Base):
    """복사본에도 스킬을 넣는다."""

    def test_setup_brings_every_skill_folder(self):
        for top in (".agents", ".claude"):
            d = self.repo / top / "skills" / "p2s-coordinator"
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text("x\n", encoding="utf-8")
        (self.repo / ".agents" / "skills" / "other").mkdir()
        self.p2s("setup")
        c = self.add_copy()
        out = self.p2s("setup", repo=c)
        for top in (".agents", ".claude"):
            self.assertTrue((c / top / "skills" / "p2s-coordinator" / "SKILL.md").exists(), top)
        self.assertFalse((c / ".agents" / "skills" / "other").exists())
        self.assertIn(".agents/skills/p2s-coordinator", out)
        self.assertEqual(git(c, "status", "--short").strip(), "")
        self.assertIn("사용자가 고친 것 없음", self.p2s("find", repo=c))

    def test_setup_by_skill_path_works_from_inside_the_copy(self):
        d = self.repo / ".agents" / "skills" / "p2s-coordinator"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text("x\n", encoding="utf-8")
        c = self.add_copy()
        script = (self.root / "my skill" / "p2s-snap.sh").as_posix()
        git(self.repo, "-C", str(c), "-c", f"alias.s=!sh '{script}'", "s", "setup")
        self.assertTrue((c / ".agents" / "skills" / "p2s-coordinator" / "SKILL.md").exists())

    def test_setup_follows_a_junction_and_is_repeatable(self):
        real = self.repo / ".agents" / "skills" / "p2s-coordinator"
        real.mkdir(parents=True)
        (real / "SKILL.md").write_text("x\n", encoding="utf-8")
        (self.repo / ".claude" / "skills").mkdir(parents=True)
        link = self.repo / ".claude" / "skills" / "p2s-coordinator"
        if os.name == "nt":
            if subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(real)], capture_output=True).returncode:
                self.skipTest("바로가기를 만들 수 없음")
        else:
            link.symlink_to(real)
        c = self.add_copy()
        self.p2s("setup", repo=c)
        self.p2s("setup", repo=c)
        got = c / ".claude" / "skills" / "p2s-coordinator"
        self.assertEqual((got / "SKILL.md").read_text(encoding="utf-8"), "x\n")
        self.assertFalse((got / "p2s-coordinator").exists())
        (got / "SKILL.md").write_text("복사본\n", encoding="utf-8")
        self.assertEqual((real / "SKILL.md").read_text(encoding="utf-8"), "x\n")  # 바로가기가 아니라 따로 된 복사


class P6StartPromptInCopy(Base):
    """복사본에서 넘길 때 시작 지시문."""

    def test_clear_in_copy_gives_first_line_and_rule_7(self):
        c = self.add_copy()
        out = self.p2s("clear", repo=c)
        self.assertIn(f"{c.resolve().as_posix()} 폴더에서 일해 줘. 그 폴더의 HANDOFF.md 를 읽고 시작한다.", out)
        self.assertIn("7. 이 폴더 밖의 파일은 읽거나 고치지 않는다.", out)
        self.assertNotIn("7. ", self.p2s("clear"))
        git(self.repo, "checkout", "-q", "-b", "p2s/inplace")  # 원래 폴더의 p2s/ 가지는 복사본이 아니다
        self.assertNotIn("7. ", self.p2s("clear"))

    def test_rule_7_and_first_line_match_apart(self):
        text = APART.read_text(encoding="utf-8").splitlines()
        c = self.add_copy()
        out = self.p2s("clear", repo=c).splitlines()
        self.assertIn(next(x for x in text if x.startswith("7. 이 폴더 밖의")), out)
        first = next(x for x in text if x.startswith("<복사본 경로> 폴더에서"))
        self.assertIn(first.replace("<복사본 경로>", c.resolve().as_posix()), out)


class P7TasksAreNotDecisions(Base):
    def test_handover_and_todo_topics_are_refused(self):
        for t in ("2단계 인계: 다음 2단계(꾸미기)는 OpenCode Go 가 이 폴더에서 이어서 할 거야.",
                  "다음 일: 넘겨받는 에이전트가 새로 할 일은 아직 없다",
                  "인계: 다음 에이전트에게 시킬 일은 아직 없음",
                  "할 일: 그래프 만들기", "다음 단계: 그래프"):
            self.assertIn("적지 않음", self.p2s("note", t), t)
        for t in ("평균: 반올림이 아니라 버림. 까닭: 학교 규정", "그래프 배경: 흰색으로 한다",
                  "log: 다음 버전에서도 밑은 10", "다음 달 성적표: 만들지 않기로 함"):
            self.assertIn("적음:", self.p2s("note", t), t)


class P8Commit(Base):
    """커밋 작성자와 비밀 파일."""

    def raw(self, *args, env=None):
        p = subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=dict(os.environ, **(env or {})))
        return p.stdout + p.stderr

    def test_uses_the_configured_author(self):
        git(self.repo, "config", "user.name", "사용자")
        git(self.repo, "config", "user.email", "u@example.invalid")
        self.write("a.txt", "x\n")
        self.write("HANDOFF.md", "mode: work\n")
        self.raw("p2s", "commit", "p2s 합치기 전 기록")
        self.assertEqual(self.raw("log", "-1", "--format=%an|%s").strip(), "사용자|p2s 합치기 전 기록")
        self.assertEqual(self.raw("status", "--short").strip(), "?? HANDOFF.md")
        self.assertIn("커밋할 것 없음", self.raw("p2s", "commit", "또"))

    def test_falls_back_only_without_author(self):
        cfg = self.root / "empty.gitconfig"
        cfg.write_text("[user]\n\tuseConfigOnly = true\n", encoding="utf-8")
        self.write("a.txt", "x\n")
        self.raw("p2s", "commit", "m", env={"GIT_CONFIG_GLOBAL": str(cfg), "GIT_CONFIG_NOSYSTEM": "1"})
        self.assertEqual(self.raw("log", "-1", "--format=%an|%s").strip(), "p2s|m")
        self.assertEqual(self.raw("config", "--local", "user.name").strip(), "")

    def test_stops_on_secret_files(self):
        self.write("a.txt", "x\n")
        for name in (".env.local", "server.pem", "my-credentials.json", "token.json"):
            self.write(name, "s\n")
            out = self.p2s("commit", "m")
            self.assertIn("커밋하지 않음", out, name)
            self.assertIn(name, out)
            self.assertEqual(len(git(self.repo, "log", "--oneline").strip().splitlines()), 1)
            (self.repo / name).unlink()
        self.assertNotIn("커밋하지 않음", self.p2s("commit", "m"))
        self.assertEqual(len(git(self.repo, "log", "--oneline").strip().splitlines()), 2)

    def test_refuses_during_a_conflict_and_without_message(self):
        self.write("a.txt", "x\n")
        self.assertIn("메시지", self.p2s("commit"))
        self.assertEqual(len(git(self.repo, "log", "--oneline").strip().splitlines()), 1)
        c = self.add_copy()
        self.p2s("commit", "m")
        self.write("a.txt", "y\n", repo=c)
        self.p2s("commit", "p2s x", repo=c)
        self.assertIn("CONFLICT", self.merge())
        before = git(self.repo, "log", "--oneline")
        self.assertIn("충돌", self.p2s("commit", "합침"))
        self.assertEqual(git(self.repo, "log", "--oneline"), before)


class P1Unchecked(Base):
    """확인 안 한 것을 적게 한다."""

    def test_record_asks_for_check_when_done_is_added(self):
        self.write("HANDOFF.md", "mode: work\ntodo: 버튼\n")
        self.p2s("find")
        self.assertNotIn("check", self.p2s("record"))
        self.p2s("find")
        self.write("HANDOFF.md", "mode: work\ndone: 버튼\n")
        self.assertIn("check:", self.p2s("record"))
        self.p2s("find")
        self.write("HANDOFF.md", "mode: work\ndone: 버튼\ndone: 그래프\ncheck: 눌러 보지 않음\n")
        self.assertNotIn("check", self.p2s("record"))
        self.p2s("find")
        self.assertNotIn("check", self.p2s("record"))

    def test_record_asks_again_when_check_was_there_before_the_work(self):
        # calc-fix c2: 조정이 일을 시키며 check: 없음 을 미리 적었다. 그것 때문에 묻지 않으면 안 된다
        self.write("HANDOFF.md", "mode: work\ntodo: 버튼\ntodo: 그래프\ncheck: 없음\n")
        self.p2s("find")
        self.write("HANDOFF.md", "mode: work\ndone: 버튼\ntodo: 그래프\ncheck: 없음\n")
        self.assertIn("check:", self.p2s("record"))
        self.p2s("find")
        self.write("HANDOFF.md", "mode: work\ndone: 버튼\ndone: 그래프\ncheck: 그래프를 눌러 보지 않음\n")
        self.assertNotIn("check", self.p2s("record"))

    def test_clear_asks_for_check_when_missing(self):
        self.write("HANDOFF.md", "mode: work\ndone: 버튼\n")
        self.assertIn("check:", self.p2s("clear"))
        self.write("HANDOFF.md", "mode: work\ndone: 버튼\ncheck: 없음\n")
        self.assertNotIn("check", self.p2s("clear"))
        self.write("HANDOFF.md", "mode: work\ntodo: 버튼\n")
        self.assertNotIn("check", self.p2s("clear"))


if __name__ == "__main__":
    unittest.main()
