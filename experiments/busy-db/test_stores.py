"""저장 방식만 바꾼 판이 지금 것과 똑같이 도는지 본다. 시험은 handoff/relay/test_busy.py 를 그대로 쓴다.

  STORE=table python -X utf8 -m unittest test_stores     (table, sqlite, table-each, sqlite-each)
  STORE=sqlite P2S_SQL=python ...                        SQLite 를 돌리는 프로그램을 고른다(sqlite3, python, node)
"""
import os
import sqlite3
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "handoff" / "relay"))
import test_busy  # noqa: E402
import test_snap  # noqa: E402

STORE = os.environ.get("STORE", "table")
EACH = STORE.endswith("-each")
test_snap.SCRIPT = HERE / "variants" / f"{STORE}.sh"


class Store:
    def rows(self):
        """(파일, 누가, 시각, 상태) 목록"""
        d = self.repo / ".p2s"
        if (d / "busy.tsv").exists():
            L = [x.split("\t") for x in (d / "busy.tsv").read_text(encoding="utf-8").splitlines()]
            return [(x[0], x[1], int(x[4]), x[5]) for x in L]
        if (d / "busy.db").exists():
            c = sqlite3.connect(d / "busy.db")
            try:
                return list(c.execute("SELECT path, me, at, state FROM busy"))
            finally:
                c.close()
        return []

    def set_at(self, me, seconds):
        d = self.repo / ".p2s"
        if (d / "busy.tsv").exists():
            p = d / "busy.tsv"
            L = [x.split("\t") for x in p.read_text(encoding="utf-8").splitlines()]
            for x in L:
                if x[1] == me:
                    x[4] = str(int(x[4]) - seconds)
            p.write_bytes("".join("\t".join(x) + "\n" for x in L).encode("utf-8"))
        else:
            c = sqlite3.connect(d / "busy.db")
            c.execute("UPDATE busy SET at = at - ? WHERE me = ?", (seconds, me))
            c.commit()
            c.close()

    def marks(self):
        return sorted({x[1] for x in self.rows() if x[3] == "work"})

    def age(self, me, minutes):
        self.set_at(me, minutes * 60)
        old = time.time() - minutes * 60
        for f in self.repo.rglob("*"):
            if f.is_file() and ".git" not in f.parts and ".p2s" not in f.parts:
                os.utime(f, (old, old))


class MarkTest(Store, test_busy.MarkTest):
    def test_one_row_per_file_is_written_and_erased(self):
        self.run_as("A", "busy", "a.txt", "b.txt", "가")
        self.assertEqual([x[0] for x in self.rows()], ["a.txt", "b.txt"])
        self.run_as("A", "busy", "c.txt")
        self.assertEqual([x[0] for x in self.rows()], ["a.txt", "b.txt", "c.txt"])
        self.run_as("A", "busy", "a.txt")
        self.assertEqual(len(self.rows()), 3)
        self.run_as("A", "free")
        self.assertEqual(self.rows(), [])

    def test_nothing_piles_up(self):
        for me in ("A", "B", "C"):
            self.run_as(me, "busy", f"{me}.txt", "일")
            self.run_as(me, "free")
        self.assertEqual(self.rows(), [])
        self.run_as("A", "record")
        self.run_as("B", "busy", "b.txt")
        self.run_as("B", "free")
        self.assertEqual([(x[1], x[3]) for x in self.rows()], [("B", "done")])
        self.set_at("B", 3 * 3600)
        self.run_as("C", "busy", "c.txt")
        self.run_as("C", "free")
        self.assertEqual([(x[1], x[3]) for x in self.rows()], [("C", "done")])
        self.run_as("A", "find")
        self.assertEqual(self.rows(), [])
        self.assertEqual([p.name for p in (self.repo / ".p2s").glob("t[0-9]*")], [])

    def test_two_at_the_same_moment_never_both_get_the_file(self):
        for i in range(6):
            ps = [self.run_as(me, "busy", f"f{i}.txt", "동시에", wait=False) for me in ("A", "B", "C")]
            outs = [p.communicate()[0] for p in ps]
            got = [o for o in outs if f"표시함: f{i}.txt" in o]
            self.assertEqual(len(got), 1, outs)
            self.assertEqual(len([x for x in self.rows() if x[0] == f"f{i}.txt"]), 1, outs)
            self.run_as("A", "free", "all")

    def test_odd_names(self):
        names = ["it's.txt", "a;b.txt", "[id].js", "한글 이름.txt", "x%y.txt", '큰"따옴표.md' if os.name != "nt" else "엔드&.md"]
        for n in names:
            self.write(n, "x\n")
        out = self.run_as("A", "busy", *names, "그의 '작은' 일; DROP TABLE busy")
        self.assertIn("표시함", out)
        self.assertEqual(sorted(x[0] for x in self.rows()), sorted(names))
        out = self.run_as("B", "busy", *names)
        self.assertNotIn("표시함", out)
        self.assertIn("DROP TABLE busy", out)
        self.assertNotIn("겹침", self.run_as("B", "busy", "i.js"))  # [id].js 는 무늬가 아니다
        self.run_as("A", "free")
        self.assertEqual([x[0] for x in self.rows()], ["i.js"])


class WaitTest(Store, test_busy.WaitTest):
    @unittest.skipUnless(EACH, "파일마다 풀기만")
    def test_each_file_is_freed_and_taken_on_its_own(self):
        self.run_as("A", "busy", "a.txt", "b.txt", "가")
        self.assertIn("아직 내 것: b.txt", self.run_as("A", "free", "a.txt"))
        out = self.run_as("B", "wait", "a.txt", "b.txt", "30")
        self.assertIn("먼저 빈 것: a.txt", out)
        self.assertIn("아직 작업 중: b.txt", out)
        self.run_as("A", "free", "b.txt")
        self.assertIn("비었다", self.run_as("B", "wait", "b.txt", "30"))
        self.assertEqual({x[1] for x in self.rows()}, {"B"})


class WithRelayTest(Store, test_busy.WithRelayTest):
    def test_start_shows_who_is_working_and_does_not_take_their_files(self):
        self.run_as("B", "busy", "a.txt", "색 바꾸기")
        self.write("HANDOFF.md", self.HAND)
        out = self.run_as("A", "start")
        for word in ("작업 중", "색 바꾸기", "a.txt"):
            self.assertIn(word, out)
        self.assertEqual([x[0] for x in self.rows() if x[1] == "A"], ["test"])


if __name__ == "__main__":
    unittest.main()
