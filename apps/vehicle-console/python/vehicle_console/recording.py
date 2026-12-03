"""Bounded local motion sessions, written in batches and exported as CSV."""
import csv
import io
import json
from pathlib import Path
import sqlite3
import time
import uuid


class Recorder:
    def __init__(self, directory, max_sessions=20, max_samples=15000, max_seconds=120):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.directory / "motion.sqlite", check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, started REAL, ended REAL, metadata TEXT,
                                          count INTEGER DEFAULT 0, peak REAL DEFAULT 0, reason TEXT);
            CREATE TABLE IF NOT EXISTS motion(run_id TEXT REFERENCES runs(id) ON DELETE CASCADE,
                                             seq INTEGER, mcu_ms INTEGER, observed REAL, payload TEXT);
            CREATE INDEX IF NOT EXISTS motion_run ON motion(run_id);
        """)
        with self.db:
            self.db.execute("UPDATE runs SET ended=?, reason='app-restarted' WHERE ended IS NULL", (time.time(),))
        self.max_sessions, self.max_samples, self.max_seconds = max_sessions, max_samples, max_seconds
        self.active = None
        self.pending = []
        self.count = 0
        self.peak = 0
        self.last_flush = time.monotonic()

    def start(self, calibration):
        if self.active:
            raise ValueError("Recording already active")
        if calibration is None:
            raise ValueError("Calibrate the stationary mounted sensor first")
        identifier = uuid.uuid4().hex
        self.active, self.started, self.count, self.peak = identifier, time.monotonic(), 0, 0
        with self.db:
            self.db.execute("INSERT INTO runs(id,started,metadata) VALUES (?,?,?)",
                            (identifier, time.time(), json.dumps({"calibration": calibration,
                             "units": {"acceleration": "g", "gyro": "degrees/s"},
                             "timing": "MCU uptime; host monotonic receipt mapping", "kind": "motion-log"})))
            self.db.execute("DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY started DESC LIMIT ?)",
                            (self.max_sessions,))
        return identifier

    def add(self, samples):
        if not self.active:
            return
        for sample in samples:
            if self.count >= self.max_samples:
                self.stop("sample-limit")
                break
            if sample["relative_g"] is None:
                self.stop("calibration-lost")
                break
            self.pending.append((self.active, sample["seq"], sample["mcu_ms"], sample["observed"],
                                 json.dumps(sample, allow_nan=False)))
            self.count += 1
            self.peak = max(self.peak, (sum(v*v for v in sample["relative_g"][:2])) ** .5)
        self.tick()

    def tick(self):
        if self.active and time.monotonic() - self.started >= self.max_seconds:
            self.stop("time-limit")
        elif self.pending and time.monotonic() - self.last_flush >= .5:
            self.flush()

    def flush(self):
        if self.pending:
            with self.db:
                self.db.executemany("INSERT INTO motion VALUES (?,?,?,?,?)", self.pending)
                self.db.execute("UPDATE runs SET count=?,peak=? WHERE id=?", (self.count, self.peak, self.active))
            self.pending.clear()
        self.last_flush = time.monotonic()

    def stop(self, reason="user"):
        if not self.active:
            return
        self.flush()
        with self.db:
            self.db.execute("UPDATE runs SET ended=?,count=?,peak=?,reason=? WHERE id=?",
                            (time.time(), self.count, self.peak, reason, self.active))
        self.active = None

    def runs(self):
        return [{"id": r[0], "started": r[1], "ended": r[2], "count": r[3],
                 "peak_g": r[4], "reason": r[5]} for r in self.db.execute(
                     "SELECT id,started,ended,count,peak,reason FROM runs ORDER BY started DESC")]

    def export(self, identifier):
        if len(identifier) != 32 or any(c not in "0123456789abcdef" for c in identifier):
            raise ValueError("Invalid recording ID")
        if not self.db.execute("SELECT 1 FROM runs WHERE id=?", (identifier,)).fetchone():
            raise ValueError("Recording not found")
        self.flush()
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(["boot", "sequence", "mcu_ms", "host_monotonic_s", "ax_g", "ay_g", "az_g",
                         "gx_dps", "gy_dps", "gz_dps", "forward_g", "left_g", "up_g", "clipped"])
        for row in self.db.execute("SELECT payload FROM motion WHERE run_id=? ORDER BY rowid", (identifier,)):
            sample = json.loads(row[0])
            writer.writerow([sample["boot"], sample["seq"], sample["mcu_ms"], sample["observed"],
                             *sample["raw_g"], *sample["gyro_dps"], *(sample["relative_g"] or [None]*3),
                             sample["clipped"]])
        return stream.getvalue()

    def close(self):
        self.stop("app-stopped")
        self.db.close()
