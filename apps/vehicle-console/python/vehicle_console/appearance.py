"""Allowlisted app appearances. IDs match the offline UI catalog in themes.js."""
THEMES = frozenset({'renaultsport', 'renault-lcd', 'renault-night', 'arduino', 'rally', 'ice', 'dark', 'light'})
DEFAULT_THEME = 'renault-lcd'


def validate_theme(payload):
    if not isinstance(payload, dict) or set(payload) != {'theme'} or not isinstance(payload['theme'], str) or payload['theme'] not in THEMES:
        raise ValueError('Choose a Vehicle Console theme')
    return payload['theme']
