#!/usr/bin/env python3
"""Report USB host/enumeration and LIVI accessory progress without phone IDs.

Read-only; run on the UNO Q before and after connecting an OTG adapter/phone.
No USB role, projection setting or service is changed.
"""
import argparse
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
                       'class': read(path/'bDeviceClass'), 'speed_mbps': read(path/'speed'),
                       'runtime_power_control': read(path/'power/control'),
                       'runtime_power_status': read(path/'power/runtime_status')})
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
        elif any(marker in line for marker in (': aoap:', ': reset:', ': restart:', ': open accessory:')):
            phase = 'error'
        else:
            continue
        counts[phase] += 1
        latest = phase
    return {'tail_counts': counts, 'latest_phase': latest}


def usb_incidents(lines):
    """Fixed categories only: native USB labels contain private phone IDs.

    Counts can overlap. A reset after session closure can be routine; a
    device-disconnected error proves device loss, not its physical cause.
    """
    counts = {name: 0 for name in ('session_closed', 'phone_unplugged', 'broken_pipe',
                                  'reset_failed', 'device_lost', 'accessory_setup_failed')}
    for line in lines:
        if '[aa-usb]' in line:
            counts['reset_failed'] += int(': reset:' in line or ': restart:' in line)
            counts['device_lost'] += int('device disconnected' in line or 'errno 19' in line)
            counts['accessory_setup_failed'] += int(': aoap:' in line or ': open accessory:' in line)
        elif '[aa-session]' in line and re.search(r'\bUSB:', line, re.I):
            counts['session_closed'] += int('closed (' in line)
            counts['phone_unplugged'] += int('closed (phone unplugged)' in line)
            counts['broken_pipe'] += int('closed (' in line and 'broken pipe' in line)
    return counts


def log_history(directory):
    # At most five 64 KiB tails. Existing rotated drive evidence survives a
    # clean current session without copying log text or any phone identity.
    names = ('LIVI.4.log', 'LIVI.3.log', 'LIVI.2.log', 'LIVI.1.log', 'LIVI.log')
    return [{'file': name, 'tail_limit_bytes': 65536,
             'accessory': accessory_progress(lines), 'incidents': usb_incidents(lines)}
            for name in names if (lines := tail(directory/name))]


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
        'usb_log_history': log_history(log),
        'network_ssh': bool(os.environ.get('SSH_CONNECTION')),
        'limits': 'Historical counts cover bounded log tails and may overlap. USB device loss '
                  'does not identify cable, power, phone or controller as its cause. '
                  'Accessory re-enumeration and some resets are normal during setup or teardown.',
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='save a private report at a new path')
    args = parser.parse_args()
    report = json.dumps(probe(), indent=2)+'\n'
    if args.output:
        with os.fdopen(os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as stream:
            stream.write(report)
        print(f'USB diagnostic report saved to {args.output}')
    else:
        print(report, end='')
