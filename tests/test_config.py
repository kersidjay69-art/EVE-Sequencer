from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from eve_sequencer.config import ClientConfig, Config, Cycle, KeyBinding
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


if __name__ == "__main__":
    unittest.main()
