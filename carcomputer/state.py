import json
import math
import os
from pathlib import Path
import sqlite3
import time

from .pids import FIELDS, bounded_raw
from .elm import raw_current_data


def load_config(path):
    config = json.loads(Path(path).read_text())
    for key in ("poll_seconds", "stale_seconds", "obd_timeout_seconds", "cloud_interval_seconds"):
        if config[key] <= 0:
            raise ValueError(f"{key} must be positive")
    if config["history_rows"] < 1:
        raise ValueError("history_rows must be positive")
    config["state_dir"] = str(Path(config["state_dir"]).expanduser())
    return config


def read_gps(path, stale_seconds, now=None):
    if not path:
        return None
    now = time.time() if now is None else now
    try:
        data = json.loads(Path(path).expanduser().read_text())
        lat, lng, ts = (data[k] for k in ("lat", "lng", "ts"))
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x)
               for x in (lat, lng, ts)):
            return None
        if not (-90 <= lat <= 90 and -180 <= lng <= 180 and 0 <= now - ts <= stale_seconds):
            return None
        result = {"lat": lat, "lng": lng, "fixTs": int(ts * 1000)}
        for field, low, high in (("speedMs", 0, 150), ("accuracyM", 0, 10000), ("heading", 0, 360)):
            value = data.get(field)
            if type(value) in (int, float) and math.isfinite(value) and low <= value <= high:
                result[field] = value
        return result
    except (OSError, ValueError, KeyError, TypeError):
        return None


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w") as stream:
        json.dump(data, stream, allow_nan=False)
        stream.write("\n")
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


class State:
    def __init__(self, directory, limit=10000):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.directory / "history.sqlite")
        self.db.execute("CREATE TABLE IF NOT EXISTS samples (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        self.limit = limit
        self.values = {}
        self.raw_pids = {}

    def raw_reading(self, pid, reply, fields):
        # Preserve bounded evidence for ECU-supported parameters whose decoder
        # is not yet implemented, as well as successful/failed sensor replies.
        if not isinstance(reply, str) or not 0 < pid < 256 or pid % 32 == 0:
            return
        self.raw_pids.pop(f'01{pid:02X}', None)
        self.raw_pids[f'01{pid:02X}'] = {'reply': reply[:512], 'truncated': len(reply) > 512,
                                       'updated_at': time.time(), 'fields': list(fields),
                                       'status': 'decoded' if fields else 'raw' if raw_current_data(reply, pid) else 'no-valid-response'}
        bounded_raw(self.raw_pids)

    def update(self, field, value, now=None):
        self.values[field] = (value, time.monotonic() if now is None else now)

    def snapshot(self, stale_seconds, connected, gps=None, now=None):
        now = time.monotonic() if now is None else now
        timestamp = time.time()
        telemetry = {field: (self.values[field][0] if field in self.values
                     and 0 <= now - self.values[field][1] <= stale_seconds else None)
                     for field in FIELDS}
        telemetry["gps"] = gps  # Null clears LIVI's previously merged fix when stale.
        telemetry["ts"] = int(timestamp * 1000)
        return {"updated_at": timestamp, "obd_connected": connected,
                'obd_raw': self.raw_pids.copy(),
                "field_ages": {field: now - observed for field, (_, observed) in self.values.items()},
                "field_observed": {field: observed for field, (_, observed) in self.values.items()},
                "obd_fresh": connected and any(telemetry[k] is not None for k in FIELDS),
                "gps_fresh": gps is not None, "telemetry": telemetry}

    def save(self, snapshot):
        atomic_json(self.directory / "latest.json", snapshot)
        with self.db:
            self.db.execute("INSERT INTO samples(payload) VALUES (?)", (json.dumps(snapshot, allow_nan=False),))
            # Delete only the oldest rowid range. NOT IN scanned every retained
            # payload on every save (about 170 MB on the tested board), even
            # when there was just one expired sample. OFFSET uses the PK index
            # and also handles gaps in IDs or a changed retention limit.
            self.db.execute("DELETE FROM samples WHERE id <= (SELECT id FROM samples ORDER BY id DESC LIMIT 1 OFFSET ?)",
                            (self.limit,))

    def close(self):
        self.db.close()
