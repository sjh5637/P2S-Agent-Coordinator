"""시작(git p2s start)과 마침(git p2s finish)을 한 번씩으로 묶은 것: experiments/relay-only."""
import unittest

from test_calc_fix import Base, live


HAND = ("mode: work\n"
        "done: 앞일\n"
        "todo: 버튼 | 초록으로\n"
        "todo: 그래프 | 파랑으로\n"
        "todo: 시험\n"
        "scope: a.txt\n"
        "protect: a.txt | 사용자가 둘째 줄을 바꿈 | 11-25\n")


class StartTest(Base):
    def test_shows_handoff_with_numbers_edits_and_decisions_at_once(self):
        self.write("HANDOFF.md", HAND)
        self.p2s("note", "글꼴: 맑은 고딕")
        self.p2s("record")
        self.write("a.txt", "one\n사용자\nthree\n")
        out = self.p2s("start")
        self.assertIn("todo[1]: 버튼", out)
        self.assertIn("todo[3]: 시험", out)
        self.assertIn("protect: a.txt | 사용자가 둘째 줄을 바꿈 | 11-25", out)
        self.assertIn("+사용자", live(out))
        self.assertIn("글꼴: 맑은 고딕", out)
        self.assertEqual(self.read("HANDOFF.md"), HAND)  # 보여 주기만 한다

    def test_counts_as_find(self):
        self.p2s("start")
        self.write("a.txt", "one\nAGENT\nthree\n")
        self.assertNotIn("find 를 하지 않았다", self.p2s("record"))
        self.assertIn("사용자가 고친 것 없음", self.p2s("start"))

    def test_without_handoff_says_so(self):
        self.assertIn("HANDOFF.md 없음", self.p2s("start"))

    def test_many_decisions_show_topics_and_matches_only(self):
        for i in range(30):
            self.p2s("note", f"주제{i}: 정한 것 {i}")
        out = self.p2s("start", "주제7")
        self.assertIn("정한 것 7", out)
        self.assertNotIn("정한 것 21", out)
        self.assertIn("기록에 있는 주제", out)
        out = self.p2s("start")  # 낱말이 없으면 주제만
        self.assertIn("기록에 있는 주제", out)
        self.assertNotIn("정한 것 21", out)

    def test_numbered_todo_copied_into_the_file_is_repaired(self):
        # relay-only ab2: 넘기는 쪽 3/6 이 화면의 todo[1]: 을 HANDOFF.md 에 그대로 적었다
        for cmd in (("clear",), ("start",), ("find",), ("finish", "1", "버튼", "없음")):
            self.write("HANDOFF.md", HAND.replace("todo: ", "todo[1]: ").replace("\n", "\r\n"))
            self.p2s(*cmd)
            raw = (self.repo / "HANDOFF.md").read_bytes()
            self.assertNotIn(b"todo[", raw, cmd)
            self.assertIn("todo: 그래프 | 파랑으로\r\n".encode(), raw, cmd)
            self.assertEqual(raw.count(b"\r\n"), raw.count(b"\n"), cmd)

    def test_old_form_handoff_is_shown_as_it_is(self):
        self.write("HANDOFF.md", "# 옛 일지\n- 어제 한 일\n")
        self.assertIn("# 옛 일지", self.p2s("start"))


