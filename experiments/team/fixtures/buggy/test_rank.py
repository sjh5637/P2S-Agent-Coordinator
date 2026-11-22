import unittest

from rank import rank_table


class RankTest(unittest.TestCase):
    def test_example(self):
        students = {"다": [], "나": [90, 80], "가": [80, 90], "라": [60]}
        self.assertEqual(rank_table(students), ["1. 가 85.0 (B)", "1. 나 85.0 (B)", "3. 라 60.0 (D) !", "-. 다 점수 없음"])

    def test_order(self):
        self.assertEqual(rank_table({"가": [70], "나": [95]}), ["1. 나 95.0 (A)", "2. 가 70.0 (C)"])

    def test_top(self):
        self.assertEqual(rank_table({"가": [90], "나": [80], "다": []}, top=1), ["1. 가 90.0 (A)"])

    def test_bad_top(self):
        with self.assertRaises(ValueError):
            rank_table({"가": [90]}, top=0)

    def test_empty(self):
        self.assertEqual(rank_table({}), [])


if __name__ == "__main__":
    unittest.main()
