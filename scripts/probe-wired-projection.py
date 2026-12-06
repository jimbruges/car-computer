#!/usr/bin/env python3
"""Report USB host/enumeration and LIVI accessory progress without phone IDs.

Read-only; run on the UNO Q before and after connecting an OTG adapter/phone.
No USB role, projection setting or service is changed.
"""
import json
import os
from pathlib import Path
import re
import subprocess


def read(path):
    try:
        return Path(path).read_text().strip()
    except (OSError, UnicodeError):
        return None


def tail(path):
    try:
        with Path(path).open('rb') as stream:
            stream.seek(0, 2)
            stream.seek(max(0, stream.tell() - 65536))
            return stream.read().decode('utf-8', errors='replace').splitlines()
    except OSError:
        return []


def usb_devices():
    result = []
    for path in sorted(Path('/sys/bus/usb/devices').glob('*')):
        if not re.fullmatch(r'[0-9]+-[0-9]+(?:\.[0-9]+)*', path.name):
            continue
        vendor, product = read(path/'idVendor'), read(path/'idProduct')
        if not vendor or not product:
            continue
        result.append({'port': path.name, 'vendor': vendor, 'product': product,
                       'class': read(path/'bDeviceClass'), 'speed_mbps': read(path/'speed')})
    return result


def accessory_progress(lines):
    counts = {'watcher': 0, 'candidate': 0, 'requested': 0, 'accessory': 0, 'error': 0}
    latest = None
    for line in lines:
        if '[aa-usb]' not in line:
            continue
        # Report fixed categories only; native log lines include phone serials.
        if 'watching for phones' in line:
            phase = 'watcher'
        elif 'phone candidate' in line:
            phase = 'candidate'
        elif 'accessory mode requested' in line:
            phase = 'requested'
        elif 'accessory up' in line:
            phase = 'accessory'
        elif ': aoap:' in line:
            phase = 'error'
        else:
            continue
        counts[phase] += 1
        latest = phase
    return {'tail_counts': counts, 'latest_phase': latest}


def probe():
    units = ('ssh.service', 'adbd.service', 'unoq-car-display.service')
    services = {}
    for unit in units:
        try:
            status = subprocess.run(['systemctl', 'is-active', unit], text=True,
                                    capture_output=True, timeout=3)
            services[unit] = status.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            services[unit] = 'unknown'
    log = Path.home()/'.config/LIVI/log'
    return {
        'boot_id': read('/proc/sys/kernel/random/boot_id'),
        'uptime_seconds': (read('/proc/uptime') or '').split(' ')[0],
        'usb_role': read('/sys/class/usb_role/4e00000.usb-role-switch/role'),
        'data_role': read('/sys/class/typec/port0/data_role'),
        'power_role': read('/sys/class/typec/port0/power_role'),
        'usb_devices': usb_devices(),
        'services': services,
        'android_auto_usb': accessory_progress(tail(log/'LIVI.log')),
        'network_ssh': bool(os.environ.get('SSH_CONNECTION')),
    }


if __name__ == '__main__':
    print(json.dumps(probe(), indent=2))
