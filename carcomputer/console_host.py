"""Local socket boundary between the App Lab UI and the existing OBD owner."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import socketserver
import threading
import time

from .diagnostics import scan


class ConsoleHost:
    def __init__(self, config_path=None):
        self.lock = threading.Lock()
        self.latest = None
        self.pending = False
        self.diagnostics = {"status": "idle", "report": None}
        self.devices = None
        self.performance_until = 0
        if config_path is not None:
            from .device_settings import DeviceSettings
            self.devices = DeviceSettings(config_path)
            self.devices.start()

    def publish(self, snapshot):
        with self.lock:
            self.latest = copy.deepcopy(snapshot)

    def perform_scan(self, elm):
        with self.lock:
            if not self.pending:
                return
            self.pending = False
            self.diagnostics = {"status": "running", "report": None}
        result = {"status": "unavailable", "report": None}
        if elm is not None:
            try:
                result = {"status": "complete", "report": scan(elm)}
            except (OSError, ValueError):
                result = {"status": "error", "report": None}
        with self.lock:
            self.diagnostics = result

    def handle(self, request):
        if not isinstance(request, dict) or "op" not in request or not isinstance(request["op"], str):
            raise ValueError("Invalid host request")
        if self.devices and request["op"] in self.devices.OPERATIONS:
            if set(request) != {"op", "payload"}:
                raise ValueError("Invalid host request")
            return self.devices.action(request["op"], request["payload"])
        if set(request) != {"op"}:
            raise ValueError("Invalid host request")
        if request['op'] == 'performance_poll':
            with self.lock:
                self.performance_until = time.monotonic()+10
            return {'lease_seconds':10}
        if request["op"] == "snapshot":
            with self.lock:
                result = {"snapshot": copy.deepcopy(self.latest), "diagnostics": copy.deepcopy(self.diagnostics)}
            result["settings"] = self.devices.snapshot() if self.devices else {"available": False}
            return result
        if request["op"] == "scan":
            with self.lock:
                if self.diagnostics["status"] not in ("requested", "running"):
                    self.pending = True
                    self.diagnostics = {"status": "requested", "report": None}
                return copy.deepcopy(self.diagnostics)
        if request["op"] in ("projection", "settings", "livi_status"):
            return self.livi(request["op"])
        raise ValueError("Unknown host operation")

    def performance_active(self):
        with self.lock:
            return time.monotonic() < self.performance_until

    @staticmethod
    def livi(operation):
        # Reuse the exact pinned IPC client; don't expose the secret-bearing welcome.
        path = Path(__file__).resolve().parents[1] / "scripts/livi_ipc.py"
        spec = importlib.util.spec_from_file_location("console_livi_ipc", path)
        ipc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ipc)
        with ipc.connect("UNO Q independent console") as (connection, welcome):
            if operation != "livi_status":
                ipc.open_page(operation)
            config = welcome.get("state", {}).get("config", {})
            return {"available": True, "dark": config.get("darkMode", True)}

    def start(self, path):
        path = Path(path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            # Only replace our own socket, never unrelated files.
            import stat
            if not stat.S_ISSOCK(path.stat().st_mode):
                raise ValueError("Host socket path is not a socket")
            path.unlink()
        owner = self
        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                self.request.settimeout(3)
                try:
                    line = self.rfile.readline(8193)
                    if len(line) > 8192 or not line.endswith(b"\n"):
                        raise ValueError("Host request too large")
                    result = {"ok": True, "data": owner.handle(json.loads(line))}
                except ValueError as error:
                    result = {"ok": False, "error": str(error)}
                except (OSError, TypeError, KeyError, RuntimeError):
                    result = {"ok": False, "error": "Host operation unavailable"}
                self.wfile.write((json.dumps(result, allow_nan=False) + "\n").encode())
        class Server(socketserver.ThreadingUnixStreamServer):
            daemon_threads = True
        server = Server(str(path), Handler)
        os.chmod(path, 0o600)
        threading.Thread(target=server.serve_forever, daemon=True, name="console-host").start()
        self.server, self.socket_path = server, path

    def close(self):
        if self.devices:
            self.devices.close()
        if hasattr(self, "server"):
            self.server.shutdown()
            self.server.server_close()
            self.socket_path.unlink(missing_ok=True)
