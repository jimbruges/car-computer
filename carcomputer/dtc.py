"""Offline reference descriptions; no model-generated diagnosis or repair claim."""
import functools
import json
import re
from pathlib import Path


@functools.lru_cache(maxsize=1)
def database():
    try:
        return json.loads((Path(__file__).parent / 'data/dtc.json').read_text())
    except (OSError, ValueError):
        return {}


def describe(code):
    if not isinstance(code, str) or not re.fullmatch('[PCBU][0-3][0-9A-F]{3}', code):
        raise ValueError('Invalid diagnostic code')
    item = database().get(code)
    if item:
        # Bound the private socket reply even when an ECU returns many codes.
        description = item.get('description', '')
        if len(description) > 1800:
            description = description[:1800].rsplit('. ', 1)[0]+'.'
        return {'title': item['title'], 'description': description, 'reference': 'OBDex · generic reference'}
    return {'title': 'Manufacturer-specific or unlisted code',
            'description': 'The exact meaning needs the vehicle manufacturer’s service information for this model and ECU. A generic lookup cannot reliably identify it.',
            'reference': 'Manufacturer service information required'}
