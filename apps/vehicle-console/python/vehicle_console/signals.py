"""Named signals with units, source priority and individual expiry."""
import math
import time

UNITS = {"speedKph": "km/h", "rpm": "rpm", "coolantC": "°C", "iatC": "°C",
         "ambientC": "°C", "throttlePct": "%", "fuelPct": "%", "batteryV": "V", "gear": ""}
PRIORITIES = {"mcu-can": 20, "bluetooth-obd": 10}


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


class Signals:
    def __init__(self):
        self.values = {}

    def update(self, name, value, source, observed, ttl):
        if name not in UNITS or source not in PRIORITIES or not finite(value):
            return False
        if not finite(observed) or not finite(ttl) or ttl <= 0:
            return False
        old = self.values.get((name, source))
        if old is None or observed >= old[1]:
            self.values[name, source] = value, observed, ttl
            return True
        return False

    def snapshot(self, now=None):
        now = time.monotonic() if now is None else now
        result = {}
        for name, unit in UNITS.items():
            candidates = [(PRIORITIES[source], source, value, observed) for (field, source),
                          (value, observed, ttl) in self.values.items()
                          if field == name and 0 <= now - observed <= ttl]
            if candidates:
                _, source, value, observed = max(candidates)
                result[name] = {"value": value, "unit": unit, "source": source,
                                "age_ms": round((now - observed) * 1000), "observed": observed, "fresh": True}
            else:
                result[name] = {"value": None, "unit": unit, "source": None,
                                "age_ms": None, "fresh": False}
        return result
