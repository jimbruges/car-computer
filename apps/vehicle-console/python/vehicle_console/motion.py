"""Validate MCU batches and measure acceleration relative to stationary calibration.

Raw accelerometer units are g, gyro units degrees/s. This is not a GNSS timer or
an inertial navigation solution; changing vehicle tilt leaks gravity into results.
"""
from collections import deque
import math
import statistics
import time

from .signals import finite

MODULO = 1 << 32


def validate_axes(axes):
    if not isinstance(axes, list) or len(axes) != 3 or any(type(x) is not int for x in axes):
        raise ValueError("Axes must be three signed axis numbers")
    if {abs(x) for x in axes} != {1, 2, 3}:
        raise ValueError("Forward, Left and Up must each use a different sensor axis (X, Y, Z)")
    # These are independent acceleration display channels. Allow sign inversion
    # without imposing an orientation frame; gyro values remain in raw MCU axes.
    return axes


class Motion:
    def __init__(self, axes=None, calibration=None):
        self.axes = validate_axes(axes or [1, 2, 3])
        self.boot = None
        self.sequence = None
        self.observed = None
        self.clock = None
        self.last = None
        self.history = deque(maxlen=2500)
        self.trace = deque(maxlen=300)
        self.calibration = self.saved_calibration(calibration)
        self.calibrating = False
        self.calibration_error = None
        self.gaps = 0
        self.dropped = 0
        self.available = False
        self.invalid_batches = 0

    def saved_calibration(self, calibration):
        """An offset belongs to the fixed mounting, not an MCU boot counter."""
        if not isinstance(calibration, dict):
            return None
        offset = calibration.get('offset_g')
        if (calibration.get('method') != 'stationary-offset' or calibration.get('axes') != self.axes or
                not isinstance(offset, list) or len(offset) != 3 or not all(finite(x) for x in offset) or
                not .75 <= math.sqrt(sum(x*x for x in offset)) <= 1.25 or
                not finite(calibration.get('calibrated_at')) or calibration['calibrated_at'] <= 0 or
                type(calibration.get('sample_count')) is not int or calibration['sample_count'] < 80):
            return None
        return {key: calibration[key][:] if isinstance(calibration[key], list) else calibration[key]
                for key in ('offset_g', 'axes', 'calibrated_at', 'method', 'sample_count')}

    def set_axes(self, axes):
        self.axes = validate_axes(axes)
        self.calibration = None
        self.calibrating = False
        self.calibration_error = None
        self.trace.clear()

    def request_calibration(self):
        self.calibrating = True
        self.calibration_error = None
        # Collect new samples after the request, never calibrate old data.
        self.calibration_start = time.monotonic()

    def _calibrate(self, now):
        samples = [s for s in self.history if s["observed"] >= self.calibration_start]
        if not samples or now - self.calibration_start < 2:
            return
        self.calibrating = False
        if len(samples) < 80 or now - samples[-1]["observed"] > .3:
            self.calibration_error = "Not enough fresh motion samples. Check the sensor."
            return
        means = [statistics.mean(s["raw_g"][i] for s in samples) for i in range(3)]
        spread = max(statistics.pstdev(s["raw_g"][i] for s in samples) for i in range(3))
        gyro = max(math.sqrt(sum(x * x for x in s["gyro_dps"])) for s in samples)
        if spread > .025 or gyro > 5 or not .75 <= math.sqrt(sum(x * x for x in means)) <= 1.25:
            self.calibration_error = "Keep the vehicle and mounted sensor stationary, then retry."
            return
        self.calibration = {"offset_g": means, "axes": self.axes[:], "calibrated_at": time.time(),
                            "method": "stationary-offset", "sample_count": len(samples)}
        self.trace.clear()

    def ingest(self, batch, now=None):
        now = time.monotonic() if now is None else now
        if not isinstance(batch, dict) or batch.get("v") != 1 or batch.get("source") != "modulino-movement":
            raise ValueError("Unsupported motion protocol")
        for key in ("boot", "clock_ms", "dropped"):
            if type(batch.get(key)) is not int or not 0 <= batch[key] < MODULO:
                raise ValueError("Invalid MCU clock or counter")
        rows = batch.get("samples")
        if type(batch.get("available")) is not bool or not isinstance(rows, list) or len(rows) > 32:
            raise ValueError("Invalid motion batch")
        checked = []
        for row in rows:
            if not isinstance(row, list) or len(row) != 8 or any(not finite(x) for x in row):
                raise ValueError("Malformed motion sample")
            if any(type(row[i]) is not int or not 0 <= row[i] < MODULO for i in (0, 1)):
                raise ValueError("Invalid sample clock")
            if any(abs(x) > 16 for x in row[2:5]) or any(abs(x) > 4000 for x in row[5:]):
                raise ValueError("Motion values out of range")
            age_ms = (batch["clock_ms"] - row[1]) % MODULO
            if age_ms > 2000:
                raise ValueError("Motion batch too old")
            checked.append((row, now - age_ms / 1000))
        if self.boot != batch["boot"]:
            self.boot, self.sequence, self.observed = batch["boot"], None, None
            self.clock = None
            self.last = None
            self.history.clear()
            self.trace.clear()
            self.calibrating = False
        self.available, self.dropped = batch["available"], batch["dropped"]
        accepted = []
        for row, observed in checked:
            seq, clock, *values = row
            if self.sequence is not None:
                delta = (seq - self.sequence) % MODULO
                if delta == 0 or delta >= MODULO // 2:
                    continue
            if self.clock is not None and self.sequence is not None:
                dt = (clock - self.clock) % MODULO
                if dt == 0 or dt >= MODULO // 2:
                    continue
            if self.sequence is not None:
                self.gaps += (seq - self.sequence) % MODULO - 1
            self.sequence, self.clock, self.observed = seq, clock, observed
            raw, gyro = values[:3], values[3:]
            relative = None
            if self.calibration is not None:
                offset = self.calibration["offset_g"]
                relative = [(raw[abs(axis) - 1] - offset[abs(axis) - 1]) * (1 if axis > 0 else -1)
                            for axis in self.axes]
            sample = {"boot": self.boot, "seq": seq, "mcu_ms": clock, "observed": observed,
                      "raw_g": raw, "gyro_dps": gyro, "relative_g": relative,
                      "clipped": any(abs(x) >= 3.95 for x in raw)}
            self.last = sample
            self.history.append(sample)
            accepted.append(sample)
            if relative:
                self.trace.append({"t": observed, "forward": relative[0], "left": relative[1]})
        if self.calibrating:
            self._calibrate(now)
        return accepted

    def snapshot(self, now=None):
        now = time.monotonic() if now is None else now
        fresh = self.available and self.observed is not None and 0 <= now - self.observed <= .5
        recent = [s for s in self.history if 0 <= now - s["observed"] <= 2]
        span_ms = ((recent[-1]["mcu_ms"] - recent[0]["mcu_ms"]) % MODULO) if len(recent) > 1 else 0
        rate = (len(recent) - 1) * 1000 / span_ms if 0 < span_ms < MODULO // 2 else None
        if self.calibrating and now - self.calibration_start > 3:
            self.calibrating = False
            self.calibration_error = "No fresh motion samples. Check the sensor."
        return {"fresh": fresh, "available": self.available, "rate_hz": round(rate, 1) if rate else None,
                "raw_g": self.last["raw_g"] if fresh else None,
                "mapped_raw_g": [self.last["raw_g"][abs(axis)-1] * (1 if axis > 0 else -1)
                                 for axis in self.axes] if fresh else None,
                "gyro_dps": self.last["gyro_dps"] if fresh else None,
                "relative_g": [(self.last['raw_g'][abs(axis)-1]-self.calibration['offset_g'][abs(axis)-1]) * (1 if axis>0 else -1)
                               for axis in self.axes] if fresh and self.calibration else None,
                "clipped": self.last["clipped"] if fresh else False,
                "calibration": self.calibration, "calibrating": self.calibrating,
                "calibration_error": self.calibration_error, "axes": self.axes,
                "gaps": self.gaps, "mcu_dropped": self.dropped, "invalid_batches": self.invalid_batches,
                "trace": [p for p in self.trace if 0 <= now - p["t"] <= 10] if fresh else []}
