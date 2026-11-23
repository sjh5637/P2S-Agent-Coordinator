import unittest

from handoff_file import parse, protected_paths, problems

GOOD = """mode: work
done: grade.py 평균·등급, 버전 2.3.0
todo: report.py class_report(students) | 이름 가나다순 | {"가":[80,90]} -> ["가: 85.0 (B)"]
scope: report.py test_report.py
protect: grade.py | 사용자가 직접 고침 | 11-22
protect: rules\\r02.py rules/r04.py | 11-22
stale: README.md test_grade.py
ask: 버전을 올릴지
"""


class HandoffFileTest(unittest.TestCase):
    def test_parse_groups_lines_by_kind(self):
        p = parse(GOOD)
        self.assertEqual(p["mode"], ["work"])
        self.assertEqual(len(p["protect"]), 2)
        self.assertEqual(p["other"], [])

    def test_protected_paths_normalizes_and_splits(self):
        self.assertEqual(protected_paths(parse(GOOD)), {"grade.py", "rules/r02.py", "rules/r04.py"})

    def test_good_file_has_no_problems(self):
        self.assertEqual(problems(GOOD), [])

    def test_unknown_line_is_a_problem(self):
        self.assertIn("알 수 없는 줄", " ".join(problems(GOOD + "\n## 2026-11-22 작업 일지\n")))

    def test_protect_without_date_is_a_problem(self):
        self.assertIn("날짜", " ".join(problems("mode: work\nprotect: grade.py | 사용자 수정\n")))

    def test_too_long_is_a_problem(self):
        self.assertIn("60줄", " ".join(problems("mode: work\n" + "done: x\n" * 61)))
        self.assertIn("4096", " ".join(problems("mode: work\ndone: " + "가" * 2000 + "\n")))

    def test_protect_without_path_is_a_problem(self):
        self.assertIn("경로", " ".join(problems("mode: work\nprotect: | 사용자 수정 | 11-22\n")))

    def test_impossible_date_is_a_problem(self):
        self.assertIn("날짜", " ".join(problems("mode: work\nprotect: grade.py | 99-99\n")))
        self.assertIn("날짜", " ".join(problems("mode: work\nprotect: grade.py | 02-31\n")))
        self.assertEqual(problems("mode: work\nprotect: grade.py | 02-29\n"), [])

    def test_more_than_five_done_lines_is_a_problem(self):
        self.assertEqual(problems("mode: work\n" + "done: x\n" * 5), [])
        self.assertIn("done", " ".join(problems("mode: work\n" + "done: x\n" * 6)))

    def test_mode_must_be_work_or_review(self):
        self.assertIn("mode", " ".join(problems("mode: fix\n")))
        self.assertIn("mode", " ".join(problems("done: x\n")))

    def test_empty_todo_is_a_problem(self):
        # 나눠 맡기기 시험(experiments/multi): 받는 쪽이 일을 다 하고 "todo: (없음)" 을 남겨 할 일 하나로 읽혔다
        for empty in ("", "(없음)", "없음", "-", "없음 | 다 끝남"):
            self.assertIn("todo", " ".join(problems("mode: work\ntodo: %s\n" % empty)), empty)
        self.assertEqual(problems("mode: work\ntodo: 기록 | 없는 칸은 비운다\n"), [])


if __name__ == "__main__":
    unittest.main()
