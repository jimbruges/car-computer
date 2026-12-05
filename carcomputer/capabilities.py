"""Persist advertised PID support separately from actual successful observations."""
import copy
import json
import time

from .pids import PID_DEFINITIONS, bounded_raw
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
        # Expanding the decoder catalog must also expand disconnected profiles.
        # A previously retained mask can establish support for newly added PIDs;
        # old history alone remains observation evidence, never a support mask.
        for profile in self.profiles.values():
            for field, item in self.empty()['fields'].items():
                if field not in profile.get('fields', {}):
                    if profile.get('support_known'):
                        item['supported'] = int(item['pid'][2:], 16) in profile.get('supported_pids', [])
                        item['status'] = 'waiting' if item['supported'] else 'unsupported'
                    profile.setdefault('fields', {})[field] = item
            profile['raw_only_pids'] = [f'01{pid:02X}' for pid in profile.get('supported_pids', [])
                                        if pid % 32 and pid not in PID_DEFINITIONS]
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
                           for pid, definition in PID_DEFINITIONS.items()
                           for field in (item['id'] for item in definition['fields'])}, 'raw_only_pids': [], 'raw_pids': {}}

    def select(self, mac):
        self.selected = mac

    def connected(self, available):
        supported = sorted(available)
        previous = self.profiles.get(self.selected, {})
        same = not previous.get('support_known') or previous.get('supported_pids') == supported
        profile = self.empty()
        profile.update(support_known=True, supported_pids=supported, checked_at=time.time())
        if same:
            profile['raw_pids'] = previous.get('raw_pids', {}).copy()
        profile['raw_only_pids'] = [f'01{pid:02X}' for pid in supported if pid % 32 and pid not in PID_DEFINITIONS]
        for pid, definition in PID_DEFINITIONS.items():
            for field in (entry['id'] for entry in definition['fields']):
                item = profile['fields'][field]
                item['supported'] = pid in available
                if same and pid in available:
                    item['last_seen'] = previous.get('fields', {}).get(field, {}).get('last_seen')
                item['status'] = 'waiting' if pid in available else 'unsupported'
        self.profiles[self.selected] = profile
        self.save()

    def reading(self, pid, accepted, evidence=None):
        profile = self.profiles.get(self.selected)
        if not profile:
            return
        if evidence is not None:
            profile.setdefault('raw_pids', {}).pop(f'01{pid:02X}', None)
            profile.setdefault('raw_pids', {})[f'01{pid:02X}'] = copy.deepcopy(evidence)
            bounded_raw(profile['raw_pids'])
        for entry in PID_DEFINITIONS.get(pid, {}).get('fields', []):
            field = entry['id']
            valid = accepted if isinstance(accepted, bool) else field in accepted
            item = profile['fields'][field]
            item['status'] = 'valid' if valid else 'no-valid-response'
            if valid:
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
