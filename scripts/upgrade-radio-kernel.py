#!/usr/bin/env python3
# Managed by unoq-car-computer.
"""Prepare the tested Arduino radio kernel, retaining a counted boot and fallback.

Run on the UNO Q only. Preparation does not reboot; the temporary boot check
selects the old kernel/device trees if display, touch, audio or WebUI fail.
The official .deb is supplied explicitly; newer kernels are never downgraded.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tarfile
import time
from urllib.request import urlopen

KERNEL = '7.0.14-arduino1+'
SHA256 = 'c155f95ad39e69800ded3ba0f52e8bd7654d5f03f8e4875d7016a6d7a486f7d3'
STATE = Path('/var/lib/unoq-car-computer/radio-kernel')
EFI = Path('/boot/efi')
UNIT = 'unoq-radio-kernel-check.service'
INSTALLED = Path('/usr/local/lib/unoq-car-computer/upgrade-radio-kernel.py')
UNIT_FILE = Path('/etc/systemd/system')/UNIT


def boot_default(text, entry):
    if not re.fullmatch(r'[a-zA-Z0-9.+_-]+(?:\.conf|\*)', entry):
        raise ValueError('Invalid boot entry')
    if re.search(r'(?m)^default\s+', text):
        return re.sub(r'(?m)^default\s+.*$', 'default '+entry, text)
    return text.rstrip()+'\ndefault '+entry+'\n'


def busy(state):
    race = state.get('race') or {}
    return bool(state.get('recording', {}).get('active') or
                state.get('vehicle_recording', {}).get('active') or
                race.get('launch', {}).get('status') in ('armed','running') or
                race.get('laps', {}).get('active'))


def app_state():
    with urlopen('http://127.0.0.1:7000/api/state',timeout=2) as response:
        return json.load(response)


def rollback():
    manifest = json.loads((STATE/'manifest.json').read_text())
    entry = manifest['fallback_entry']
    if not (EFI/'loader/entries'/entry).is_file():
        raise ValueError('Retained fallback boot entry is missing')
    (EFI/'loader/loader.conf').write_text(boot_default((STATE/'loader.conf').read_text(),entry))
    with tarfile.open(STATE/'device-tree-before.tar.gz','r:gz') as archive:
        archive.extractall(EFI,filter='data')
    subprocess.run(['sync'],check=True)


def check():
    running = subprocess.check_output(['uname','-r'],text=True).strip()
    if running != KERNEL:
        manifest = json.loads((STATE/'manifest.json').read_text())
        if running == manifest['old_kernel']:
            # Boot counting can fall back before the new kernel ever reaches
            # this guard. Its package still replaced the shared device trees.
            rollback()
            (STATE/'health.json').write_text(json.dumps({'ok':False,'action':'boot-count-fallback-device-trees-restored'}))
            subprocess.run(['systemctl','disable',UNIT],check=True)
            subprocess.run(['systemctl','reboot'],check=True)
        return
    checks = {}
    deadline = time.monotonic()+90
    while time.monotonic() < deadline:
        checks = health_checks()
        if all(checks.values()):
            (STATE/'health.json').write_text(json.dumps({'ok':True,'checks':checks}))
            subprocess.run(['systemctl','disable',UNIT],check=True)
            print('Radio kernel passed display, touch, soundcard and WebUI checks')
            return
        time.sleep(1)
    rollback()
    (STATE/'health.json').write_text(json.dumps({'ok':False,'checks':checks,'action':'reboot-to-retained-kernel'}))
    subprocess.run(['systemctl','reboot'],check=True)


def health_checks():
    # A missing driver also means its proc/sys files may not exist. Treat that
    # as an unhealthy boot instead of exiting the guard before rollback.
    probes = {
        'display': lambda: any(p.read_text().strip() == 'connected' for p in Path('/sys/class/drm').glob('card*-DSI-1/status')),
        'soundcard': lambda: 'Arduino-Imola' in Path('/proc/asound/cards').read_text(),
        'touch': lambda: 'Goodix Capacitive TouchScreen' in Path('/proc/bus/input/devices').read_text(),
        'app': lambda: app_state().get('schema') == 1,
    }
    result = {}
    for name, probe in probes.items():
        try: result[name] = bool(probe())
        except (OSError,ValueError): result[name] = False
    return result


def prepare(package):
    old = subprocess.check_output(['uname','-r'],text=True).strip()
    if not re.fullmatch(r'7\.0\.0-[a-zA-Z0-9]+',old):
        raise ValueError('This comparison targets Arduino 7.0.0 only; the installed kernel was left unchanged')
    compatible = Path('/sys/firmware/devicetree/base/sound/compatible')
    if not compatible.is_file() or b'qcom,qrb2210-sndcard' not in compatible.read_bytes().split(b'\0'):
        raise ValueError('Expected the UNO Q onboard sound device tree')
    if busy(app_state()): raise ValueError('Stop recording and race timers before preparing a kernel boot')
    if hashlib.sha256(package.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Official kernel package checksum mismatch')
    machine = Path('/etc/machine-id').read_text().strip()
    fallback = f'{machine}-{old}.conf'
    entries = EFI/'loader/entries'
    if not (entries/fallback).is_file(): raise ValueError('Retained kernel boot entry is unavailable')
    if STATE.exists(): raise ValueError('A saved radio kernel comparison exists; inspect it before another installation')
    if UNIT_FILE.exists() or UNIT_FILE.is_symlink():
        raise ValueError('Existing kernel check service needs inspection; kernel was left unchanged')
    if INSTALLED.is_symlink() or INSTALLED.exists():
        raise ValueError('Existing kernel check script needs inspection; kernel was left unchanged')
    STATE.mkdir(parents=True,mode=0o700)
    shutil.copy2(EFI/'loader/loader.conf',STATE/'loader.conf')
    with tarfile.open(STATE/'device-tree-before.tar.gz','w:gz',compresslevel=1) as archive:
        archive.add(EFI/'dtb',arcname='dtb')
    manifest = {'old_kernel':old,'new_kernel':KERNEL,'fallback_entry':fallback,
                'stable_entry':f'{machine}-{KERNEL}.conf'}
    (STATE/'manifest.json').write_text(json.dumps(manifest))
    (EFI/'loader/loader.conf').write_text(boot_default((STATE/'loader.conf').read_text(),fallback))
    try:
        subprocess.run(['dpkg','--install',str(package.resolve())],check=True)
        subprocess.run(['arduino-linux-config','hw','reload'],check=True)
        entry = entries/manifest['stable_entry']
        if not entry.is_file(): raise ValueError('New boot entry unavailable')
        entry.write_text(re.sub(r'(?m)^(options\s+.+)$',r'\1 panic=30',entry.read_text()))
        counted = entry.with_name(entry.stem+'+1.conf')
        entry.rename(counted)
        INSTALLED.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(__file__,INSTALLED); INSTALLED.chmod(0o755)
        UNIT_FILE.write_text(f'''# Managed by unoq-car-computer.
[Unit]
Description=Check UNO Q radio kernel trial hardware
After=network.target unoq-car-display.service
Before=boot-complete.target

[Service]
Type=oneshot
TimeoutStartSec=150
ExecStart=/usr/bin/python3 {INSTALLED} check

[Install]
WantedBy=multi-user.target boot-complete.target
''')
        subprocess.run(['systemctl','daemon-reload'],check=True)
        subprocess.run(['systemctl','enable',UNIT],check=True)
        # Boot counting also works when the board's EFI variables are read-only.
        (EFI/'loader/loader.conf').write_text(boot_default((STATE/'loader.conf').read_text(),machine+'-*'))
        subprocess.run(['sync'],check=True)
    except (OSError,ValueError,subprocess.CalledProcessError):
        # Package hooks can replace device trees or change the loader even if
        # installation fails. Restore both before returning an error.
        rollback()
        if UNIT_FILE.exists():
            subprocess.run(['systemctl','disable',UNIT],check=False)
        raise
    print('Prepared one counted boot. Reboot the UNO Q when ready; the former kernel and device trees are retained.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=('prepare','check','rollback'))
    parser.add_argument('--package',type=Path,help='verified official linux-image-7.0.14-arduino1+ .deb')
    args = parser.parse_args()
    if platform.system() != 'Linux' or platform.machine() != 'aarch64' or os.getuid() != 0:
        raise SystemExit('Run as root on the UNO Q only; host root is not used')
    if args.operation == 'prepare':
        if not args.package: parser.error('prepare requires --package')
        prepare(args.package)
    elif args.operation == 'check': check()
    else:
        if busy(app_state()): raise ValueError('Stop recording and timers before selecting the fallback')
        rollback(); print('Retained kernel and device trees selected. Reboot the UNO Q when ready.')


if __name__ == '__main__':
    try: main()
    except (OSError,ValueError,subprocess.CalledProcessError) as error: raise SystemExit(str(error))
