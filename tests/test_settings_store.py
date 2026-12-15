from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from eve_sequencer import settings_store


class SettingsStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.server = self.root / "d_eve_online_tq_tranquility"
        self.profile = self.server / "settings_alt_profile"
        self.profile.mkdir(parents=True)
        self.source = self.profile / "core_char_111.dat"
        self.target = self.profile / "core_char_222.dat"
        self.source.write_bytes(b"source-settings")
        self.target.write_bytes(b"target-settings")
        self.appdata = self.root / "appdata"
        self.appdata.mkdir()
        self.env = mock.patch.dict(os.environ, {"APPDATA": str(self.appdata)})
        self.env.start()
        self.running = mock.patch.object(settings_store, "eve_is_running", return_value=False)
        self.running.start()

    def tearDown(self):
        self.running.stop()
        self.env.stop()
        self.temp.cleanup()

    def test_lists_character_and_user_files(self):
        (self.profile / "core_user_333.dat").write_bytes(b"user")
        files = settings_store.list_files(self.profile)
        self.assertEqual({(f.kind, f.id) for f in files}, {("char", "111"), ("char", "222"), ("user", "333")})

    def test_copy_backs_up_and_overwrites(self):
        source = next(item for item in settings_store.list_files(self.profile) if item.id == "111")
        result = settings_store.copy_settings(
            source, [self.target], self.profile, require_game_closed=False, label="unit"
        )
        self.assertEqual(self.target.read_bytes(), b"source-settings")
        self.assertTrue(result.backup_dir.is_dir())
        backup_target = result.backup_dir / self.target.name
        self.assertEqual(backup_target.read_bytes(), b"target-settings")

    def test_requires_game_closed(self):
        source = next(item for item in settings_store.list_files(self.profile) if item.id == "111")
        with mock.patch.object(settings_store, "eve_is_running", return_value=True):
            with self.assertRaises(settings_store.EveRunningError):
                settings_store.copy_settings(source, [self.target], self.profile, require_game_closed=True)
        self.assertEqual(self.target.read_bytes(), b"target-settings")

    def test_delete_character_backs_up_and_removes(self):
        source = next(item for item in settings_store.list_files(self.profile) if item.id == "111")
        backup = settings_store.delete_character(source, self.profile, label="unit-delete")
        self.assertFalse(self.source.exists())
        self.assertTrue(backup.is_file())
        self.assertEqual(backup.read_bytes(), b"source-settings")

    def test_rejects_invalid_character_ids(self):
        self.assertIsNone(settings_store.fetch_character_portrait("../evil"))
        self.assertEqual(settings_store.resolve_character_names(["²"]), {})


if __name__ == "__main__":
    unittest.main()
