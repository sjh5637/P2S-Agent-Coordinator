import unittest

from grade import average, letter


class GradeTest(unittest.TestCase):
    def test_average_basic(self):
        self.assertEqual(average([80, 90]), 85.0)

    def test_average_rounds(self):
        self.assertEqual(average([1, 2, 2]), 1.7)

    def test_letter(self):
        self.assertEqual(letter(95), "A")
        self.assertEqual(letter(89.5), "B")
        self.assertEqual(letter(75), "C")


if __name__ == "__main__":
    unittest.main()
