"""Source adapters. Hardware APIs stay out of the UI and processing layers."""
import json
import socket
import time

from .signals import finite, UNITS


class HostClient:
    def __init__(self, path):
        self.path = str(path)

    def request(self, operation, payload=None):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(2)
            connection.connect(self.path)
            request = {"op": operation}
            if payload is not None:
                request["payload"] = payload
            connection.sendall((json.dumps(request) + "\n").encode())
            with connection.makefile("rb") as stream:
                line = stream.readline(128 * 1024 + 1)
            if len(line) > 128 * 1024 or not line.endswith(b"\n"):
                raise ValueError("Invalid host response")
            reply = json.loads(line)
            if reply.get("ok") is not True:
                raise ValueError(reply.get("error", "Host operation unavailable"))
            return reply["data"]


def ingest_obd(signals, snapshot, now=None, wall=None):
    now = time.monotonic() if now is None else now
    wall = time.time() if wall is None else wall
    if not isinstance(snapshot, dict) or snapshot.get("obd_connected") is not True:
        return
    updated = snapshot.get("updated_at")
    if not finite(updated) or not 0 <= wall - updated <= 15:
        return
    elapsed = wall - updated
    values = snapshot.get("telemetry", {})
    ages = snapshot.get("field_ages", {})
    if not isinstance(values, dict) or not isinstance(ages, dict):
        return
    for name in UNITS:
        age = ages.get(name)
        if finite(age) and 0 <= age + elapsed <= 15:
            # Host and container share the kernel monotonic clock. Preserve the
            # original sample time rather than retimestamping repeated snapshots.
            observed = snapshot.get("field_observed", {}).get(name)
            if not finite(observed) or not 0 <= now - observed <= 15:
                observed = now - age - elapsed
            signals.update(name, values.get(name), "bluetooth-obd", observed, 15)


def gps_fix(snapshot, now=None, wall=None):
    """Explicit external GPS producer; projection is not a phone location API."""
    now = time.monotonic() if now is None else now
    wall = time.time() if wall is None else wall
    gps = (snapshot or {}).get('telemetry', {}).get('gps')
    if not isinstance(gps, dict):
        return None
    lat, lng, ts = (gps.get(key) for key in ('lat', 'lng', 'fixTs'))
    if not all(finite(x) for x in (lat, lng, ts)) or not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return None
    age = wall - ts / 1000
    if not 0 <= age <= 2:
        return None
    result = {'lat':lat, 'lng':lng, 'observed':now-age, 'fixTs':ts, 'source':'external-gps'}
    for key, low, high in [('speedMs',0,150), ('accuracyM',0,10000), ('heading',0,360)]:
        value=gps.get(key)
        if finite(value) and low <= value <= high:
            result[key]=value
    return result


def ingest_can(signals, batch, now=None):
    """Reserved RouterBridge contract for decoded CAN signals, not raw CAN writes."""
    now = time.monotonic() if now is None else now
    if not isinstance(batch, dict) or batch.get("v") != 1 or batch.get("source") != "mcu-can":
        raise ValueError("Unsupported CAN signal protocol")
    values, ages = batch.get("values"), batch.get("ages_ms")
    if not isinstance(values, dict) or not isinstance(ages, dict) or len(values) > 32:
        raise ValueError("Malformed CAN signal batch")
    ttl = batch.get("ttl_ms", 500)
    if not finite(ttl) or not 50 <= ttl <= 15000:
        raise ValueError("Invalid CAN freshness limit")
    checked = []
    for name, value in values.items():
        age = ages.get(name)
        if name not in UNITS or not finite(value) or not finite(age) or not 0 <= age <= ttl:
            raise ValueError("Invalid CAN signal")
        checked.append((name, value, age))
    for name, value, age in checked:
        signals.update(name, value, "mcu-can", now - age / 1000, ttl / 1000)
