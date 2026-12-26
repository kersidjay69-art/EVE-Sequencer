from __future__ import annotations

import unittest
from pathlib import Path

from eve_sequencer import win32
from eve_sequencer.config import ClientConfig, Config, Cycle, KeyBinding
from eve_sequencer.sequencer import Sequencer


class SequencerTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.config = Config.default(Path("config.json"))
        self.config.clients["main"] = ClientConfig(role="main", label="Main")
        self.config.cycle = None  # type: ignore[attr-defined]
        self.focus_calls: list[str] = []

        def focus(profile: str) -> bool:
            if profile not in {"a", "b", "main"}:
                return False
            self.focus_calls.append(profile)
            return True

        self.seq = Sequencer(self.config, focus, clock=lambda: self.now)
        self.seq.set_clients({"a": object(), "b": object(), "main": object()})
        self.cycle = Cycle(
            id="test",
            name="Test",
            start_hotkey=KeyBinding(0x78, 0, 0, "F9"),
            windows=["a", "b"],
            triggers=[KeyBinding(0x33, 4, 0, "3")],
            cooldown_ms=250,
            delay_ms=100,
            focus_first_alt=True,
            focus_main=True,
        )

    def trigger(self, profile: str):
        self.seq.on_key(win32.KeyEvent(0x33, 4, 0, False, False), profile)
        self.seq.on_key(win32.KeyEvent(0x33, 4, 0, True, False), profile)

    def test_full_cycle(self):
        self.assertTrue(self.seq.start(self.cycle))
        self.assertEqual(self.focus_calls, ["a"])
        self.assertEqual(self.seq.state, Sequencer.WAITING)
        self.trigger("b")
        self.assertEqual(self.seq.state, Sequencer.WAITING)
        self.trigger("a")
        self.assertEqual(self.seq.state, Sequencer.COOLDOWN)
        self.now = 0.3
        self.seq.tick()
        self.assertEqual(self.focus_calls, ["a", "b"])
        self.trigger("b")
        self.now = 0.6
        self.seq.tick()
        self.assertEqual(self.seq.state, Sequencer.FINISHING)
        self.now = 0.7
        self.seq.tick()
        self.assertEqual(self.focus_calls[-1], "a")
        self.now = 0.8
        self.seq.tick()
        self.assertEqual(self.focus_calls[-1], "main")
        self.now = 1.0
        self.seq.tick()
        self.assertEqual(self.seq.state, Sequencer.IDLE)

    def test_timeout_aborts(self):
        self.assertTrue(self.seq.start(self.cycle))
        self.now = 11.0
        self.seq.tick()
        self.assertEqual(self.seq.state, Sequencer.IDLE)

    def test_stop_key_aborts(self):
        self.assertTrue(self.seq.start(self.cycle))
        self.seq.on_key(win32.KeyEvent(win32.VK_ESCAPE, 1, 0, True, False), "a")
        self.assertEqual(self.seq.state, Sequencer.IDLE)

    def test_injected_key_is_ignored(self):
        self.assertTrue(self.seq.start(self.cycle))
        self.seq.on_key(win32.KeyEvent(0x33, 4, 0, True, True), "a")
        self.assertEqual(self.seq.state, Sequencer.WAITING)

    def test_trigger_requires_foreground(self):
        self.assertTrue(self.seq.start(self.cycle))
        self.seq.on_key(win32.KeyEvent(0x33, 4, 0, False, False), "b")
        self.seq.on_key(win32.KeyEvent(0x33, 4, 0, True, False), "b")
        self.assertEqual(self.seq.state, Sequencer.WAITING)

    def test_key_up_in_next_window_does_not_trigger(self):
        self.assertTrue(self.seq.start(self.cycle))
        # Press in A, but the key-up is observed after focus already moved to B.
        self.seq.on_key(win32.KeyEvent(0x33, 4, 0, False, False), "a")
        self.seq.on_key(win32.KeyEvent(0x33, 4, 0, True, False), "b")
        self.assertEqual(self.seq.state, Sequencer.WAITING)
        self.assertEqual(self.focus_calls, ["a"])
        # The next genuine press in the current window works normally.
        self.trigger("a")
        self.assertEqual(self.seq.state, Sequencer.COOLDOWN)
        self.now = 0.3
        self.seq.tick()
        self.assertEqual(self.focus_calls, ["a", "b"])

    def test_duplicate_cycle_windows_are_deduplicated(self):
        self.cycle.windows = ["a", "a", "b"]
        self.assertTrue(self.seq.start(self.cycle))
        self.assertEqual(self.seq.windows, ["a", "b"])

    def test_offline_cycle_windows_are_skipped(self):
        self.cycle.windows = ["offline#1", "a", "b"]
        self.assertTrue(self.seq.start(self.cycle))
        self.assertEqual(self.seq.windows, ["a", "b"])

    def test_first_alt_skips_main_role(self):
        from types import SimpleNamespace

        self.seq.set_clients({
            "main": SimpleNamespace(role="main"),
            "a": SimpleNamespace(role="alt"),
            "b": SimpleNamespace(role="alt"),
        })
        self.seq.windows = ["main", "a", "b"]
        self.assertEqual(self.seq._first_alt_profile(), "a")

    def test_input_lock_after_cycle_finish(self):
        self.cycle.cooldown_ms = 0
        self.cycle.delay_ms = 0
        self.assertTrue(self.seq.start(self.cycle))
        self.trigger("a")
        self.trigger("b")
        self.seq.tick()
        self.seq.tick()
        self.seq.tick()
        self.assertEqual(self.seq.state, Sequencer.IDLE)
        self.assertTrue(self.seq.input_lock_active)
        key_down = win32.KeyEvent(0x33, 4, 0, False, False)
        key_up = win32.KeyEvent(0x33, 4, 0, True, False)
        self.assertTrue(self.seq.should_suppress(key_down, "main"))
        # System shortcuts must remain usable during the post-cycle lock.
        alt_tab = win32.KeyEvent(0x09, 15, win32.MOD_ALT, False, False)
        self.assertFalse(self.seq.should_suppress(alt_tab, "main"))
        # Release events must never be swallowed, otherwise EVE can keep a key
        # logically held (for example an Approach command bound to A).
        self.assertFalse(self.seq.should_suppress(key_up, "main"))
        mouse_up = win32.MouseEvent(1, True, False, 0)
        self.assertFalse(self.seq.should_suppress_mouse(mouse_up, "main"))
        self.now = 2.1
        self.assertFalse(self.seq.input_lock_active)
        self.assertFalse(self.seq.should_suppress(key_down, "main"))

    def test_any_key_trigger(self):
        self.cycle.triggers = [KeyBinding(0, 0, 0, "Any key", True)]
        self.cycle.cooldown_ms = 0
        self.assertTrue(self.seq.start(self.cycle))
        self.seq.on_key(win32.KeyEvent(0x41, 0, 0, False, False), "a")
        self.seq.on_key(win32.KeyEvent(0x41, 0, 0, True, False), "a")
        self.assertEqual(self.seq.current_profile, "b")

    def test_trigger_releases_after_modifier(self):
        self.cycle.triggers = [KeyBinding(0x33, 4, win32.MOD_CONTROL, "Ctrl+3")]
        self.cycle.cooldown_ms = 0
        self.assertTrue(self.seq.start(self.cycle))
        self.seq.on_key(win32.KeyEvent(0x33, 4, win32.MOD_CONTROL, False, False), "a")
        self.seq.on_key(win32.KeyEvent(0x33, 4, 0, True, False), "a")
        self.assertEqual(self.seq.current_profile, "b")

    def test_manual_input_lock_api(self):
        self.seq.arm_manual_input_lock(100)
        self.assertTrue(self.seq.input_lock_active)
        self.seq.clear_input_lock()
        self.assertFalse(self.seq.input_lock_active)

    def test_excluded_window_is_skipped_from_cycle(self):
        self.assertTrue(self.seq.start(self.cycle, {"a"}))
        self.assertEqual(self.seq.windows, ["a"])

    def test_mouse_trigger(self):
        self.cycle.triggers = [KeyBinding(0, 0, 0, "Any mouse click", False, True, 0)]
        self.cycle.cooldown_ms = 0
        self.assertTrue(self.seq.start(self.cycle))
        self.seq.on_mouse(win32.MouseEvent(1, False, False, 0), "a")
        self.seq.on_mouse(win32.MouseEvent(1, True, False, 0), "a")
        self.assertEqual(self.seq.current_profile, "b")

    def test_mouse_trigger_click_count(self):
        self.cycle.triggers = [KeyBinding(0, 0, 0, "Any mouse click x2", False, True, 0, 2)]
        self.cycle.cooldown_ms = 0
        self.assertTrue(self.seq.start(self.cycle))
        for _ in range(2):
            self.seq.on_mouse(win32.MouseEvent(1, False, False, 0), "a")
            self.seq.on_mouse(win32.MouseEvent(1, True, False, 0), "a")
            if self.seq.current_profile == "b":
                break
        self.assertEqual(self.seq.current_profile, "b")


if __name__ == "__main__":
    unittest.main()
