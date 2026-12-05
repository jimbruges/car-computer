"""Console observations of codes, explicitly separate from ECU occurrence time."""
import json
from pathlib import Path

from .state import atomic_json


class FaultHistory:
    def __init__(self, path):
        self.path = Path(path) if path else None
        try:
            self.records = json.loads(self.path.read_text()) if self.path else {}
        except (OSError, ValueError):
            self.records = {}
        if not isinstance(self.records, dict): self.records = {}

    def observe(self, report, previous=None):
        identity = report.get('obd_address') or 'unknown'
        records = self.records.setdefault(identity, {})
        timestamp = report['scanned_at']
        observations = {}
        for kind, group in report.get('codes', {}).items():
            if group.get('status') != 'ok': continue
            present = set(group.get('values') or [])
            for code in present:
                key = kind+':'+code
                old = records.get(key)
                if not old:
                    was_present = previous and previous.get('obd_address') == identity and code in (
                        previous.get('codes', {}).get(kind, {}).get('values') or [])
                    first = previous['scanned_at'] if was_present else timestamp
                    old = {'first_observed_at':first, 'observations':0}
                item = {**old, 'last_observed_at':timestamp, 'present':True,
                        'observations':old.get('observations', 0)+1}
                records[key] = item
                observations.setdefault(code, {})[kind] = item.copy()
            for key, item in records.items():
                if key.startswith(kind+':') and key.split(':',1)[1] not in present and item.get('present'):
                    item.update(present=False, last_absent_at=timestamp)
        # Bound local history; never expose another adapter's observations.
        records = dict(sorted(records.items(), key=lambda pair:pair[1].get('last_observed_at',0))[-512:])
        self.records[identity] = records
        self.records = dict(list(self.records.items())[-16:])
        if self.path: atomic_json(self.path, self.records)
        report['observations'] = observations
        return report
