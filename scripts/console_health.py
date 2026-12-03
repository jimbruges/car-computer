"""Bounded HTTP readiness check shared by startup and the native window."""
import json
from urllib.request import urlopen


def console_ready(timeout=1):
    try:
        with urlopen("http://127.0.0.1:7000/api/state", timeout=timeout) as response:
            body = response.read(128 * 1024 + 1)
            if response.status != 200 or len(body) > 128 * 1024:
                return False
            state = json.loads(body)
        return (isinstance(state, dict) and state.get("schema") == 1
                and all(isinstance(state.get(key), dict) for key in ("motion", "signals", "sources")))
    except (OSError, ValueError, TypeError):
        return False
