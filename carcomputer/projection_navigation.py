"""Small read-only view of the pinned LIVI navigation state for App Lab.

The IPC welcome also contains credentials and configuration. Never forward it,
arbitrary state keys, URLs, lane arrays or projection video to the web app.
"""
import base64
import binascii


def navigation(state):
    source = (state.get('sessions') or {}).get('active')
    if source not in ('androidauto', 'carplay'):
        return {'active': False, 'status': 'disconnected', 'source': None}
    raw = state.get('navigation') or {}
    if raw.get('active') is not True:
        return {'active': False, 'status': 'idle' if raw.get('active') is False else 'waiting',
                'source': source}
    result = {'active': True, 'status': 'active', 'source': source}
    for name, key in (('instruction', 'maneuverText'), ('road', 'roadName'),
                      ('after_road', 'afterRoadName'), ('destination', 'destinationName'),
                      ('distance', 'maneuverDistanceText'), ('remaining', 'destinationDistanceText'),
                      ('time_left', 'timeLeftText'), ('eta', 'etaText'), ('app', 'appName')):
        value = raw.get(key)
        if isinstance(value, str):
            # Bound payloads and discard controls; render only through textContent.
            result[name] = ' '.join(''.join(c if c.isprintable() else ' ' for c in value[:512]).split())[:160]
    image = raw.get('image')
    if isinstance(image, str) and 0 < len(image) <= 65536:
        try:
            data = base64.b64decode(image, validate=True)
            mime = ('image/png' if data.startswith(b'\x89PNG\r\n\x1a\n') else
                    'image/jpeg' if data.startswith(b'\xff\xd8\xff') else None)
            if mime:
                result['image'] = f'data:{mime};base64,{image}'
        except (ValueError, binascii.Error):
            pass
    return result
