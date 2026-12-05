"""Data-driven, numeric Mode 01 decoders; no arbitrary ECU requests or eval.

Every metric uses the same packaged catalog as App Lab. Multi-value oxygen and
status PIDs are decoded once, then fan out to independently named readings.
"""
import json
from pathlib import Path

CATALOG_PATH = Path(__file__).resolve().parents[1] / 'apps/vehicle-console/python/vehicle_console/resources/obd-mode01.json'
CATALOG = json.loads(CATALOG_PATH.read_text())
PID_DEFINITIONS = {int(item['pid'], 16): item for item in CATALOG['pids']}
FIELDS = tuple(field['id'] for item in CATALOG['pids'] for field in item['fields'])


def bounded_raw(records, budget=16384):
    """Keep recent raw evidence within the existing private-socket budget."""
    while records and len(json.dumps(records, ensure_ascii=True, separators=(',', ':')).encode()) > budget:
        records.pop(next(iter(records)))
    return records


def field_value(data, field):
    decoder = field['decoder']
    start, count = decoder['start'], decoder['count']
    raw = int.from_bytes(data[start:start + count], 'big', signed=decoder.get('signed', False))
    if raw in decoder.get('missing', ()) or 'allowed' in decoder and raw not in decoder['allowed']:
        return None
    if 'mask' in decoder:
        raw = (raw & decoder['mask']) >> decoder.get('shift', 0)
    return raw * decoder['factor'] / decoder['divisor'] + decoder['offset']
