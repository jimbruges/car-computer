#!/usr/bin/env python3
"""Fetch checksum-pinned Arduino library archives for an offline UNO Q sketch build."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def fetch(item):
    target = ROOT / "artifacts/mcu-libraries" / item["archiveFileName"]
    expected = item["checksum"].split(":", 1)[1]
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
        return
    data = urlopen(item["url"], timeout=30).read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Checksum mismatch: {item['name']}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    print(f"Verified {item['name']} {item['version']}")


if __name__ == "__main__":
    libraries = json.loads((ROOT / "firmware/vehicle-sensors/libraries.lock.json").read_text())["libraries"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fetch, libraries))
