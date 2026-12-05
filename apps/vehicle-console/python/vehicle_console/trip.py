"""Bounded session summaries of actual observations, independent of UI polling."""
import math
import time
import uuid

from .signals import finite
from .catalog import FIELD_METADATA

VEHICLE_RANGES = {key: tuple(item['range']) for key, item in FIELD_METADATA.items()
                  if item.get('summary') and 'range' in item}
VEHICLE_RANGES.update({
    'speedKph': (0, 350), 'rpm': (0, 15000), 'coolantC': (-40, 215),
    'iatC': (-40, 215), 'ambientC': (-40, 215), 'throttlePct': (0, 100),
    'fuelPct': (0, 100), 'batteryV': (0, 40),
})
G_NAMES = ('forward', 'left', 'up', 'horizontal')


class Summary:
    """Trapezoidal mean over continuous sampled intervals; never fill outages."""
    def __init__(self):
        self.first = self.minimum = self.maximum = None
        self.last = None
        self.count = 0
        self.seconds = self.integral = self.abs_integral = 0.

    def add(self, value, at, source, max_gap, continuous=True):
        if not finite(value) or not finite(at):
            return
        previous = self.last
        if previous and at <= previous[0]:
            return
        if previous and continuous and source == previous[2] and 0 < at-previous[0] <= max_gap:
            dt, old = at-previous[0], previous[1]
            self.seconds += dt
            self.integral += (old+value)*dt/2
            # Integrate the absolute value of the linearly interpolated signal,
            # splitting at zero so reversing direction does not inflate mean G.
            if old*value < 0:
                self.abs_integral += dt*(old*old+value*value)/(2*(abs(old)+abs(value)))
            else:
                self.abs_integral += (abs(old)+abs(value))*dt/2
        if self.first is None:
            self.first = value
            self.minimum = self.maximum = value
        self.minimum = min(self.minimum, value)
        self.maximum = max(self.maximum, value)
        self.count += 1
        self.last = at, value, source

    def break_interval(self):
        self.last = None

    def snapshot(self):
        return {'average': self.integral/self.seconds if self.seconds else None,
                'average_abs': self.abs_integral/self.seconds if self.seconds else None,
                'min': self.minimum, 'max': self.maximum,
                'peak_abs': max(abs(self.minimum), abs(self.maximum)) if self.count else None,
                'first': self.first, 'samples': self.count, 'sampled_seconds': self.seconds}


class Trip:
    def __init__(self, now=None, wall=None):
        self.reset(now, wall)

    def reset(self, now=None, wall=None):
        self.started = time.monotonic() if now is None else now
        self.started_at = time.time() if wall is None else wall
        self.id = uuid.uuid4().hex
        self.vehicle = {name: Summary() for name in VEHICLE_RANGES}
        self.vehicle_seen = {}
        self.motion_key = None
        self.reset_motion(self.started, wall)

    def reset_motion(self, now=None, wall=None):
        self.g = {name: Summary() for name in G_NAMES}
        self.motion_started = time.monotonic() if now is None else now
        self.motion_started_at = time.time() if wall is None else wall
        self.motion_previous = None
        self.motion_time = 0.

    def sync_motion(self, boot, calibration, axes, now=None, wall=None):
        key = (boot, tuple(axes), tuple(calibration['offset_g']) if calibration else None,
               calibration.get('calibrated_at') if calibration else None)
        if key != self.motion_key:
            self.reset_motion(now, wall)
            self.motion_key = key

    def signals(self, signals, now=None):
        now = time.monotonic() if now is None else now
        for name, (low, high) in VEHICLE_RANGES.items():
            signal = signals.get(name, {})
            at, value, source = (signal.get(key) for key in ('observed', 'value', 'source'))
            summary = self.vehicle[name]
            if (not signal.get('fresh') or not finite(at) or not self.started <= at <= now
                    or not finite(value) or not low <= value <= high
                    or source not in ('bluetooth-obd', 'mcu-can')):
                summary.break_interval()
                continue
            # Repeated HTTP snapshots and a fallback to an older observation
            # cannot refresh a statistic or create an artificial interval.
            if at <= self.vehicle_seen.get(name, -math.inf):
                if summary.last and source != summary.last[2]:
                    summary.break_interval()
                continue
            self.vehicle_seen[name] = at
            summary.add(value, at, source, max_gap=15)

    def motion(self, samples, now=None):
        now = time.monotonic() if now is None else now
        for sample in samples:
            g, observed = sample.get('relative_g'), sample.get('observed')
            if (g is None or sample.get('clipped') or not finite(observed)
                    or not max(self.started, self.motion_started) <= observed <= now
                    or now-observed > .5):
                self.motion_previous = None
                for summary in self.g.values():
                    summary.break_interval()
                continue
            previous = self.motion_previous
            clock, seq, boot = (sample[key] for key in ('mcu_ms', 'seq', 'boot'))
            continuous = False
            if previous and boot == previous[2]:
                delta = (clock-previous[0]) % (1 << 32)
                sequence_delta = (seq-previous[1]) % (1 << 32)
                if not 0 < delta < (1 << 31) or not 0 < sequence_delta < (1 << 31):
                    continue
                # Weight G by the MCU sampling clock, not bridge arrival jitter.
                self.motion_time += delta/1000
                continuous = sequence_delta == 1 and delta <= 500
            else:
                self.motion_time += .001
            self.motion_previous = clock, seq, boot
            values = (*g, math.hypot(*g[:2]))
            for name, value in zip(G_NAMES, values):
                self.g[name].add(value, self.motion_time, boot, .5, continuous)

    def snapshot(self, now=None):
        now = time.monotonic() if now is None else now
        return {'id': self.id, 'started_at': self.started_at,
                'elapsed_s': max(0, now-self.started),
                'motion_started_at': self.motion_started_at,
                'vehicle': {name: item.snapshot() for name, item in self.vehicle.items()
                            if item.count or name in ('speedKph','rpm','coolantC','iatC','ambientC','throttlePct','fuelPct','batteryV')},
                'g': {name: item.snapshot() for name, item in self.g.items()}}
