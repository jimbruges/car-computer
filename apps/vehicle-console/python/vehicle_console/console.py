"""Thread-safe app state and a small explicit action API."""
import copy
import json
from pathlib import Path
import threading
import time

from .motion import Motion
from .recording import Recorder
from .signals import Signals
from .sources import HostClient, ingest_obd, ingest_can
from .appearance import THEMES, DEFAULT_THEME, validate_theme


class Console:
    def __init__(self, data_dir, host_socket=None):
        self.directory = Path(data_dir)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.config_path = self.directory / "settings.json"
        settings = json.loads(self.config_path.read_text()) if self.config_path.exists() else {}
        self.settings = settings
        self.can_enabled = settings.get("can_enabled") is True
        self.motion = Motion(settings.get("axes", [1, 2, 3]))
        self.signals = Signals()
        self.recorder = Recorder(self.directory)
        self.host = HostClient(host_socket or self.directory / "host/vehicle.sock")
        self.lock = threading.RLock()
        self.errors = {"host": "Waiting for vehicle service", "motion": "Waiting for MCU motion sketch"}
        self.diagnostics = {"status": "idle", "report": None}
        self.livi = {"available": False, "dark": True}
        self.device_settings = {"available": False}
        self.obd_identity = None
        self.stop_event = threading.Event()
        self.threads = []

    def snapshot(self):
        with self.lock:
            self.recorder.tick()
            motion = self.motion.snapshot()
            if self.recorder.active and not motion["fresh"]:
                self.recorder.stop("sensor-lost")
            return {"schema": 1, "time": time.time(), "signals": self.signals.snapshot(),
                    "motion": motion, "diagnostics": copy.deepcopy(self.diagnostics),
                    "livi": self.livi.copy(), "sources": self.errors.copy(),
                    "settings": copy.deepcopy(self.device_settings),
                    "appearance": {"theme": self.settings.get("theme") if self.settings.get("theme") in THEMES else DEFAULT_THEME,
                                   "saved": self.settings.get("theme") in THEMES},
                    "recording": {"active": self.recorder.active, "count": self.recorder.count,
                                  "peak_g": self.recorder.peak}, "runs": self.recorder.runs()}

    def action(self, name, payload=None):
        payload = payload or {}
        if name in ("device_scan", "device_pair", "device_confirm", "device_cancel", "obd_select",
                    "obd_reconnect", "audio_select", "audio_volume", "audio_test"):
            return self.host.request(name, payload)
        if name in ("projection", "settings", "scan"):
            result = self.host.request(name)
            with self.lock:
                if name == "scan":
                    self.diagnostics = result
            return result
        with self.lock:
            fresh = self.motion.snapshot()["fresh"]
            if name == "appearance":
                self.settings["theme"] = validate_theme(payload)
                self._save_settings()
                return {"theme": self.settings["theme"]}
            elif name == "calibrate":
                if self.recorder.active:
                    raise ValueError("Stop recording before calibrating")
                if not fresh:
                    raise ValueError("Connect the motion sensor first")
                self.motion.request_calibration()
            elif name == "axes":
                if self.recorder.active:
                    raise ValueError("Stop recording before changing the sensor axes")
                self.motion.set_axes(payload.get("axes"))
                self.settings["axes"] = self.motion.axes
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

    def export(self, identifier):
        with self.lock:
            return self.recorder.export(identifier)

    def _host_loop(self):
        while not self.stop_event.is_set():
            try:
                data = self.host.request("snapshot")
                if self.stop_event.is_set():
                    return
                with self.lock:
                    identity = (data.get("snapshot") or {}).get("obd_address")
                    if identity != self.obd_identity:
                        self.signals.values = {k: v for k, v in self.signals.values.items() if k[1] != "bluetooth-obd"}
                        self.obd_identity = identity
                    ingest_obd(self.signals, data.get("snapshot"))
                    self.diagnostics = data.get("diagnostics", {"status": "unavailable", "report": None})
                    self.errors["host"] = None
                    self.device_settings = data.get("settings", {"available": False})
            except (OSError, ValueError, KeyError, TypeError):
                with self.lock:
                    self.errors["host"] = "Vehicle service unavailable; readings expire automatically"
                    self.device_settings = {"available": False}
            try:
                livi = self.host.request("livi_status")
                if self.stop_event.is_set():
                    return
                with self.lock:
                    self.livi = livi
            except (OSError, ValueError, KeyError, TypeError):
                with self.lock:
                    self.livi["available"] = False
            self.stop_event.wait(1)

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
        workers = [("vehicle-host", self._host_loop, ())]
        if bridge is not None:
            workers.append(("vehicle-motion", self._motion_loop, (bridge,)))
            if can_enabled or self.can_enabled:
                workers.append(("vehicle-can", self._can_loop, (bridge,)))
        for name, function, args in workers:
            thread = threading.Thread(target=function, args=args, daemon=True, name=name)
            thread.start()
            self.threads.append(thread)

    def close(self):
        self.stop_event.set()
        for thread in self.threads:
            thread.join(timeout=2)
        with self.lock:
            self.recorder.close()
