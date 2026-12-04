from __future__ import annotations

import unittest

from eve_sequencer.wall import compute_grid


class GridTests(unittest.TestCase):
    def test_six_is_two_by_three(self):
        cols, rows, cells = compute_grid(6, 3840, 2160, 8)
        self.assertEqual((cols, rows), (2, 3))
        self.assertEqual(len(cells), 6)
        self.assertEqual(cells[0][0], 8)
        self.assertLessEqual(cells[-1][2], 3840)
        self.assertLessEqual(cells[-1][3], 2160)

    def test_nine_is_three_by_three(self):
        cols, rows, cells = compute_grid(9, 4096, 2160, 8)
        self.assertEqual((cols, rows), (3, 3))
        self.assertEqual(len(cells), 9)

    def test_ten_is_three_by_four(self):
        cols, rows, _cells = compute_grid(10, 4096, 2160, 8)
        self.assertEqual((cols, rows), (3, 4))

    def test_twelve_is_three_by_four(self):
        cols, rows, _cells = compute_grid(12, 4096, 2160, 8)
        self.assertEqual((cols, rows), (3, 4))

    def test_empty(self):
        self.assertEqual(compute_grid(0, 100, 100, 8), (0, 0, []))


if __name__ == "__main__":
    unittest.main()
