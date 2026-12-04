"""One catalog for available instruments, saved layout and future decoded CAN."""
from .signals import UNITS

LABELS = {'speedKph': 'Speed', 'rpm': 'Engine', 'coolantC': 'Coolant',
          'iatC': 'Intake air', 'throttlePct': 'Throttle', 'batteryV': 'ECU voltage',
          'fuelPct': 'Fuel level', 'ambientC': 'Ambient air', 'gear': 'Gear'}
ORDER = tuple(LABELS)
DEFAULT = {'mode': 'auto', 'fields': ['speedKph', 'rpm', 'coolantC', 'iatC', 'throttlePct']}


def validate_layout(payload):
    if not isinstance(payload, dict) or set(payload) != {'mode', 'fields'}:
        raise ValueError('Choose automatic or custom Vehicle instruments')
    fields = payload['fields']
    if payload['mode'] not in ('auto', 'custom') or not isinstance(fields, list) or not 1 <= len(fields) <= 6:
        raise ValueError('Choose between one and six instruments')
    if any(not isinstance(f, str) or f not in LABELS for f in fields) or len(set(fields)) != len(fields):
        raise ValueError('Choose each instrument only once')
    return {'mode': payload['mode'], 'fields': fields.copy()}


def layout(settings, signals, profile, connected, seen):
    try:
        config = validate_layout(settings.get('vehicle', DEFAULT))
    except ValueError:
        config = validate_layout(DEFAULT)
    items = []
    for field in ORDER:
        capability = (profile or {}).get('fields', {}).get(field, {})
        signal = signals[field]
        can = signal.get('fresh') and signal.get('source') == 'mcu-can'
        supported = capability.get('supported')
        observed = bool(capability.get('last_seen'))
        available = can or (supported is not False and (observed or supported is True)) or field in seen
        status = ('Live CAN' if can else 'Live OBD' if signal.get('fresh') else
                  'Not supported' if supported is False else
                  'No valid response' if connected and capability.get('status') == 'no-valid-response' else
                  'Waiting for reading' if connected and supported else
                  'Seen in car log' if observed else 'Not observed')
        items.append({'id': field, 'label': LABELS[field], 'unit': UNITS[field],
                      'available': bool(available), 'supported': supported, 'observed': observed,
                      'last_seen': capability.get('last_seen'), 'status': status,
                      'pid': capability.get('pid')})
    chosen = config['fields'] if config['mode'] == 'custom' else [i['id'] for i in items if i['available']][:6]
    return {'mode': config['mode'], 'configured': config['fields'], 'fields': chosen,
            'catalog': items, 'connected': connected,
            'support_known': bool((profile or {}).get('support_known')),
            'checked_at': (profile or {}).get('checked_at'), 'last_seen': (profile or {}).get('last_seen')}
