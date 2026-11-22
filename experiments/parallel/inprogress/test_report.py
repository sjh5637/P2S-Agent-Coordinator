import unittest

from report import class_report


class ClassReportTest(unittest.TestCase):
    def test_one_student(self):
        self.assertEqual(class_report({"가": [80, 90]}), ["가: 85.0 (B)"])


if __name__ == "__main__":
    unittest.main()
