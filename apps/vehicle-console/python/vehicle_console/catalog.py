"""Packaged metric metadata shared with the host's Mode 01 decoder.

The JSON lives inside the standalone App Lab package so replicated boards and
Python-only imports use the same IDs, units, precision and graph ranges.
"""
import json
from pathlib import Path

OBD_CATALOG = json.loads((Path(__file__).parent / 'resources/obd-mode01.json').read_text())
OBD_FIELDS = {field['id']: {**field, 'pid': '01' + pid['pid']}
              for pid in OBD_CATALOG['pids'] for field in pid['fields']}
BASE_ORDER = ('speedKph', 'rpm', 'coolantC', 'iatC', 'throttlePct', 'batteryV', 'fuelPct', 'ambientC', 'gear')
FIELD_METADATA = {field: OBD_FIELDS[field] for field in BASE_ORDER if field in OBD_FIELDS}
FIELD_METADATA['gear'] = {'id': 'gear', 'label': 'Gear', 'unit': '', 'digits': 0,
                          'group': 'Vehicle', 'scale': [0, 10], 'summary': False}
FIELD_METADATA.update({key: value for key, value in OBD_FIELDS.items() if key not in FIELD_METADATA})
