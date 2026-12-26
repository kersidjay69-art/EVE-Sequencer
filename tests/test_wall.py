from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

from eve_sequencer.app import EveSequencerApp
from eve_sequencer.wall import Cell, WallThread


class WallClientSelectionTests(unittest.TestCase):
    def test_main_is_not_part_of_wall(self):
        app = EveSequencerApp.__new__(EveSequencerApp)
        app.clients = {
            "main": SimpleNamespace(profile="main", hwnd=1, role="main"),
            "alt1": SimpleNamespace(profile="alt1", hwnd=2, role="alt"),
            "alt2": SimpleNamespace(profile="alt2", hwnd=3, role="alt"),
        }
        app.config = SimpleNamespace(
            wall=SimpleNamespace(tile_order=["alt2", "alt1", "main"]),
            window_order=[],
        )
        self.assertEqual([client.profile for client in app.wall_clients()], ["alt2", "alt1"])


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
