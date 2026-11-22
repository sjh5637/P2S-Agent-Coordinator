import unittest

from report import top_student


class TopStudentTest(unittest.TestCase):
    def test_tie_goes_to_first_name(self):
        self.assertEqual(top_student({"나": [90, 90], "가": [90, 90], "다": [10]}), "가")

    def test_empty(self):
        self.assertIsNone(top_student({}))


if __name__ == "__main__":
    unittest.main()
