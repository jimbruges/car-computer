"""Native LIVI page selection, launcher lifecycle, and real page commands."""
import importlib.util
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import livi_ipc

spec = importlib.util.spec_from_file_location("vehicle_launcher", ROOT / "scripts/vehicle-launcher.py")
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)

spec = importlib.util.spec_from_file_location("configure_vehicle_app", ROOT / "scripts/configure-vehicle-app.py")
configure = importlib.util.module_from_spec(spec)
spec.loader.exec_module(configure)


class NativeEntryTests(unittest.TestCase):
    def test_dashboard_and_other_native_pages_do_not_launch_console(self):
        gate = launcher.PageGate()
        for page in ["/media", "/telemetry", "/settings", "/projection", "/telemetry"]:
            self.assertFalse(gate.observe(1, page))
        self.assertTrue(gate.observe(1, "/camera"))

    def test_saved_camera_is_ignored_then_native_entry_opens_once(self):
        gate = launcher.PageGate()
        self.assertFalse(gate.observe(1, "/camera"))
        self.assertFalse(gate.observe(1, "/camera"))
        self.assertFalse(gate.observe(1, "/media"))
        self.assertTrue(gate.observe(1, "/camera"))
        self.assertFalse(gate.observe(1, "/camera"))
        self.assertFalse(gate.observe(1, "/projection"))
        self.assertTrue(gate.observe(1, "/camera"))

    def test_core_restart_does_not_open_a_stale_camera(self):
        gate = launcher.PageGate()
        gate.observe(1, "/media")
        self.assertFalse(gate.observe(2, "/camera"))
        gate.observe(2, "/settings/general")
        self.assertTrue(gate.observe(2, "/camera"))

    def test_only_supported_bounded_status_can_select_an_app(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "status.json"
            path.write_text(json.dumps({"version": 2, "payload": {"ui": {"path": "/camera"}}}))
            self.assertEqual(launcher.read_ui_path(path), "/camera")
            for bad in [[], {"version": 1}, {"version": 3},
                        {"version": 2, "payload": {"ui": []}},
                        {"version": 2, "payload": {"ui": {"path": "camera"}}},
                        {"version": 2, "payload": {"ui": {"path": ["/camera"]}}}]:
                path.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):
                    launcher.read_ui_path(path)
            path.write_bytes(b" " * 65537)
            with self.assertRaises(ValueError):
                launcher.read_ui_path(path)


class LauncherLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.runtime = Path(self.temp.name)
        self.status_file = self.runtime / "status.json"
        self.monitor = MagicMock()
        self.monitor.status.return_value = (True, 1)
        with patch.object(launcher, "CoreMonitor", return_value=self.monitor):
            self.app = launcher.Launcher(self.runtime / "app", self.runtime, self.status_file)
        self.addCleanup(self.cleanup)
        self.child = MagicMock()
        self.child.poll.return_value = None
        self.process = patch.object(launcher.subprocess, "Popen", return_value=self.child).start()
        self.addCleanup(patch.stopall)
        self.stop = patch.object(launcher, "stop_child").start()
        self.page_command = patch.object(launcher, "open_page").start()
        self.health = patch.object(launcher, "console_ready", return_value=True).start()

    def cleanup(self):
        self.app.core.close()
        self.app.control.close()
        self.app.selector.close()
        self.app.lock.close()

    def page(self, page):
        self.status_file.write_text(json.dumps({"version": 2, "payload": {"ui": {"path": page}}}))
        self.app.tick()

    def test_native_entry_launches_once_and_return_can_reenter(self):
        self.page("/media")
        self.page("/camera")
        self.process.assert_called_once()
        self.page("/camera")
        self.process.assert_called_once()
        window = MagicMock()
        window.poll.return_value = None
        self.process.return_value = window
        self.child.poll.return_value = 0
        self.child.returncode = 0
        self.app.tick()
        self.assertIs(self.app.window, window)
        self.page("/projection")
        window.poll.return_value = 0
        window.returncode = 0
        self.app.tick()
        self.assertIsNone(self.app.window)
        next_start = MagicMock()
        next_start.poll.return_value = None
        self.process.return_value = next_start
        self.page("/media")
        self.page("/camera")
        self.assertEqual(self.process.call_count, 3)

    def test_leaving_page_cancels_a_delayed_start(self):
        self.page("/media")
        self.page("/camera")
        self.page("/settings")
        self.stop.assert_called_with(self.child)
        self.assertIsNone(self.app.starter)
        self.assertIsNone(self.app.window)

    def test_dashboard_retains_its_stock_destination(self):
        self.page("/media")
        self.page("/telemetry")
        self.process.assert_not_called()
        self.page_command.assert_not_called()

    def test_offline_or_corrupt_status_cannot_launch(self):
        self.page("/media")
        self.monitor.status.return_value = (False, 1)
        self.page("/camera")
        self.process.assert_not_called()
        self.monitor.status.return_value = (True, 2)
        self.app.tick()
        self.process.assert_not_called()
        self.page_command.assert_called_once_with("projection")
        self.status_file.write_text("{interrupted")
        self.app.tick()
        self.process.assert_not_called()

    def test_service_restart_leaves_saved_camera_ready_for_a_new_tap(self):
        self.page("/camera")
        self.process.assert_not_called()
        self.page_command.assert_called_once_with("projection")
        self.page("/")
        self.page("/camera")
        self.process.assert_called_once()

    def test_failed_backend_leaves_stock_camera_usable(self):
        self.page("/media")
        self.page("/camera")
        self.child.poll.return_value = 1
        self.child.returncode = 1
        self.app.tick()
        self.assertIsNone(self.app.window)
        self.assertIsNone(self.app.starter)
        self.assertIsNotNone(self.app.error)
        self.page("/camera")
        self.process.assert_called_once()

    def test_endpoint_failure_after_starter_success_keeps_window_closed(self):
        self.page("/media")
        self.page("/camera")
        self.child.poll.return_value = 0
        self.child.returncode = 0
        self.health.return_value = False
        self.app.tick()
        self.assertIsNone(self.app.window)
        self.process.assert_called_once()
        self.page_command.assert_called_once_with("projection")

    def test_a_crashed_window_returns_to_projection_without_relaunch(self):
        self.page("/media")
        self.page("/camera")
        self.child.poll.return_value = 0
        self.child.returncode = 0
        window = MagicMock()
        window.poll.return_value = None
        self.process.return_value = window
        self.app.tick()
        window.poll.return_value = 1
        window.returncode = 1
        with patch.object(launcher, "open_page") as open_page:
            self.app.tick()
        open_page.assert_called_once_with("projection")
        self.app.tick()
        self.assertEqual(self.process.call_count, 2)

    def test_control_socket_is_private_and_accepts_only_named_operations(self):
        self.assertEqual(self.app.control_path.stat().st_mode & 0o777, 0o600)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.connect(str(self.app.control_path))
            client.sendall(b'{"op":"run","command":"anything"}\n')
            self.app.control_request()
            self.assertFalse(json.loads(client.recv(4096))["ok"])
        self.process.assert_not_called()


class PageCommandTests(unittest.TestCase):
    def test_page_open_uses_the_documented_http_command_and_repeats_projection(self):
        with patch.object(livi_ipc, "urlopen") as request:
            livi_ipc.open_page("projection")
            livi_ipc.open_page("projection")
        self.assertEqual(request.call_count, 2)
        for call in request.call_args_list:
            value = call.args[0]
            self.assertEqual(value.full_url, "http://127.0.0.1:4000/telemetry")
            self.assertEqual(value.method, "POST")
            self.assertEqual(json.loads(value.data), {"path": "/projection"})
            self.assertEqual(call.kwargs["timeout"], 2)

    def test_arbitrary_page_commands_are_rejected(self):
        with patch.object(livi_ipc, "urlopen") as request:
            with self.assertRaises(ValueError):
                livi_ipc.open_page("../../shell")
        request.assert_not_called()


class CameraEntryConfigTests(unittest.TestCase):
    def test_available_camera_keeps_its_id_and_reverse_settings(self):
        config = {"camera": {"main": True, "cluster": False, "aux": True},
                  "cameraId": "/dev/video0", "autoSwitchOnReverse": True}
        self.assertEqual(configure.camera_entry_patch(config, [{"id": "/dev/video1"}]), {})

    def test_existing_camera_enables_only_the_main_tab(self):
        config = {"camera": {"main": False, "cluster": True, "aux": False}, "cameraId": ""}
        self.assertEqual(configure.camera_entry_patch(config, [{"id": "/dev/video0"}]),
                         {"camera": {"main": True}, "cameraId": "/dev/video0"})

    def test_no_camera_uses_only_a_tab_marker(self):
        config = {"camera": {"main": True, "cluster": False, "aux": False}, "cameraId": ""}
        self.assertEqual(configure.camera_entry_patch(config, []),
                         {"cameraId": configure.CAMERA_ENTRY_ID})


if __name__ == "__main__":
    unittest.main()