class FinishTest(Base):
    def begin(self, text=HAND):
        self.write("HANDOFF.md", text)
        self.p2s("start")

    def test_moves_todo_to_done_writes_check_and_records(self):
        self.begin()
        self.write("a.txt", "one\nAGENT\nthree\n")
        out = self.p2s("finish", "1", "버튼을 초록으로", "화면에서 눌러 보지 않음")
        self.assertEqual(self.read("HANDOFF.md"),
                         "mode: work\ndone: 앞일\ndone: 버튼을 초록으로\ntodo: 그래프 | 파랑으로\ntodo: 시험\nscope: a.txt\n"
                         "protect: a.txt | 사용자가 둘째 줄을 바꿈 | 11-25\ncheck: 화면에서 눌러 보지 않음\n")
        self.assertIn("todo[1]: 그래프", out)
        self.assertIn("기록함", out)
        self.assertIn("AGENT", out)  # record 처럼 바뀐 곳을 보여 준다
        self.assertNotIn("check: 를 적지 않았다", out)
        self.assertIn("사용자가 고친 것 없음", self.p2s("find"))

    def test_several_todos_at_once(self):
        self.begin()
        out = self.p2s("finish", "1,3", "버튼과 시험", "없음")
        t = self.read("HANDOFF.md")
        self.assertEqual([x for x in t.splitlines() if x.startswith("todo")], ["todo: 그래프 | 파랑으로"])
        self.assertIn("check: 없음\n", t)
        self.assertIn("todo[1]: 그래프", out)

    def test_zero_means_no_todo(self):
        # relay-only r-34: 안내문의 '없던 일이면 ->' 를 글자 그대로 -> 로 읽어 8단계를 헛돌았다
        for mark in ("0", "-", "->"):
            self.begin()
            self.p2s("finish", mark, "사용자가 말로 시킨 것", "없음")
            t = self.read("HANDOFF.md")
            self.assertEqual(t.count("todo:"), 3)
            self.assertIn("done: 사용자가 말로 시킨 것\n", t)

    def test_usage_shows_examples_that_can_be_copied(self):
        self.begin()
        out = self.p2s("finish")
        self.assertIn('git p2s finish 1 "', out)
        self.assertIn('git p2s finish 0 "', out)
        self.assertNotIn("->", out)

    def test_check_lines_are_kept_and_none_is_replaced(self):
        self.begin(HAND + "check: 없음\n")
        self.p2s("finish", "1", "버튼", "눌러 보지 않음")
        self.p2s("finish", "1", "그래프", "없음")
        t = self.read("HANDOFF.md")
        self.assertNotIn("check: 없음", t)
        self.assertIn("check: 눌러 보지 않음\n", t)

    def test_all_done(self):
        self.begin()
        out = self.p2s("finish", "1,2,3", "다", "없음")
        self.assertIn("남은 todo 없음", out)

    def test_refuses_what_it_cannot_do(self):
        self.begin()
        before = self.read("HANDOFF.md")
        for a in (("9", "일", "없음"), ("x", "일", "없음"), ("1",), ("1", "일"), ("1", "", "없음"), ()):
            self.assertIn("하지 않음", self.p2s("finish", *a), a)
        self.assertEqual(self.read("HANDOFF.md"), before)
        (self.repo / "HANDOFF.md").unlink()
        self.assertIn("하지 않음", self.p2s("finish", "1", "일", "없음"))

    def test_keeps_crlf_and_special_characters(self):
        self.write("HANDOFF.md", HAND.replace("\n", "\r\n"))
        self.p2s("start")
        self.p2s("finish", "1", r"경로 C:\a\n 와 & 100% 'x' \"y\"", "없음")
        raw = (self.repo / "HANDOFF.md").read_bytes()
        self.assertEqual(raw.count(b"\r\n"), raw.count(b"\n"))
        self.assertIn(r"done: 경로 C:\a\n 와 & 100% 'x'", raw.decode("utf-8"))
        self.assertEqual(raw.count(b"todo:"), 2)

    def test_old_done_lines_move_to_the_log(self):
        self.begin("mode: work\n" + "".join(f"done: 일 {i}\n" for i in range(1, 6)) + "todo: 새 일\nscope: a.txt\n")
        self.p2s("finish", "1", "새 일 끝", "없음")
        t = self.read("HANDOFF.md")
        self.assertEqual(t.count("done:"), 5)
        self.assertIn("done: 새 일 끝", t)
        self.assertIn("(한 일) 일 1", self.p2s("log", "--all"))

    def test_new_lines_in_text_do_not_break_the_file(self):
        self.begin()
        self.p2s("finish", "1", "첫 줄\n둘째 줄", "a\nb")
        lines = self.read("HANDOFF.md").splitlines()
        self.assertIn("done: 첫 줄 둘째 줄", lines)
        self.assertIn("check: a b", lines)

    def test_finishing_todos_one_by_one_keeps_my_work_mine(self):
        self.p2s("record")
        self.begin()
        self.write("a.txt", "one\nAGENT1\nthree\n")
        self.p2s("finish", "1", "버튼", "없음")
        self.write("a.txt", "one\nAGENT1\nAGENT2\n")
        self.assertNotIn("!!", self.p2s("finish", "1", "그래프", "없음"))
        out = self.p2s("find")
        self.assertIn("사용자가 고친 것 없음", out)
        self.assertNotIn("확인 안 된", out)
        self.write("a.txt", "one\nAGENT1\n사용자\n")  # 다음 답에서는 다시 사용자 것
        self.p2s("record")
        self.write("a.txt", "ONE\nAGENT1\n사용자\n")
        self.assertIn("+ONE", live(self.p2s("find")))

    def test_user_edit_during_the_work_is_shown_and_can_be_claimed(self):
        self.p2s("record")
        self.begin()
        self.write("a.txt", "one\n사용자\nthree\nAGENT\n")
        out = self.p2s("finish", "1", "버튼", "없음")
        self.assertIn("git p2s user", out)
        self.assertIn("사용자 것으로 옮김", self.p2s("user", "a.txt", "사용자"))


class AfterCutOffTest(Base):
    def test_unsure_changes_say_keep_and_do_not_dig(self):
        # calc-3d: 끊긴 일을 이어받은 모델이 누가 고쳤는지 알려고 .p2s 속과 스크립트를 뒤졌다
        self.p2s("record")
        self.p2s("start")
        self.write("a.txt", "one\n앞 에이전트\n사용자\n")  # 끊김: record 가 없다
        out = self.p2s("start")
        self.assertIn("확인 안 된 변경", out)
        self.assertIn("되돌리지 않는다", out)
        self.assertIn("더 파 보지 않는다", out)


if __name__ == "__main__":
    unittest.main()
