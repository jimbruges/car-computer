"""Bounded, durable decoded OBD/CAN sessions, independent of browser lifetime."""
import csv
import io
import re
import sqlite3
import time
import uuid
from datetime import datetime, timezone

from .signals import UNITS, finite


class VehicleRecorder:
    def __init__(self, directory, max_sessions=20, max_samples=100000, max_seconds=14400):
        self.db = sqlite3.connect(directory / 'vehicle.sqlite', check_same_thread=False)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY, started REAL, ended REAL, reason TEXT, count INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS readings (
                session TEXT, time REAL, elapsed REAL, field TEXT, value REAL,
                unit TEXT, source TEXT, observed REAL, status TEXT);
            CREATE INDEX IF NOT EXISTS readings_session ON readings(session);
        ''')
        self.db.execute("UPDATE sessions SET ended=?, reason='app-restarted' WHERE ended IS NULL", (time.time(),))
        self.db.commit()
        self.max_sessions, self.max_samples, self.max_seconds = max_sessions, max_samples, max_seconds
        self.active, self.count = None, 0
        self.last, self.present = {}, set()
        self.started_mono = self.next_flush = 0

    def start(self, signals, now=None, wall=None):
        if self.active:
            raise ValueError('Vehicle recording is already running')
        if not any(s.get('fresh') is True and finite(s.get('value')) for s in signals.values()):
            raise ValueError('Connect the car and wait for a vehicle reading first')
        now = time.monotonic() if now is None else now
        self.active, self.count = uuid.uuid4().hex, 0
        self.started_mono = now
        self.last = {f: (s.get('source'), s.get('observed')) for f, s in signals.items() if s.get('fresh')}
        self.present = set(self.last)
        self.db.execute('INSERT INTO sessions(id,started) VALUES (?,?)', (self.active, time.time() if wall is None else wall))
        self.db.execute('DELETE FROM sessions WHERE id NOT IN (SELECT id FROM sessions ORDER BY started DESC LIMIT ?)', (self.max_sessions,))
        self.db.execute('DELETE FROM readings WHERE session NOT IN (SELECT id FROM sessions)')
        self.db.commit()
        return self.active

    def add(self, signals, now=None, wall=None):
        if not self.active:
            return
        now = time.monotonic() if now is None else now
        wall = time.time() if wall is None else wall
        if now - self.started_mono >= self.max_seconds:
            self.stop('time-limit', wall)
            return
        for field in UNITS:
            signal = signals.get(field, {})
            valid = (signal.get('fresh') is True and finite(signal.get('value')) and
                     finite(signal.get('observed')) and self.started_mono <= signal['observed'] <= now and
                     signal.get('source') in ('bluetooth-obd', 'mcu-can'))
            key = signal.get('source'), signal.get('observed')
            if valid and self.last.get(field) != key:
                observed = signal['observed']
                self._row(wall - (now-observed), observed-self.started_mono, field,
                          signal['value'], signal['source'], observed, 'valid')
                self.last[field] = key
                self.present.add(field)
            elif not signal.get('fresh') and field in self.present:
                self._row(wall, now-self.started_mono, field, None, self.last[field][0], None, 'unavailable')
                self.present.remove(field)
            if self.count >= self.max_samples:
                self.stop('sample-limit', wall)
                return
        self.tick(now)

    def _row(self, wall, elapsed, field, value, source, observed, status):
        self.db.execute('INSERT INTO readings VALUES (?,?,?,?,?,?,?,?,?)',
                        (self.active, wall, elapsed, field, value, UNITS[field], source, observed, status))
        self.count += 1

    def tick(self, now=None):
        now = time.monotonic() if now is None else now
        if self.active and now-self.started_mono >= self.max_seconds:
            self.stop('time-limit')
        elif self.active and now >= self.next_flush:
            self.db.execute('UPDATE sessions SET count=? WHERE id=?', (self.count, self.active))
            self.db.commit()
            self.next_flush = now+.5

    def stop(self, reason='stopped', wall=None):
        if self.active:
            self.db.execute('UPDATE sessions SET ended=?,reason=?,count=? WHERE id=?',
                            (time.time() if wall is None else wall, reason, self.count, self.active))
            self.db.commit()
            self.active = None

    def runs(self):
        return [dict(zip(('id','started','ended','reason','count'), row)) for row in
                self.db.execute('SELECT id,started,ended,reason,count FROM sessions ORDER BY started DESC')]

    def export(self, identifier):
        if not isinstance(identifier, str) or not re.fullmatch('[0-9a-f]{32}', identifier):
            raise ValueError('Invalid vehicle recording')
        if not self.db.execute('SELECT 1 FROM sessions WHERE id=?', (identifier,)).fetchone():
            raise ValueError('Vehicle recording not found')
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(('timestamp_utc','elapsed_s','field','value','unit','source','observed_monotonic_s','status'))
        for row in self.db.execute('SELECT time,elapsed,field,value,unit,source,observed,status FROM readings WHERE session=? ORDER BY rowid', (identifier,)):
            writer.writerow((datetime.fromtimestamp(row[0], timezone.utc).isoformat(), *row[1:]))
        return output.getvalue()

    def close(self):
        self.stop('app-stopped')
        self.db.close()
