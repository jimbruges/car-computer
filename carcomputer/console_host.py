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
from .fault_history import FaultHistory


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
        self.fault_history = FaultHistory(self.report_path.with_name('fault-history.json') if self.report_path else None)
        self.clear_confirmation = None
        self.preparing_clear = False
        self.preparation_error = None
        self.pending_engine_off = False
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
                self.preparation_error = None
            if not snapshot.get('obd_connected'):
                self.clear_confirmation = None
                self.preparation_error = None
            self.latest = copy.deepcopy(snapshot)

    def _clear_context(self):
        """Require a scan of the current connection; the owner checks live data."""
        snapshot = self.latest or {}
        report = self.diagnostics.get('report') or {}
        if not snapshot.get('obd_connected'):
            raise ValueError('Connect the vehicle with ignition on before clearing codes')
        if report.get('obd_address') != snapshot.get('obd_address') or report.get('scanned_at', 0) < self.connection_epoch:
            raise ValueError('Read fault codes on this connection before clearing them')
        return (self.connection_epoch, snapshot.get('obd_address'))

    def _prepare_engine_off(self, elm):
        """Read prerequisites through the sole ELM owner, outside UI threads."""
        speed, rpm = elm.read(0x0D), elm.read(0x0C)
        if speed == ('speedKph', 0) and rpm == ('rpm', 0):
            return {'engine_off_confirmation_required': False, 'reported_rpm': 0}
        if not speed or speed[0] != 'speedKph' or not rpm or rpm[0] != 'rpm':
            raise ValueError('No valid speed/RPM reply. Keep ignition on and retry; codes were not cleared')
        if speed[1] != 0:
            raise ValueError('Park the vehicle before clearing codes')
        if type(rpm[1]) not in (int, float) or not 150 <= rpm[1] <= 300:
            raise ValueError('Switch the engine off before clearing codes; reported RPM does not match the held engine-off pattern')
        pressure, load = elm.read(0x0B), elm.read(0x04)
        # MAP/load can be slow. Refresh speed/RPM afterwards, rather than use
        # values from before those queries or from background PID rotation.
        speed, rpm = elm.read(0x0D), elm.read(0x0C)
        values = {'rpm': rpm[1] if rpm and rpm[0] == 'rpm' else None,
                  'mapKpa': pressure[1] if pressure and pressure[0] == 'mapKpa' else None,
                  'loadPct': load[1] if load and load[0] == 'loadPct' else None}
        if speed == ('speedKph', 0) and self._held_rpm_candidate(values):
            return {'engine_off_confirmation_required':True, 'reported_rpm':values['rpm']}
        raise ValueError('Fresh engine-off evidence is unavailable or changed; codes were not cleared')

    @staticmethod
    def _held_rpm_candidate(values):
        # This ECU held 206/244 RPM at key-on, 100% load and atmospheric MAP.
        # This is a candidate for human confirmation, never an RPM correction.
        return all(type(values.get(key)) in (int,float) for key in ('rpm','mapKpa','loadPct')) and (
            150 <= values['rpm'] <= 300 and 90 <= values['mapKpa'] <= 115 and 99 <= values['loadPct'] <= 100)

    def _check_engine_off(self, elm, confirmed):
        speed, rpm = elm.read(0x0D), elm.read(0x0C)
        if speed == ('speedKph',0) and rpm == ('rpm',0): return
        if not confirmed:
            raise ValueError('Vehicle is moving, engine is running or readings are unavailable; codes were not cleared')
        first_rpm = rpm[1] if rpm and rpm[0]=='rpm' else None
        for index in range(3):
            if index:
                time.sleep(2.5)
                speed, rpm = elm.read(0x0D), elm.read(0x0C)
            pressure, load = elm.read(0x0B), elm.read(0x04)
            values = {'rpm':rpm[1] if rpm and rpm[0]=='rpm' else None,
                      'mapKpa':pressure[1] if pressure and pressure[0]=='mapKpa' else None,
                      'loadPct':load[1] if load and load[0]=='loadPct' else None}
            if (speed != ('speedKph',0) or not self._held_rpm_candidate(values) or values['rpm'] != first_rpm):
                raise ValueError('Engine-off evidence changed or is unavailable; codes were not cleared')

    def perform_scan(self, elm):
        with self.lock:
            if not self.pending:
                return
            operation = self.pending
            self.pending = False
            engine_off, self.pending_engine_off = self.pending_engine_off, False
            previous = copy.deepcopy(self.diagnostics)
            self.diagnostics['status'] = 'running'
            self.preparing_clear = operation == 'prepare-clear'
            context = (self.connection_epoch, (self.latest or {}).get('obd_address'))
        result = {**previous, "status": "unavailable"}
        if elm is not None:
            try:
                if operation == 'prepare-clear':
                    with self.lock:
                        self._clear_context()
                    readiness = self._prepare_engine_off(elm)
                    with self.lock:
                        if context != self._clear_context():
                            raise ValueError('Vehicle connection changed. Read fault codes again')
                        self.clear_confirmation = {'token': secrets.token_urlsafe(24),
                                                   'expires': time.monotonic()+30,
                                                   'context': context, 'readiness': readiness}
                    result.update(status='complete', error=None)
                else:
                    result = self._perform_diagnostics(elm, operation, engine_off, previous, result)
            except (OSError, ValueError) as error:
                result.update(status='error', error=str(error) if isinstance(error, ValueError) else
                              'Adapter read failed. The previous scan is retained. After a clear request, rescan to check the outcome; it is never retried automatically.')
        with self.lock:
            if operation == 'prepare-clear':
                self.preparing_clear = False
                self.preparation_error = result.get('error') if result['status'] == 'error' else (
                    'Adapter disconnected during engine-off checks. Reconnect and retry' if elm is None else None)
            self.diagnostics = result

    def _perform_diagnostics(self, elm, operation, engine_off, previous, result):
        if operation == 'clear':
            with self.lock:
                context = self._clear_context()
            # Fresh adapter queries at execution close the queue-time safety gap.
            self._check_engine_off(elm, engine_off)
            if self.report_path and previous.get('report'):
                atomic_json(self.report_path.with_name('diagnostics-before-clear.json'), previous['report'])
            with self.lock:
                if context != self._clear_context():
                    raise ValueError('Vehicle connection changed; codes were not cleared')
            result['clear'] = {**clear(elm), 'status': 'acknowledged',
                               'message': 'ECU acknowledged clearing. Readiness resets; permanent codes may remain.'}
            with self.lock:
                self.diagnostics['clear'] = result['clear']
        report = scan(elm)
        report['obd_address'] = (self.latest or {}).get('obd_address')
        self.fault_history.observe(report, previous.get('report'))
        if self.report_path:
            atomic_json(self.report_path, report)
        result.update(status='complete', report=report, error=None)
        return result

    def diagnostic_pending(self):
        with self.lock:
            return bool(self.pending)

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
            if (set(request) != {'op','payload'} or not isinstance(request['payload'], dict) or
                    set(request['payload']) not in ({'confirmation'}, {'confirmation','engine_off'}) or
                    'engine_off' in request['payload'] and type(request['payload']['engine_off']) is not bool):
                raise ValueError('Confirm clearing codes in Diagnostics')
            with self.lock:
                confirmation, self.clear_confirmation = self.clear_confirmation, None
                supplied = request['payload']['confirmation']
                if not confirmation or not isinstance(supplied, str) or not secrets.compare_digest(supplied, confirmation['token']) or time.monotonic() > confirmation['expires']:
                    raise ValueError('Clear confirmation expired. Review and confirm again')
                if confirmation['context'] != self._clear_context():
                    raise ValueError('Vehicle connection changed. Read fault codes again')
                readiness = confirmation['readiness']
                confirmed = request['payload'].get('engine_off') is True
                if readiness['engine_off_confirmation_required'] and not confirmed:
                    raise ValueError('Physically confirm the engine is off; the ECU is holding a nonzero RPM value')
                if self.pending or self.diagnostics['status'] in ('requested','running'):
                    raise ValueError('Wait for the current diagnostic operation')
                self.pending = 'clear'
                self.pending_engine_off = confirmed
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
        if request['op'] == 'snapshot_fast':
            with self.lock:
                latest = {k:v for k,v in (self.latest or {}).items() if k not in ('obd_profile','obd_raw')}
                return {'snapshot':copy.deepcopy(latest)}
        if request["op"] == "scan":
            with self.lock:
                if self.diagnostics["status"] not in ("requested", "running"):
                    self.pending = True
                    self.diagnostics.update(status='requested', error=None)
                return copy.deepcopy(self.diagnostics)
        if request['op'] == 'clear_prepare':
            with self.lock:
                self._clear_context()
                if self.preparing_clear or self.pending == 'prepare-clear':
                    return {'status': 'requested'}
                if self.preparation_error:
                    error, self.preparation_error = self.preparation_error, None
                    raise ValueError(error)
                confirmation = self.clear_confirmation
                if (confirmation and confirmation['context'] == self._clear_context() and
                        time.monotonic() < confirmation['expires']):
                    return {'confirmation': confirmation['token'],
                            'expires_in': max(0, confirmation['expires']-time.monotonic()),
                            **confirmation['readiness']}
                if self.pending or self.diagnostics['status'] in ('requested','running'):
                    raise ValueError('Wait for the current diagnostic operation')
                self.clear_confirmation = None
                self.pending = 'prepare-clear'
                self.diagnostics.update(status='requested', error=None)
                return {'status': 'requested'}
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
