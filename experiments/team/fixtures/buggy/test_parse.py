import unittest

from parse import parse_scores


class ParseTest(unittest.TestCase):
    def test_example(self):
        text = "가, 80, 90\n\n# 메모\n 나 ,70, 결\n가, 100 # 재시험"
        self.assertEqual(parse_scores(text), {"가": [80, 90, 100], "나": [70, 0]})

    def test_name_spaces(self):
        self.assertEqual(parse_scores(" 김   철수 , 80"), {"김 철수": [80]})

    def test_name_only_and_blank_cells(self):
        self.assertEqual(parse_scores("다\n가, 80,, 90,"), {"다": [], "가": [80, 90]})

    def test_bad_scores(self):
        for cell in ("101", "-1", "85.5", "8a"):
            with self.assertRaises(ValueError):
                parse_scores("가, " + cell)

    def test_no_name(self):
        with self.assertRaisesRegex(ValueError, "^1번째 줄: "):
            parse_scores(", 80")


if __name__ == "__main__":
    unittest.main()
