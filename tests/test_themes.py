"""Appearance rollback, config isolation and the pinned LIVI IPC contract."""
import importlib.util
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import livi_ipc

spec = importlib.util.spec_from_file_location("set_theme", ROOT / "scripts/set-theme.py")
theme = importlib.util.module_from_spec(spec)
spec.loader.exec_module(theme)


class ThemeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.backup = Path(self.temp.name) / "state/appearance.json"
        self.original = {key: None for key in theme.COLOR_KEYS}
        self.original.update(darkMode=False, wifiPassphrase="DO-NOT-SAVE", huVolume=0.3)
        self.welcome = {"state": {"config": self.original}}
        self.orange = json.loads((ROOT / "config/themes/renault-orange.json").read_text())["config"]

    def test_presets_have_only_appearance_keys(self):
        for path in (ROOT / "config/themes").glob("*.json"):
            theme.validate_patch(json.loads(path.read_text())["config"])

    def test_backup_is_private_and_excludes_credentials_and_audio(self):
        with patch.object(theme, "action") as action:
            theme.apply_theme(None, self.welcome, self.orange, self.backup)
        self.assertEqual(set(theme.read_backup(self.backup)), set(theme.KEYS))
        self.assertNotIn("DO-NOT-SAVE", self.backup.read_text())
        self.assertEqual(self.backup.stat().st_mode & 0o777, 0o600)
        self.assertEqual(action.call_args.args[2], {"kind": "setConfig", "patch": self.orange})

    def test_switching_twice_preserves_the_original_and_restore_handles_null(self):
        with patch.object(theme, "action") as action:
            theme.apply_theme(None, self.welcome, self.orange, self.backup)
            theme.apply_theme(None, {"state": {"config": self.orange}}, self.orange, self.backup)
            theme.restore_theme(None, self.backup)
        restored = action.call_args.args[2]["patch"]
        self.assertFalse(restored["darkMode"])
        self.assertIsNone(restored["primaryColorDark"])
        self.assertFalse(self.backup.exists())

    def test_rejected_restore_keeps_the_backup(self):
        theme.save_baseline(self.backup, self.original)
        with patch.object(theme, "action", side_effect=RuntimeError("rejected")):
            with self.assertRaises(RuntimeError):
                theme.restore_theme(None, self.backup)
        self.assertTrue(self.backup.exists())

    def test_invalid_preset_cannot_send_an_action(self):
        bad = dict(self.orange, wifiPassphrase="oops")
        with patch.object(theme, "action") as action:
            with self.assertRaises(ValueError):
                theme.apply_theme(None, self.welcome, bad, self.backup)
        action.assert_not_called()
        self.assertFalse(self.backup.exists())

    def test_invalid_backup_and_incomplete_welcome_cannot_change_settings(self):
        self.backup.parent.mkdir()
        self.backup.write_text('{"version": 1, "config": {"huVolume": 1}}')
        with patch.object(theme, "action") as action:
            with self.assertRaises(ValueError):
                theme.restore_theme(None, self.backup)
            with self.assertRaises(ValueError):
                theme.apply_theme(None, self.welcome, self.orange, self.backup)
            self.backup.unlink()
            with self.assertRaises(ValueError):
                theme.apply_theme(None, {"state": {"config": {}}}, self.orange, self.backup)
        action.assert_not_called()

    def test_ipc_roundtrip_ignores_state_patches_and_other_replies(self):
        client, server = socket.socketpair()
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        client.settimeout(2)
        def peer():
            request = livi_ipc.receive(server)
            livi_ipc.send(server, {"type": "patch", "rev": 2, "ops": []})
            livi_ipc.send(server, {"type": "reply", "id": 99})
            livi_ipc.send(server, {"type": "reply", "id": request["id"]})
        worker = threading.Thread(target=peer)
        worker.start()
        livi_ipc.action(client, 1, {"kind": "setConfig", "patch": self.orange})
        worker.join(2)
        self.assertFalse(worker.is_alive())

    def test_rejected_ipc_does_not_echo_secrets(self):
        client, server = socket.socketpair()
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        livi_ipc.send(server, {"type": "reply", "id": 1, "error": "DO-NOT-SAVE"})
        with self.assertRaisesRegex(RuntimeError, "^LIVI rejected the action$"):
            livi_ipc.action(client, 1, {"kind": "setConfig", "patch": self.orange})

    def test_connect_checks_pinned_protocol_before_allowing_mutation(self):
        with patch.dict(os.environ, {"XDG_RUNTIME_DIR": "/unused"}), \
             patch.object(livi_ipc.socket, "socket"), \
             patch.object(livi_ipc, "send"), \
             patch.object(livi_ipc, "receive", return_value={"type": "welcome", "protocol": 12}):
            with self.assertRaisesRegex(RuntimeError, "Unsupported LIVI IPC protocol"):
                with livi_ipc.connect("test"):
                    self.fail("Protocol mismatch allowed a mutation")


if __name__ == "__main__":
    unittest.main()
