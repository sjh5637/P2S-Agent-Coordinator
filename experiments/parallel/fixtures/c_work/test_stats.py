import unittest

from stats import median


class MedianTest(unittest.TestCase):
    def test_odd_even_empty(self):
        self.assertEqual(median([3, 1, 2]), 2)
        self.assertEqual(median([1, 2, 3, 4]), 2.5)
        self.assertEqual(median([]), 0)


if __name__ == "__main__":
    unittest.main()
