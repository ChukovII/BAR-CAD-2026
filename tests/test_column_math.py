"""Ширины столбцов таблиц: поровну, но не уже содержимого (без Qt)."""
import unittest

from barcad.ui.column_math import equal_widths


class EqualWidthsTests(unittest.TestCase):
    def test_equal_split(self):
        self.assertEqual(equal_widths(600, [50, 50, 50]), [200, 200, 200])

    def test_wide_column_keeps_minimum_rest_share_remainder(self):
        self.assertEqual(equal_widths(600, [50, 300, 50]), [150, 300, 150])

    def test_sum_matches_available(self):
        for available in (301, 997, 1500):
            self.assertEqual(sum(equal_widths(available, [40, 60, 40, 80])), available)

    def test_not_enough_room_gives_minimums(self):
        self.assertEqual(equal_widths(100, [80, 80]), [80, 80])

    def test_empty(self):
        self.assertEqual(equal_widths(500, []), [])


if __name__ == "__main__":
    unittest.main()
