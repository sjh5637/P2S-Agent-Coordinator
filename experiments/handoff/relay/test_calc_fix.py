"""계산기 실전 시험(experiments/calc-real)에서 찾은 문제 P1~P8 의 스크립트 쪽."""
import os
import subprocess
import unittest
from pathlib import Path

import test_snap
from test_snap import git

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

    def test_user_ignores_double_dash_and_refuses_vague_text(self):
        # relay-only r-21: `git p2s user style.css -- '--accent-2 …'` 가 글을 '--' 로 읽어 제 변경까지 다 사용자 것이 되었다
        self.write("b.txt", "".join(f"--x{i}: {i}\n\n" for i in range(9)))
        self.p2s("find")
        self.p2s("record")
        self.p2s("find")
        self.write("b.txt", "".join(f"--x{i}: {i * 7}px\n\n" for i in range(9)))
        self.p2s("record")
        out = self.p2s("user", "b.txt", "--x")
        self.assertIn("여러 곳", out)
        self.assertIn("사용자가 고친 것 없음", self.p2s("find"))
        self.p2s("record")
        self.p2s("find")
        self.write("b.txt", "".join(f"--x{i}: {i * 7}px\n\n" for i in range(8)) + "--x8: 사용자\n\n")
        self.p2s("record")
        self.assertIn("사용자 것으로 옮김", self.p2s("user", "b.txt", "--", "--x8: 사용자"))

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
