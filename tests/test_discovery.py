from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from eve_sequencer import win32
from eve_sequencer.config import ClientConfig, Config
from eve_sequencer.discovery import Discovery


class _FakeProcess:
    def __init__(self, pid: int):
        self.pid = pid

    def name(self) -> str:
        return "exefile.exe"

    def cmdline(self):
        return ["exefile.exe", "/settingsprofile=Second_left"]


class DiscoveryTests(unittest.TestCase):
    def test_stable_keys_keep_saved_role_and_label(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Config.default(Path(directory) / "config.json")
            config.clients = {
                "Second_left#111": ClientConfig(role="main", label="MyMain"),
                "Second_left#222": ClientConfig(role="alt", label="Hauler"),
            }
            discovery = Discovery(config)
            windows = {111: 1001, 222: 1002}
            fake_processes = {
                111: _FakeProcess(111),
                222: _FakeProcess(222),
            }

            def process_factory(pid):
                return fake_processes[pid]

            with (
                mock.patch.object(win32, "find_client_windows", return_value=windows),
                mock.patch.object(win32, "get_monitors", return_value=[]),
                mock.patch.object(win32, "get_window_title", return_value="EVE - Test"),
                mock.patch.object(win32, "monitor_for_window", return_value=1),
                mock.patch.object(win32, "is_iconic", return_value=False),
                mock.patch("eve_sequencer.discovery.psutil.Process", side_effect=process_factory),
                mock.patch("eve_sequencer.discovery.parse_launcher_data", return_value=(None, None)),
            ):
                clients = discovery.snapshot()

        self.assertEqual(set(clients), {"Second_left#111", "Second_left#222"})
        self.assertEqual(clients["Second_left#111"].role, "main")
        self.assertEqual(clients["Second_left#111"].label, "MyMain")
        self.assertEqual(clients["Second_left#222"].label, "Hauler")

    def test_single_remaining_client_keeps_stable_key_and_label(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Config.default(Path(directory) / "config.json")
            config.clients = {
                "Second_left#111": ClientConfig(role="main", label="MyMain"),
            }
            discovery = Discovery(config)
            fake = _FakeProcess(111)
            with (
                mock.patch.object(win32, "find_client_windows", return_value={111: 1001}),
                mock.patch.object(win32, "get_monitors", return_value=[]),
                mock.patch.object(win32, "get_window_title", return_value="EVE - Test"),
                mock.patch.object(win32, "monitor_for_window", return_value=1),
                mock.patch.object(win32, "is_iconic", return_value=False),
                mock.patch("eve_sequencer.discovery.psutil.Process", return_value=fake),
                mock.patch("eve_sequencer.discovery.parse_launcher_data", return_value=(None, "111")),
            ):
                clients = discovery.snapshot()
        self.assertEqual(set(clients), {"Second_left#111"})
        self.assertEqual(clients["Second_left#111"].role, "main")
        self.assertEqual(clients["Second_left#111"].label, "MyMain")

    def test_single_client_without_char_id_uses_only_stable_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Config.default(Path(directory) / "config.json")
            config.clients = {
                "Second_left#222": ClientConfig(role="alt", label="Hauler"),
            }
            discovery = Discovery(config)
            fake = _FakeProcess(222)
            with (
                mock.patch.object(win32, "find_client_windows", return_value={222: 1002}),
                mock.patch.object(win32, "get_monitors", return_value=[]),
                mock.patch.object(win32, "get_window_title", return_value="EVE - Test"),
                mock.patch.object(win32, "monitor_for_window", return_value=1),
                mock.patch.object(win32, "is_iconic", return_value=False),
                mock.patch("eve_sequencer.discovery.psutil.Process", return_value=fake),
                mock.patch("eve_sequencer.discovery.parse_launcher_data", return_value=(None, None)),
            ):
                clients = discovery.snapshot()
        self.assertEqual(set(clients), {"Second_left#222"})
        self.assertEqual(clients["Second_left#222"].label, "Hauler")

    def test_legacy_main_is_not_copied_to_every_duplicate(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Config.default(Path(directory) / "config.json")
            config.clients = {"Second_left": ClientConfig(role="main", label="Main")}
            discovery = Discovery(config)
            fakes = {111: _FakeProcess(111), 222: _FakeProcess(222)}
            with (
                mock.patch.object(win32, "find_client_windows", return_value={111: 1001, 222: 1002}),
                mock.patch.object(win32, "get_monitors", return_value=[]),
                mock.patch.object(win32, "get_window_title", return_value="EVE - Test"),
                mock.patch.object(win32, "monitor_for_window", return_value=1),
                mock.patch.object(win32, "is_iconic", return_value=False),
                mock.patch(
                    "eve_sequencer.discovery.psutil.Process",
                    side_effect=lambda pid: fakes[pid],
                ),
                mock.patch("eve_sequencer.discovery.parse_launcher_data", return_value=(None, "1")),
            ):
                clients = discovery.snapshot()
        self.assertEqual(sum(1 for client in clients.values() if client.role == "main"), 0)


if __name__ == "__main__":
    unittest.main()
