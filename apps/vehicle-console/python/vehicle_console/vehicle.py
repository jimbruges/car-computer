"""One catalog for available instruments, saved layout and future decoded CAN."""
from .signals import UNITS
from .catalog import FIELD_METADATA

LABELS = {key: item['label'] for key, item in FIELD_METADATA.items()}
ORDER = tuple(LABELS)
DEFAULT = {'mode': 'auto', 'fields': ['speedKph', 'rpm', 'coolantC', 'iatC', 'throttlePct']}
RACE_DEFAULT = {'mode': 'auto', 'fields': ['speedKph', 'rpm', 'throttlePct', 'coolantC']}
RACE_ORDER = tuple(dict.fromkeys(('speedKph', 'rpm', 'throttlePct', 'coolantC', 'iatC', 'batteryV', 'fuelPct', 'ambientC', 'gear', *ORDER)))


def validate_layout(payload, maximum=6):
    if not isinstance(payload, dict) or set(payload) != {'mode', 'fields'}:
        raise ValueError('Choose automatic or custom instruments')
    fields = payload['fields']
    if payload['mode'] not in ('auto', 'custom') or not isinstance(fields, list) or not 1 <= len(fields) <= maximum:
        raise ValueError(f'Choose between one and {maximum} instruments')
    if any(not isinstance(f, str) or f not in LABELS for f in fields) or len(set(fields)) != len(fields):
        raise ValueError('Choose each instrument only once')
    return {'mode': payload['mode'], 'fields': fields.copy()}


def layout(settings, signals, profile, connected, seen, target='vehicle'):
    default, maximum, order = (RACE_DEFAULT, 4, RACE_ORDER) if target == 'race_instruments' else (DEFAULT, 6, ORDER)
    try:
        config = validate_layout(settings.get(target, default), maximum)
    except ValueError:
        config = validate_layout(default, maximum)
    items = []
    for field in ORDER:
        capability = (profile or {}).get('fields', {}).get(field, {})
        signal = signals[field]
        can = signal.get('fresh') and signal.get('source') == 'mcu-can'
        supported = capability.get('supported')
        observed = bool(capability.get('last_seen'))
        live = signal.get('fresh') is True
        available = can or live or field in seen or (observed and supported is not False and
                    (not connected or capability.get('status') != 'no-valid-response'))
        status = ('Live CAN' if can else 'Live OBD' if signal.get('fresh') else
                  'Not supported' if supported is False else
                  'No valid response' if connected and capability.get('status') == 'no-valid-response' else
                  'Seen in car log · waiting for reading' if observed and connected else
                  'Seen in car log' if observed else
                  'Advertised · awaiting reading' if supported else 'Not observed')
        items.append({'id': field, 'label': LABELS[field], 'unit': UNITS[field],
                      'available': bool(available), 'supported': supported, 'observed': observed,
                      'group': FIELD_METADATA[field]['group'],
                      'digits': FIELD_METADATA[field]['digits'], 'scale': FIELD_METADATA[field].get('scale', [0, 100]),
                      'summary': FIELD_METADATA[field].get('summary', False),
                      'format': FIELD_METADATA[field].get('format'), 'enum': FIELD_METADATA[field].get('enum'),
                      'last_seen': capability.get('last_seen'), 'status': status,
                      'pid': capability.get('pid')})
    available = {item['id'] for item in items if item['available'] and (item['summary'] or item['id']=='gear')}
    chosen = config['fields'] if config['mode'] == 'custom' else [field for field in order if field in available][:maximum]
    # Page one keeps the saved layout and old slot IDs. Further pages expose
    # all offered/observed values, including status and counters without means.
    offered = {item['id'] for item in items if item['available'] or item['supported'] is True}
    page_fields = list(dict.fromkeys([*chosen, *(field for field in order if field in offered)]))
    return {'mode': config['mode'], 'configured': config['fields'], 'fields': chosen,
            'page_fields': page_fields if target == 'vehicle' else chosen,
            'supported_pids': (profile or {}).get('supported_pids', []),
            'raw_only_pids': (profile or {}).get('raw_only_pids', []),
            'maximum': maximum,
            'catalog': items, 'connected': connected,
            'support_known': bool((profile or {}).get('support_known')),
            'checked_at': (profile or {}).get('checked_at'), 'last_seen': (profile or {}).get('last_seen')}
