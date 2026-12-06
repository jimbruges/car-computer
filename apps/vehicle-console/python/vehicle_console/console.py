"""Thread-safe app state and a small explicit action API."""
import copy
import json
from pathlib import Path
import threading
import time

from .motion import Motion
from .recording import Recorder
from .signals import Signals
from .sources import HostClient, ingest_obd, ingest_can, gps_fix
from .appearance import THEMES, DEFAULT_THEME, validate_theme
from .race import RaceMonitor, validate_config
from .trip import Trip
from .feedback import saved_feedback, validate_feedback
from .vehicle import layout, validate_layout
from .readings import snapshot as reading_snapshot, update_override
from .vehicle_recording import VehicleRecorder


class Console:
    def __init__(self, data_dir, host_socket=None):
        self.directory = Path(data_dir)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.config_path = self.directory / "settings.json"
        settings = json.loads(self.config_path.read_text()) if self.config_path.exists() else {}
        self.settings = settings
        if settings.get('performance_version', 0) < 2:
            # Replace the old 400 m default once; an explicit later choice of
            # 400 m remains valid. Other selected distances are preserved.
            if settings.get('race', {}).get('distance_m') == 400:
                settings['race'] = {**settings['race'], 'distance_m':402.336}
            settings['performance_version'] = 2
            if self.config_path.exists():
                self._save_settings()
        self.can_enabled = settings.get("can_enabled") is True
        self.motion = Motion(settings.get("axes", [1, 2, 3]), settings.get('motion_calibration'))
        self.signals = Signals()
        self.recorder = Recorder(self.directory)
        self.vehicle_recorder = VehicleRecorder(self.directory)
        self.obd_profile = None
        self.obd_raw = {}
        self.obd_connected = False
        self.vehicle_seen = set()
        self.race = RaceMonitor(self.directory, settings.get('race'), settings.get('race_gate'))
        self.trip = Trip()
        self.gps = None
        self.host = HostClient(host_socket or self.directory / "host/vehicle.sock")
        self.lock = threading.RLock()
        self.errors = {"host": "Waiting for vehicle service", "motion": "Waiting for MCU motion sketch"}
        self.diagnostics = {"status": "idle", "report": None}
        self.livi = {"available": False, "dark": True}
        self.livi_observed = 0.
        self.device_settings = {"available": False}
        self.obd_identity = None
        self.stop_event = threading.Event()
        self.threads = []

    def snapshot(self):
        with self.lock:
            self.recorder.tick()
            self.vehicle_recorder.tick()
            motion = self.motion.snapshot()
            self._save_motion_calibration()
            livi = copy.deepcopy(self.livi)
            if time.monotonic() - self.livi_observed > 3:
                livi['available'] = False
                livi['navigation'] = {'active': False, 'status': 'unavailable'}
            livi['navigation_enabled'] = self.settings.get('navigation_enabled', True) is not False
            self.trip.sync_motion(self.motion.boot, self.motion.calibration, self.motion.axes)
            if self.recorder.active and not motion["fresh"]:
                self.recorder.stop("sensor-lost")
            signals = self.signals.snapshot()
            vehicle = layout(self.settings, signals, self.obd_profile, self.obd_connected, self.vehicle_seen)
            race_instruments = layout(self.settings, signals, self.obd_profile, self.obd_connected,
                                      self.vehicle_seen, 'race_instruments')
            # One shared capability catalog on the wire. Static precision and
            # graph metadata already live in readings.catalog; do not duplicate
            # them in both per-page layouts at every 200 ms refresh.
            race_instruments.pop('catalog')
            race_instruments['catalog_source'] = 'vehicle'
            for item in vehicle['catalog']:
                for key in ('digits', 'scale', 'summary', 'format', 'enum'):
                    item.pop(key, None)
            return {"schema": 1, "time": time.time(), "signals": signals,
                    "motion": motion, "diagnostics": copy.deepcopy(self.diagnostics),
                    "livi": livi, "sources": self.errors.copy(),
                    "settings": copy.deepcopy(self.device_settings),
                    "appearance": {"theme": self.settings.get("theme") if self.settings.get("theme") in THEMES else DEFAULT_THEME,
                                   "saved": self.settings.get("theme") in THEMES},
                    "feedback": saved_feedback(self.settings),
                    "readings": reading_snapshot(self.settings),
                    "race": self.race.snapshot(signals, motion, self.gps),
                    "trip": self.trip.snapshot(),
                    'vehicle': vehicle,
                    'race_instruments': race_instruments,
                    'vehicle_recording': {'active': self.vehicle_recorder.active,
                                          'count': self.vehicle_recorder.count},
                    'vehicle_runs': self.vehicle_recorder.runs(),
                    "recording": {"active": self.recorder.active, "count": self.recorder.count,
                                  "peak_g": self.recorder.peak}, "runs": self.recorder.runs()}

    def action(self, name, payload=None):
        payload = payload or {}
        if name == 'code_description':
            return self.host.request(name, payload)
        if name in ('clear_prepare', 'clear_codes'):
            if name == 'clear_prepare' and payload:
                raise ValueError('Invalid clear-code request')
            with self.lock:
                if self.race.launch_status in ('armed','running') or self.race.lap:
                    raise ValueError('Stop race timing before clearing fault codes')
            return self.host.request(name, payload if name == 'clear_codes' else None)
        if name in ("device_scan", "device_pair", "device_confirm", "device_cancel", 'device_disconnect', 'device_forget', "obd_select",
                    "obd_reconnect", "audio_select", "audio_volume", "audio_test", "audio_speakers"):
            return self.host.request(name, payload)
        if name in ("projection", "settings", "scan"):
            result = self.host.request(name)
            with self.lock:
                if name == "scan":
                    self.diagnostics = result
            return result
        with self.lock:
            fresh = self.motion.snapshot()["fresh"]
            if name == 'trip_reset':
                if payload:
                    raise ValueError('Invalid trip reset request')
                self.trip.reset()
                return {'ok': True, 'trip_id': self.trip.id}
            elif name == 'reading_slot':
                update_override(self.settings,payload)
                self._save_settings()
            elif name in ('vehicle_layout', 'race_layout'):
                target, maximum = ('race_instruments', 4) if name == 'race_layout' else ('vehicle', 6)
                self.settings[target] = validate_layout(payload, maximum)
                self._save_settings()
            elif name in ('vehicle_record_start','vehicle_record_stop'):
                if payload:
                    raise ValueError('Invalid vehicle recording request')
                if name == 'vehicle_record_start':
                    self.vehicle_recorder.start(self.signals.snapshot())
                else:
                    self.vehicle_recorder.stop()
            elif name.startswith('race_'):
                if name == 'race_view':
                    if set(payload) != {'active'} or type(payload['active']) is not bool:
                        raise ValueError('Invalid race view request')
                    self.race.view_until = time.monotonic()+15 if payload['active'] else 0
                elif name == 'race_config':
                    if self.race.launch_status in ('armed','running') or self.race.lap:
                        raise ValueError('Stop race timing before changing its configuration')
                    self.race.config = validate_config(payload)
                    self.settings['race'] = self.race.config.copy()
                    self._save_settings()
                elif payload and name != 'race_laps_start':
                    raise ValueError('Invalid race request')
                elif name == 'race_arm': self.race.arm()
                elif name == 'race_cancel': self.race.cancel()
                elif name == 'race_laps_start':
                    if set(payload) != {'mode'}: raise ValueError('Choose a lap timing mode')
                    self.race.start_laps(payload['mode'])
                elif name == 'race_lap': self.race.mark_lap()
                elif name == 'race_laps_stop': self.race.stop_laps()
                elif name == 'race_gate':
                    self.settings['race_gate'] = self.race.set_gate(self.gps)
                    self._save_settings()
                else: raise ValueError('Unknown race action')
                return {'ok':True}
            elif name == "feedback":
                self.settings['feedback'] = validate_feedback(payload)
                self._save_settings()
                return self.settings['feedback'].copy()
            elif name == "appearance":
                self.settings["theme"] = validate_theme(payload)
                self._save_settings()
                return {"theme": self.settings["theme"]}
            elif name == 'navigation_display':
                if set(payload) != {'enabled'} or type(payload['enabled']) is not bool:
                    raise ValueError('Choose whether to show navigation')
                self.settings['navigation_enabled'] = payload['enabled']
                self._save_settings()
                return {'enabled': payload['enabled']}
            elif name == "calibrate":
                if self.race.launch_status in ('armed','running'):
                    raise ValueError('Stop the launch timer before calibrating')
                if self.recorder.active:
                    raise ValueError("Stop recording before calibrating")
                if not fresh:
                    raise ValueError("Connect the motion sensor first")
                self.motion.request_calibration()
            elif name == "axes":
                if self.race.launch_status in ('armed','running'):
                    raise ValueError('Stop the launch timer before changing mounting')
                if self.recorder.active:
                    raise ValueError("Stop recording before changing the sensor axes")
                self.motion.set_axes(payload.get("axes"))
                self.trip.sync_motion(self.motion.boot, self.motion.calibration, self.motion.axes)
                self.settings["axes"] = self.motion.axes
                self.settings.pop('motion_calibration', None)
                self._save_settings()
            elif name == "record_start":
                if not fresh or self.motion.calibrating:
                    raise ValueError("A fresh calibrated motion sensor is required")
                self.recorder.start(self.motion.calibration)
            elif name == "record_stop":
                self.recorder.stop()
            else:
                raise ValueError("Unknown action")
            return {"ok": True}

    def _save_settings(self):
        temporary = self.config_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.settings) + "\n")
        temporary.chmod(0o600)
        temporary.replace(self.config_path)

    def _save_motion_calibration(self):
        if self.settings.get('motion_calibration') != self.motion.calibration:
            if self.motion.calibration is None:
                self.settings.pop('motion_calibration', None)
            else:
                self.settings['motion_calibration'] = copy.deepcopy(self.motion.calibration)
            self._save_settings()

    def export(self, identifier):
        with self.lock:
            return self.recorder.export(identifier)

    def export_vehicle(self, identifier):
        with self.lock:
            return self.vehicle_recorder.export(identifier)

    def obd_evidence(self):
        """Export support and reply evidence without Bluetooth/Cloud settings."""
        import copy
        with self.lock:
            return {'schema': 1, 'exported_at': time.time(), 'connected': self.obd_connected,
                    'adapter': self.obd_identity, 'scope': 'Standard Mode 01; model-specific support requires ECU responses',
                    'profile': copy.deepcopy(self.obd_profile), 'raw_pids': copy.deepcopy(self.obd_raw or (self.obd_profile or {}).get('raw_pids', {}))}

    def _host_loop(self):
        next_livi, next_lease, next_full = 0., 0., 0.
        while not self.stop_event.is_set():
            with self.lock:
                performance = (time.monotonic() < self.race.view_until or self.race.launch_status in ('armed','running') or self.race.lap is not None)
            try:
                if performance and time.monotonic() >= next_lease:
                    self.host.request('performance_poll')
                    next_lease = time.monotonic()+5
                full = not performance or time.monotonic() >= next_full
                data = self.host.request('snapshot' if full else 'snapshot_fast')
                if full: next_full = time.monotonic()+1
                if self.stop_event.is_set():
                    return
                with self.lock:
                    identity = (data.get("snapshot") or {}).get("obd_address")
                    if identity != self.obd_identity:
                        self.signals.values = {k: v for k, v in self.signals.values.items() if k[1] != "bluetooth-obd"}
                        self.obd_identity = identity
                        self.obd_profile = None
                        self.obd_raw = {}
                        self.vehicle_seen.clear()
                    ingest_obd(self.signals, data.get("snapshot"))
                    if full:
                        self.obd_profile = (data.get('snapshot') or {}).get('obd_profile')
                        self.obd_raw = (data.get('snapshot') or {}).get('obd_raw', {})
                    self.obd_connected = (data.get('snapshot') or {}).get('obd_connected') is True
                    self.gps = gps_fix(data.get('snapshot'))
                    if full: self.diagnostics = data.get("diagnostics", {"status": "unavailable", "report": None})
                    self.errors["host"] = None
                    if full: self.device_settings = data.get("settings", {"available": False})
            except (OSError, ValueError, KeyError, TypeError):
                with self.lock:
                    self.errors["host"] = "Vehicle service unavailable; readings expire automatically"
                    self.obd_connected = False
                    self.device_settings = {"available": False}
            if time.monotonic() >= next_livi:
                try:
                    livi = self.host.request("livi_status")
                    if self.stop_event.is_set(): return
                    with self.lock:
                        self.livi = livi
                        self.livi_observed = time.monotonic()
                except (OSError, ValueError, KeyError, TypeError):
                    with self.lock:
                        self.livi['available'] = False
                        self.livi['navigation'] = {'active': False, 'status': 'unavailable'}
                next_livi = time.monotonic()+1
            self.stop_event.wait(.1 if performance else 1)

    def _motion_loop(self, bridge):
        while not self.stop_event.is_set():
            delay = .1
            received = False
            try:
                raw = bridge.call("vehicle.motion_batch", timeout=.7)
                received = True
                if self.stop_event.is_set():
                    return
                batch = json.loads(raw) if isinstance(raw, str) else raw
                with self.lock:
                    samples = self.motion.ingest(batch)
                    self._save_motion_calibration()
                    self.trip.sync_motion(self.motion.boot, self.motion.calibration, self.motion.axes)
                    self.trip.motion(samples)
                    self.race.motion(samples)
                    self.recorder.add(samples)
                    self.errors["motion"] = None if batch["available"] else "Modulino Movement not detected"
                    if self.recorder.active and not self.motion.snapshot()["fresh"]:
                        self.recorder.stop("sensor-lost")
            except Exception:
                if self.stop_event.is_set():
                    return
                # A missing sketch/router is expected on a Python-only installation.
                with self.lock:
                    self.errors["motion"] = "MCU motion source unavailable"
                    if received:
                        self.motion.invalid_batches += 1
                    if self.recorder.active and not self.motion.snapshot()["fresh"]:
                        self.recorder.stop("sensor-lost")
                delay = 1
            self.stop_event.wait(delay)

    def _can_loop(self, bridge):
        # A missing/slow future CAN producer must not delay the motion consumer.
        while not self.stop_event.is_set():
            delay = .25
            try:
                raw = bridge.call("vehicle.can_signals", timeout=.7)
                if self.stop_event.is_set():
                    return
                with self.lock:
                    ingest_can(self.signals, json.loads(raw) if isinstance(raw, str) else raw)
                    self.errors["can"] = None
            except Exception:
                if self.stop_event.is_set():
                    return
                with self.lock:
                    self.errors["can"] = "MCU CAN source unavailable"
                delay = 1
            self.stop_event.wait(delay)

    def start(self, bridge=None, can_enabled=False):
        workers = [("vehicle-host", self._host_loop, ()), ('vehicle-race', self._race_loop, ())]
        if bridge is not None:
            workers.append(("vehicle-motion", self._motion_loop, (bridge,)))
            if can_enabled or self.can_enabled:
                workers.append(("vehicle-can", self._can_loop, (bridge,)))
        for name, function, args in workers:
            thread = threading.Thread(target=function, args=args, daemon=True, name=name)
            thread.start()
            self.threads.append(thread)

    def _race_loop(self):
        while not self.stop_event.wait(.05):
            with self.lock:
                try:
                    signals = self.signals.snapshot()
                    self.vehicle_seen.update(name for name, s in signals.items() if s.get('fresh') and s.get('source') == 'mcu-can')
                    self.vehicle_recorder.add(signals)
                    self.trip.signals(signals)
                    self.race.tick(signals, self.gps)
                except (ValueError, OSError):
                    self.race.launch = None
                    self.race.launch_status = 'invalid'
                    self.race.launch_message = 'Race measurement/save failed; reconnect and re-arm.'
                    self.race.stop_laps()

    def close(self):
        self.stop_event.set()
        for thread in self.threads:
            thread.join(timeout=2)
        with self.lock:
            if self.race.launch_status in ('armed','running'): self.race.cancel()
            self.race.stop_laps()
            self.recorder.close()
            self.vehicle_recorder.close()
