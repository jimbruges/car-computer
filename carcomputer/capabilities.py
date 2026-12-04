"""Persist advertised PID support separately from actual successful observations."""
import copy
import json
import time

from .elm import PIDS
from .state import atomic_json


class Capabilities:
    def __init__(self, directory, history):
        self.path = directory / 'obd-profiles.json'
        try:
            self.profiles = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.profiles = {}
        if not isinstance(self.profiles, dict):
            self.profiles = {}
        # Older versions logged decoded snapshots but did not retain support masks.
        # Migrate only successful readings, never infer "unsupported" from absence.
        if not self.profiles:
            for (raw,) in history.execute('SELECT payload FROM samples ORDER BY id'):
                try:
                    sample = json.loads(raw)
                    mac = sample.get('obd_address')
                    if not mac or not sample.get('obd_connected'):
                        continue
                    profile = self.profiles.setdefault(mac, self.empty())
                    for field in profile['fields']:
                        value = sample.get('telemetry', {}).get(field)
                        if type(value) in (int, float):
                            profile['fields'][field]['last_seen'] = sample['updated_at']
                            profile['last_seen'] = sample['updated_at']
                except (ValueError, KeyError, TypeError):
                    continue
            self.save()
        self.selected = ''
        self.next_save = 0

    @staticmethod
    def empty():
        return {'support_known': False, 'supported_pids': [], 'last_seen': None,
                'fields': {field: {'pid': f'01{pid:02X}', 'supported': None,
                                   'last_seen': None, 'status': 'unobserved'}
                           for pid, (field, _, _) in PIDS.items()}}

    def select(self, mac):
        self.selected = mac

    def connected(self, available):
        supported = sorted(available)
        previous = self.profiles.get(self.selected, {})
        same = not previous.get('support_known') or previous.get('supported_pids') == supported
        profile = self.empty()
        profile.update(support_known=True, supported_pids=supported, checked_at=time.time())
        for pid, (field, _, _) in PIDS.items():
            item = profile['fields'][field]
            item['supported'] = pid in available
            if same and pid in available:
                item['last_seen'] = previous.get('fields', {}).get(field, {}).get('last_seen')
            item['status'] = 'waiting' if pid in available else 'unsupported'
        self.profiles[self.selected] = profile
        self.save()

    def reading(self, pid, accepted):
        profile = self.profiles.get(self.selected)
        if not profile:
            return
        field = PIDS[pid][0]
        item = profile['fields'][field]
        item['status'] = 'valid' if accepted else 'no-valid-response'
        if accepted:
            item['last_seen'] = profile['last_seen'] = time.time()
        if time.monotonic() >= self.next_save:
            self.save()
            self.next_save = time.monotonic() + 10

    def snapshot(self):
        return copy.deepcopy(self.profiles.get(self.selected))

    def save(self):
        # Adapter identity is not a VIN: these describe the last vehicle seen on it.
        if len(self.profiles) > 8:
            self.profiles = dict(sorted(self.profiles.items(), key=lambda x: x[1].get('last_seen') or 0)[-8:])
        atomic_json(self.path, self.profiles)
