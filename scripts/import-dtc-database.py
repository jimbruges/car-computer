#!/usr/bin/env python3
"""Build the bundled offline reference. Requires PyYAML only at import time."""
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

import yaml

ROOT = Path(__file__).resolve().parents[1]
REVISION = '9ba1ffa095f3140d9e21b985b322ddea3134bb60'
BASE = f'https://raw.githubusercontent.com/foerbsnavi/obdex/{REVISION}/'
FAMILIES = ('P0', 'P2', 'P3', 'B0', 'C0', 'U0', 'U3')


def main():
    output = ROOT / 'carcomputer/data'
    output.mkdir(exist_ok=True)
    codes, hashes = {}, {}
    for family in FAMILIES:
        filename = f'data/generic/{family}xxx_enriched.yaml'
        with urlopen(BASE+filename, timeout=60) as response:
            raw = response.read()
        hashes[filename] = hashlib.sha256(raw).hexdigest()
        for item in yaml.safe_load(raw):
            title = item.get('title', {}).get('en', '').strip()
            if not title or 'reserved' in title.lower() or 'not assigned' in title.lower():
                continue
            description = item.get('description', {}).get('en', '').strip()
            codes[item['code']] = {'title': title, 'description': description}
    with urlopen(BASE+'LICENSE-DATA', timeout=20) as response:
        (output / 'OBDEX-LICENSE.txt').write_bytes(response.read())
    (output / 'dtc.json').write_text(json.dumps(codes, ensure_ascii=False, separators=(',', ':'))+'\n')
    (output / 'dtc-source.json').write_text(json.dumps({
        'project': 'OBDex', 'repository': 'https://github.com/foerbsnavi/obdex',
        'revision': REVISION, 'license': 'CC0-1.0', 'entries': len(codes),
        'sha256': hashes}, indent=2)+'\n')
    print(f'Bundled {len(codes)} assigned generic codes; no runtime download required.')


if __name__ == '__main__':
    main()
