"""Local button feedback settings, independent of projection audio and theme."""
SOUNDS = frozenset({'off', 'soft', 'lcd', 'chime'})
DEFAULT_FEEDBACK = {'sound': 'soft', 'volume': 25}


def validate_feedback(payload):
    if (not isinstance(payload, dict) or set(payload) != {'sound', 'volume'}
            or not isinstance(payload['sound'], str) or payload['sound'] not in SOUNDS
            or type(payload['volume']) is not int or not 0 <= payload['volume'] <= 100):
        raise ValueError('Choose a button sound and volume from 0 to 100')
    return payload.copy()


def saved_feedback(settings):
    try:
        return validate_feedback(settings.get('feedback'))
    except ValueError:
        return DEFAULT_FEEDBACK.copy()
