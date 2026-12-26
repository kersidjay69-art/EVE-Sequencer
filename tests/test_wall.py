from __future__ import annotations

import unittest
from unittest import mock

from eve_sequencer.wall import Cell, WallThread


class WallDragTests(unittest.TestCase):
    def test_wall_drag_requires_two_second_hold(self):
        reorder: list[tuple[str, str]] = []
        clicks: list[str] = []
        wall = WallThread(
            1, 2, True, True,
            on_click=clicks.append,
            on_reorder=lambda source, target: reorder.append((source, target)),
        )
        wall._cells = [
            Cell("a", "A", 1, False, 0, 0, 100, 100),
            Cell("b", "B", 2, False, 100, 0, 200, 100),
        ]
        with mock.patch("eve_sequencer.wall.time.monotonic", return_value=100.0):
            wall._begin_drag(10, 10)
        with mock.patch("eve_sequencer.wall.time.monotonic", return_value=101.0):
            wall._drag_move(120, 10)
        self.assertFalse(wall._dragging)
        with mock.patch("eve_sequencer.wall.time.monotonic", return_value=102.5):
            wall._drag_move(120, 10)
        self.assertTrue(wall._dragging)
        wall._end_drag(120, 10)
        self.assertEqual(reorder, [("a", "b")])
        self.assertEqual(clicks, [])


if __name__ == "__main__":
    unittest.main()
