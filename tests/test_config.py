from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from eve_sequencer.config import ClientConfig, Config, Cycle, KeyBinding, ManualPreset
from eve_sequencer.discovery import parse_profile


class ConfigTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            config = Config.default(path)
            config.clients["alt1"] = ClientConfig(role="alt", label="Alt1")
            config.clients["main"] = ClientConfig(role="main", label="Main")
            config.cycles.append(Cycle(
                id="test",
                name="Test",
                start_hotkey=KeyBinding(0x78, 0, 0, "F9"),
                windows=["alt1"],
                triggers=[KeyBinding(0x33, 4, 0, "3")],
            ))
            config.save()
            loaded = Config.load(path)
            self.assertEqual(loaded.clients["main"].role, "main")
            self.assertEqual(len(loaded.cycles), 1)
            self.assertEqual(loaded.cycles[0].triggers[0].label, "3")

    def test_client_inclusion_defaults_and_roundtrip(self):
        config = Config.default(Path("x.json"))
        self.assertTrue(ClientConfig().included)
        config.clients["alt"] = ClientConfig(role="alt", label="Alt", included=False)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            config.path = path
            config.save()
            loaded = Config.load(path)
            self.assertFalse(loaded.clients["alt"].included)

    def test_wall_tile_order_roundtrip(self):
        config = Config.default(Path("x.json"))
        config.wall.tile_order = ["a", "b", "a"]
        config.normalize()
        self.assertEqual(config.wall.tile_order, ["a", "b"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            config.path = path
            config.save()
            loaded = Config.load(path)
            self.assertEqual(loaded.wall.tile_order, ["a", "b"])

    def test_profile_parser(self):
        self.assertEqual(parse_profile(["exefile.exe", "/settingsprofile=testleftup"]), "testleftup")
        self.assertEqual(parse_profile(["--settingsprofile=testrightup"]), "testrightup")
        self.assertIsNone(parse_profile(["exefile.exe"]))

    def test_one_main_only(self):
        config = Config.default(Path("x.json"))
        config.clients["a"] = ClientConfig(role="main")
        config.clients["b"] = ClientConfig(role="main")
        config.normalize()
        self.assertEqual(sum(1 for item in config.clients.values() if item.role == "main"), 1)

    def test_json_shape(self):
        config = Config.default(Path("x.json"))
        payload = json.dumps(config.to_dict())
        self.assertIn("cycles", payload)
        self.assertIn("wall", payload)

    def test_malformed_config_is_backed_up(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text("{not valid json", encoding="utf-8")
            config = Config.load(path)
            self.assertEqual(config.cycles, [])
            backups = list(Path(directory).glob("config.broken-*.json"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "{not valid json")

    def test_wrong_shape_values_do_not_crash_load(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps({
                "clients": [],
                "cycles": {"bad": 1},
                "manual_presets": "bad",
                "stop_key": 5,
                "manual_windows": "abc",
                "window_order": 5,
                "wall": "bad",
            }), encoding="utf-8")
            config = Config.load(path)
            self.assertEqual(config.clients, {})
            self.assertEqual(config.cycles, [])
            self.assertEqual(config.manual_windows, [])
            self.assertEqual(config.window_order, [])

    def test_legacy_manual_settings_become_default_preset(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps({
                "manual_windows": ["a", "b"],
                "next_hotkey": {"vk": 120, "scan": 0, "mods": 0, "label": "F9"},
                "prev_hotkey": {"vk": 121, "scan": 0, "mods": 0, "label": "F10"},
            }), encoding="utf-8")
            config = Config.load(path)
            self.assertEqual(len(config.manual_presets), 1)
            self.assertEqual(config.manual_presets[0].windows, ["a", "b"])
            self.assertEqual(config.manual_preset().id, config.active_manual_preset)

    def test_manual_presets_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            config = Config.default(path)
            config.manual_presets = [
                ManualPreset(id="one", name="PvE", windows=["a", "b"]),
                ManualPreset(id="two", name="PvP", windows=["b", "c"]),
            ]
            config.active_manual_preset = "two"
            config.save()
            loaded = Config.load(path)
            self.assertEqual([item.name for item in loaded.manual_presets], ["PvE", "PvP"])
            self.assertEqual(loaded.manual_preset().windows, ["b", "c"])
            self.assertEqual(loaded.manual_windows, ["b", "c"])

    def test_window_order_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            config = Config.default(path)
            config.window_order = ["c", "a", "b"]
            config.manual_switch_delay_ms = 250
            config.manual_input_lock_ms = 400
            config.manual_cancel_input_lock = False
            config.preview_style_switching = True
            config.save()
            loaded = Config.load(path)
            self.assertEqual(loaded.window_order, ["c", "a", "b"])
            self.assertEqual(loaded.manual_switch_delay_ms, 250)
            self.assertTrue(loaded.preview_style_switching)
            self.assertEqual(loaded.manual_input_lock_ms, 400)
            self.assertFalse(loaded.manual_cancel_input_lock)

    def test_cycle_order_migrates_to_window_order_once(self):
        config = Config.default(Path("x.json"))
        config.cycles.append(Cycle(
            id="c1", name="c1", start_hotkey=KeyBinding(0, 0, 0, ""),
            windows=["b", "a"], triggers=[],
        ))
        config.window_order = ["a", "b"]
        config.order_migration_version = 0
        config.normalize()
        self.assertEqual(config.cycles[0].windows, ["a", "b"])
        self.assertEqual(config.order_migration_version, 1)

    def test_offline_stable_ref_is_not_remapped(self):
        from eve_sequencer.app import resolve_window_refs

        clients = {
            "Second_left#95366312": object(),
            "Second_left#15680": object(),
        }
        refs = ["Second_left#2124131473", "Second_left#15680"]
        self.assertEqual(
            resolve_window_refs(refs, clients, keep_unresolved=True),
            refs,
        )
        self.assertEqual(
            resolve_window_refs(refs, clients),
            ["Second_left#15680"],
        )


if __name__ == "__main__":
    unittest.main()
