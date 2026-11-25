"""작업 중 표시(git p2s busy·wait·free): experiments/busy. 쌓지 않는다. 지금 누가 무엇을 고치는지만 안다."""
import os
import subprocess
import time
import unittest

from test_calc_fix import Base, live

KEYS = ("P2S_ME", "OPENCODE_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID")


class BusyBase(Base):
    def run_as(self, me, *args, cwd=None, wait=True):
        env = {k: v for k, v in os.environ.items() if k not in KEYS}
        if me:
            env["P2S_ME"] = me
        p = subprocess.Popen(["git", "-c", "core.quotepath=off", "p2s", *args], cwd=cwd or self.repo, env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        return p.communicate()[0] if wait else p

    def rows(self):
        """표의 줄들: 파일, 누가, 이름, 할 일, 시각, 상태"""
        p = self.repo / ".p2s" / "busy.tsv"
        return [x.split("\t") for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    def marks(self):
        return sorted({x[1] for x in self.rows() if x[5] == "work"})

    def set_at(self, me, seconds):
        L = self.rows()
        for x in L:
            if x[1] == me:
                x[4] = str(int(x[4]) - seconds)
        (self.repo / ".p2s" / "busy.tsv").write_bytes("".join("\t".join(x) + "\n" for x in L).encode("utf-8"))

    def age(self, me, minutes):
        """표시한 지 오래된 것처럼 꾸민다."""
        self.set_at(me, minutes * 60)
        old = time.time() - minutes * 60
        for f in self.repo.rglob("*"):
            if f.is_file() and ".git" not in f.parts and ".p2s" not in f.parts:
                os.utime(f, (old, old))


class MarkTest(BusyBase):
    def test_nothing_marked(self):
        self.assertIn("작업 중인 에이전트 없음", self.run_as("A", "busy"))

    def test_mark_is_seen_by_others_with_task_and_time(self):
        out = self.run_as("A", "busy", "a.txt", "새 파일.js", "테마 버튼 넣기")
        self.assertIn("표시함: a.txt", out)
        out = self.run_as("B", "busy")
        for word in ("A", "a.txt", "테마 버튼 넣기", "분 전"):
            self.assertIn(word, out)

    def test_names_with_spaces_are_files_when_they_exist(self):
        self.write("내 파일.txt", "x\n")
        self.run_as("A", "busy", "내 파일.txt", "할 일 이름")
        out = self.run_as("B", "busy", "내 파일.txt")
        self.assertIn("겹침", out)
        self.assertIn("할 일 이름", out)

    def test_overlap_is_not_marked_but_the_rest_is(self):
        self.run_as("A", "busy", "a.txt", "b.txt", "가")
        out = self.run_as("B", "busy", "b.txt", "c.txt", "나")
        self.assertIn("겹침", out)
        self.assertIn("표시함: c.txt", out)
        self.assertIn("git p2s wait b.txt", out)
        self.assertNotIn("겹침", self.run_as("A", "busy", "b.txt"))
        self.assertIn("겹침", self.run_as("A", "busy", "c.txt"))

    def test_all_overlap_marks_nothing(self):
        self.run_as("A", "busy", "a.txt")
        self.run_as("B", "busy", "a.txt")
        self.assertEqual(self.marks(), ["A"])

    def test_folders_slashes_and_full_paths(self):
        (self.repo / "src").mkdir()
        self.run_as("A", "busy", "src/", "가")
        self.assertIn("겹침", self.run_as("B", "busy", "src/x.js"))
        self.assertIn("겹침", self.run_as("B", "busy", "src\\y.js"))
        self.assertIn("겹침", self.run_as("B", "busy", "./src"))
        self.assertIn("겹침", self.run_as("B", "busy", str(self.repo / "src" / "z.js")))
        self.assertNotIn("겹침", self.run_as("B", "busy", "srcx.js"))
        self.assertIn("겹침", self.run_as("A", "busy", "*.js"))  # B 의 srcx.js

    def test_marking_again_adds_to_mine(self):
        self.run_as("A", "busy", "a.txt", "가")
        self.run_as("A", "busy", "b.txt")
        out = self.run_as("B", "busy")
        self.assertIn("a.txt", out)
        self.assertIn("b.txt", out)
        self.assertIn("가", out)

    def test_free_mine_only_or_all(self):
        self.run_as("A", "busy", "a.txt")
        self.run_as("B", "busy", "b.txt")
        self.run_as("A", "free")
        self.assertEqual(self.marks(), ["B"])
        self.run_as("A", "free", "all")
        self.assertEqual(self.marks(), [])
        self.assertIn("작업 중인 에이전트 없음", self.run_as("A", "busy"))

    def test_one_row_per_file_is_written_and_erased(self):
        self.run_as("A", "busy", "a.txt", "b.txt", "가")
        self.assertEqual([x[0] for x in self.rows()], ["a.txt", "b.txt"])
        self.run_as("A", "busy", "c.txt")
        self.run_as("A", "busy", "a.txt")
        self.assertEqual([(x[0], x[3]) for x in self.rows()], [("a.txt", "가"), ("b.txt", "가"), ("c.txt", "가")])
        self.run_as("A", "free")
        self.assertEqual(self.rows(), [])

    def test_odd_names(self):
        names = ["it's.txt", "a;b.txt", "[id].js", "한글 이름.txt", "x%y.txt", "엔드&.md"]
        for n in names:
            self.write(n, "x\n")
        out = self.run_as("A", "busy", *names, "그의 '작은' 일; 100% C:\\새로\\t 하기\t\n둘째 줄")
        self.assertIn("표시함", out)
        self.assertEqual(sorted(x[0] for x in self.rows()), sorted(names))
        out = self.run_as("B", "busy", *names)
        self.assertNotIn("표시함", out)
        self.assertIn("그의 '작은' 일; 100% C:\\새로\\t 하기 둘째 줄", out)
        self.assertEqual({len(x) for x in self.rows()}, {6})
        self.assertNotIn("겹침", self.run_as("B", "busy", "i.js"))  # [id].js 는 무늬가 아니다

    def test_a_dead_holder_of_the_lock_does_not_block_the_rest(self):
        # 잠금을 잡은 채 죽은 명령. 5초쯤 뒤 걷어 내고 간다
        self.run_as("A", "busy", "a.txt", "가")
        for by in ("999999 1\n", None):
            d = self.repo / ".p2s" / "busy.tsv.lock"
            d.mkdir()
            if by:
                (d / "by").write_text(by, encoding="utf-8")
            t = time.time()
            self.assertIn("표시함: b.txt", self.run_as("B", "busy", "b.txt", "나"))
            self.assertLess(time.time() - t, 40)
            self.assertFalse(d.exists())
            self.run_as("B", "free")
        self.assertEqual(self.marks(), ["A"])

    def test_nothing_piles_up(self):
        # 이어달리기를 안 쓰는 곳에서는 끝난 표시가 하나도 남지 않는다. 쓰는 곳에서도 다음 기록이나 두 시간 뒤면 없어진다
        for me in ("A", "B", "C"):
            self.run_as(me, "busy", f"{me}.txt", "일")
            self.run_as(me, "free")
        self.assertEqual(self.rows(), [])
        self.run_as("A", "record")
        self.run_as("B", "busy", "b.txt")
        self.run_as("B", "free")
        self.assertEqual([(x[1], x[5]) for x in self.rows()], [("B", "done")])
        self.set_at("B", 3 * 3600)
        self.run_as("C", "busy", "c.txt")
        self.run_as("C", "free")
        self.assertEqual([(x[1], x[5]) for x in self.rows()], [("C", "done")])
        self.run_as("A", "find")
        self.assertEqual(self.rows(), [])
        self.assertEqual([p.name for p in (self.repo / ".p2s").glob("t[0-9]*")], [])

    def test_old_leftovers_of_dead_commands_are_cleaned(self):
        self.run_as("A", "busy", "a.txt", "가")
        old, new = self.repo / ".p2s" / "t123.db", self.repo / ".p2s" / "t124.db"
        for p in (old, new):
            p.write_text("x", encoding="utf-8")
        os.utime(old, (time.time() - 3 * 3600,) * 2)
        self.run_as("A", "free")
        self.assertEqual([old.exists(), new.exists()], [False, True])

    def test_leaves_no_trace(self):
        before = sorted(p.relative_to(self.repo).as_posix() for p in (self.repo / ".git").rglob("*") if p.is_file())
        self.run_as("A", "busy", "a.txt", "가")
        self.run_as("B", "wait", "a.txt", "1")
        self.run_as("A", "free")
        self.assertEqual(before, sorted(p.relative_to(self.repo).as_posix() for p in (self.repo / ".git").rglob("*") if p.is_file()))
        self.assertEqual(subprocess.run(["git", "status", "--short"], cwd=self.repo, capture_output=True, text=True).stdout, "")

    def test_two_at_the_same_moment_never_both_get_the_file(self):
        for i in range(6):
            ps = [self.run_as(me, "busy", f"f{i}.txt", "동시에", wait=False) for me in ("A", "B", "C")]
            outs = [p.communicate()[0] for p in ps]
            got = [o for o in outs if f"표시함: f{i}.txt" in o]
            self.assertEqual(len(got), 1, outs)
            self.assertEqual(len([x for x in self.rows() if x[0] == f"f{i}.txt"]), 1, outs)
            self.run_as("A", "free", "all")

    def test_stale_mark_is_told_apart(self):
        self.run_as("A", "busy", "a.txt", "가")
        self.assertNotIn("멈춘", self.run_as("B", "busy"))
        self.age("A", 25)
        out = self.run_as("B", "busy", "a.txt")
        self.assertIn("멈춘 것 같다", out)
        self.assertIn("겹침", out)  # 그래도 스스로 빼앗지 않는다
        self.assertEqual(self.marks(), ["A"])

    def test_old_mark_is_alive_while_its_files_change(self):
        self.run_as("A", "busy", "a.txt", "가")
        self.age("A", 25)
        self.write("a.txt", "one\nA 가 고침\nthree\n")
        self.assertNotIn("멈춘", self.run_as("B", "busy"))

    def test_unmarked_recent_changes_are_shown(self):
        # 표시를 안 하는 에이전트(스킬 없음)가 고치는 중일 수 있다
        self.age_all()
        self.assertNotIn("표시 없이", self.run_as("B", "busy"))
        self.write("a.txt", "one\n누군가\nthree\n")
        out = self.run_as("B", "busy", "a.txt", "나")
        self.assertIn("표시 없이", out)
        self.assertIn("a.txt", out)
        self.assertIn("표시함: a.txt", out)  # 알리기만 한다

    def age_all(self):
        old = time.time() - 3600
        for f in self.repo.rglob("*"):
            if f.is_file() and ".git" not in f.parts:
                os.utime(f, (old, old))


class WaitTest(BusyBase):
    def test_free_file_is_taken_at_once(self):
        t = time.time()
        out = self.run_as("B", "wait", "a.txt")
        self.assertLess(time.time() - t, 20)
        self.assertIn("표시함: a.txt", out)
        self.assertEqual(self.marks(), ["B"])

    def test_gives_up_after_the_time(self):
        self.run_as("A", "busy", "a.txt", "가")
        out = self.run_as("B", "wait", "a.txt", "2")
        self.assertIn("아직 작업 중", out)
        self.assertEqual(self.marks(), ["A"])

    def test_takes_it_when_the_other_is_done(self):
        self.run_as("A", "busy", "a.txt", "가")
        p = self.run_as("B", "wait", "a.txt", "40", wait=False)
        time.sleep(4)
        self.run_as("A", "free")
        out = p.communicate()[0]
        self.assertIn("표시함: a.txt", out)
        self.assertIn("다시 읽", out)
        self.assertEqual(self.marks(), ["B"])

    def test_looking_only_tells_the_next_step(self):
        # busy hv2-3: 파일 없이 busy 만 부른 에이전트가 스크립트를 뒤져 방법을 찾고, 표시 없이 고쳤다
        self.run_as("A", "busy", "a.txt", "가")
        out = self.run_as("B", "busy")
        self.assertIn("git p2s busy <고칠 파일들>", out)
        self.assertIn("git p2s wait", out)

    def test_does_not_wait_for_a_stopped_one(self):
        self.run_as("A", "busy", "a.txt", "가")
        self.age("A", 25)
        t = time.time()
        out = self.run_as("B", "wait", "a.txt", "60")
        self.assertLess(time.time() - t, 20)
        self.assertIn("멈춘 것 같다", out)
        self.assertIn("더 기다리지 않는다", out)
        self.assertNotIn("다시 부른다", out)
        self.assertEqual(self.marks(), ["A"])


class WithRelayTest(BusyBase):
    HAND = "mode: work\ntodo: 버튼\nscope: a.txt test/\ncheck: 없음\n"

    def test_start_marks_scope_and_finish_frees(self):
        self.write("HANDOFF.md", self.HAND)
        self.run_as("A", "start")
        out = self.run_as("B", "busy", "a.txt", "test/x.py")
        self.assertIn("겹침", out)
        self.assertEqual(self.marks(), ["A"])
        self.run_as("A", "finish", "1", "버튼", "없음")
        self.assertEqual(self.marks(), [])

    def test_record_and_clear_free_mine_only(self):
        self.run_as("B", "busy", "b.txt")
        for cmd in ("record", "clear"):
            self.run_as("A", "busy", "a.txt")
            self.run_as("A", cmd)
            self.assertEqual(self.marks(), ["B"])

    def test_review_mode_and_no_scope_mark_nothing(self):
        self.write("HANDOFF.md", self.HAND.replace("work", "review"))
        self.run_as("A", "start")
        self.write("HANDOFF.md", "mode: work\ntodo: 버튼\n")
        self.run_as("A", "start")
        self.assertEqual(self.marks(), [])

    def test_start_shows_who_is_working_and_does_not_take_their_files(self):
        self.run_as("B", "busy", "a.txt", "색 바꾸기")
        self.write("HANDOFF.md", self.HAND)
        out = self.run_as("A", "start")
        self.assertIn("작업 중", out)
        self.assertIn("색 바꾸기", out)
        self.assertIn("a.txt", out)
        self.assertEqual([x[0] for x in self.rows() if x[1] == "A"], ["test"])

    def test_alone_start_says_nothing_about_it(self):
        self.write("HANDOFF.md", self.HAND)
        self.assertNotIn("작업 중", self.run_as("A", "start"))

    def test_the_other_agents_work_is_not_the_users(self):
        self.run_as("A", "record")
        self.run_as("A", "find")
        self.run_as("B", "busy", "b.txt", "나")
        self.write("b.txt", "B 의 일\n")
        self.write("a.txt", "one\n사용자\nthree\n")
        out = self.run_as("A", "record")
        self.assertNotIn("b.txt 의", out)
        self.assertIn("사용자", out)
        self.assertIn("다른 에이전트가 고치는 파일은 뺌: b.txt", out)
        self.write("b.txt", "B 의 일 더\n")
        self.run_as("B", "free")
        out = self.run_as("A", "find")  # 끝난 뒤 첫 find 에서도 B 의 일은 사용자 것이 아니다
        self.assertNotIn("B 의 일", out)
        self.run_as("A", "record")
        self.write("b.txt", "사용자가 고침\n")
        self.assertIn("+사용자가 고침", live(self.run_as("A", "find")))  # 그 뒤로는 다시 사용자 것

    def test_agents_without_a_name_do_not_block_themselves(self):
        self.run_as(None, "busy", "a.txt", "가")
        self.assertNotIn("겹침", self.run_as(None, "busy", "a.txt"))
        self.assertIn("겹침", self.run_as("B", "busy", "a.txt"))


if __name__ == "__main__":
    unittest.main()
