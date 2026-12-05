"""Local socket boundary between the App Lab UI and the existing OBD owner."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import socketserver
import threading
import time
import secrets

from .diagnostics import scan, clear
from .dtc import describe
from .state import atomic_json
from .projection_navigation import navigation


class ConsoleHost:
    def __init__(self, config_path=None, state_directory=None):
        self.lock = threading.Lock()
        self.latest = None
        self.pending = False
        self.diagnostics = {"status": "idle", "report": None}
        if config_path is not None:
            config = json.loads(Path(config_path).expanduser().read_text())
            state_directory = config.get('state_dir')
        self.report_path = Path(state_directory).expanduser() / 'diagnostics.json' if state_directory else None
        if self.report_path:
            try:
                report = json.loads(self.report_path.read_text())
                if isinstance(report, dict) and isinstance(report.get('codes'), dict) and type(report.get('scanned_at')) in (int,float):
                    self.diagnostics = {'status': 'saved', 'report': report}
            except (OSError, ValueError):
                pass
        self.connection_epoch = 0
        self.clear_confirmation = None
        self.devices = None
        self.performance_until = 0
        if config_path is not None:
            from .device_settings import DeviceSettings
            self.devices = DeviceSettings(config_path)
            self.devices.start()

    def publish(self, snapshot):
        with self.lock:
            identity = snapshot.get('obd_address')
            if snapshot.get('obd_connected') and (not (self.latest or {}).get('obd_connected') or
                                                  identity != (self.latest or {}).get('obd_address')):
                self.connection_epoch = time.time()
                self.clear_confirmation = None
            if not snapshot.get('obd_connected'):
                self.clear_confirmation = None
            self.latest = copy.deepcopy(snapshot)

    def _clear_ready(self):
        """Called with lock, again by the ELM owner immediately before any write."""
        snapshot = self.latest or {}
        elapsed = time.time()-snapshot.get('updated_at', 0)
        report = self.diagnostics.get('report') or {}
        if not snapshot.get('obd_connected') or not 0 <= elapsed <= 5:
            raise ValueError('Connect the vehicle with ignition on before clearing codes')
        if report.get('obd_address') != snapshot.get('obd_address') or report.get('scanned_at', 0) < self.connection_epoch:
            raise ValueError('Read fault codes on this connection before clearing them')
        for field in ('speedKph', 'rpm'):
            age = snapshot.get('field_ages', {}).get(field)
            value = snapshot.get('telemetry', {}).get(field)
            if type(age) not in (int, float) or not 0 <= age+elapsed <= 5 or type(value) not in (int,float) or value != 0:
                raise ValueError('Park with ignition on and engine off; fresh zero speed and RPM are required')

    def perform_scan(self, elm):
        with self.lock:
            if not self.pending:
                return
            operation = self.pending
            self.pending = False
            self.diagnostics['status'] = 'running'
            previous = copy.deepcopy(self.diagnostics)
        result = {**previous, "status": "unavailable"}
        if elm is not None:
            try:
                if operation == 'clear':
                    with self.lock:
                        self._clear_ready()
                    # Fresh adapter queries at execution close the queue-time safety gap.
                    if elm.read(0x0D) != ('speedKph', 0) or elm.read(0x0C) != ('rpm', 0):
                        raise ValueError('Vehicle is moving, engine is running or readings are unavailable; codes were not cleared')
                    if self.report_path and previous.get('report'):
                        atomic_json(self.report_path.with_name('diagnostics-before-clear.json'), previous['report'])
                    result['clear'] = {**clear(elm), 'status': 'acknowledged',
                                       'message': 'ECU acknowledged clearing. Readiness resets; permanent codes may remain.'}
                    with self.lock:
                        self.diagnostics['clear'] = result['clear']
                report = scan(elm)
                report['obd_address'] = (self.latest or {}).get('obd_address')
                if self.report_path:
                    atomic_json(self.report_path, report)
                result.update(status='complete', report=report, error=None)
            except (OSError, ValueError) as error:
                result.update(status='error', error=str(error) if isinstance(error, ValueError) else
                              'Adapter read failed. The previous scan is retained. After a clear request, rescan to check the outcome; it is never retried automatically.')
        with self.lock:
            self.diagnostics = result

    def handle(self, request):
        if not isinstance(request, dict) or "op" not in request or not isinstance(request["op"], str):
            raise ValueError("Invalid host request")
        if self.devices and request["op"] in self.devices.OPERATIONS:
            if set(request) != {"op", "payload"}:
                raise ValueError("Invalid host request")
            return self.devices.action(request["op"], request["payload"])
        if request['op'] == 'code_description':
            if set(request) != {'op','payload'} or not isinstance(request['payload'], dict) or set(request['payload']) != {'code'}:
                raise ValueError('Choose a fault code')
            return describe(request['payload']['code'])
        if request['op'] == 'clear_codes':
            if set(request) != {'op','payload'} or not isinstance(request['payload'], dict) or set(request['payload']) != {'confirmation'}:
                raise ValueError('Confirm clearing codes in Diagnostics')
            with self.lock:
                confirmation, self.clear_confirmation = self.clear_confirmation, None
                supplied = request['payload']['confirmation']
                if not confirmation or not isinstance(supplied, str) or not secrets.compare_digest(supplied, confirmation['token']) or time.monotonic() > confirmation['expires']:
                    raise ValueError('Clear confirmation expired. Review and confirm again')
                self._clear_ready()
                if self.pending or self.diagnostics['status'] in ('requested','running'):
                    raise ValueError('Wait for the current diagnostic operation')
                self.pending = 'clear'
                self.diagnostics.update(status='requested', error=None)
                return copy.deepcopy(self.diagnostics)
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
                    self.diagnostics.update(status='requested', error=None)
                return copy.deepcopy(self.diagnostics)
        if request['op'] == 'clear_prepare':
            with self.lock:
                self._clear_ready()
                if self.pending or self.diagnostics['status'] in ('requested','running'):
                    raise ValueError('Wait for the current diagnostic operation')
                token = secrets.token_urlsafe(24)
                self.clear_confirmation = {'token': token, 'expires': time.monotonic()+30}
                return {'confirmation': token, 'expires_in': 30}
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
            state = welcome.get('state', {})
            config = state.get("config", {})
            return {"available": True, "dark": config.get("darkMode", True),
                    'navigation': navigation(state),
                    'projection_video': (state.get('sessions') or {}).get('video') is True,
                    'projection_ready': (Path(os.environ.get('XDG_RUNTIME_DIR',f'/run/user/{os.getuid()}'))/
                                         'livi/vehicle-projection.sock').is_socket()}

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
