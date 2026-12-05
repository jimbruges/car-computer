#!/usr/bin/env python3
# Managed by unoq-car-computer.
"""Use the UNO Q's supported CPU performance governor while LIVI runs.

Thermal limits and clock limits remain under the kernel's control. Stopping
the service restores the previous governors. Install/apply on the board only.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import subprocess

UNIT = '''# Managed by unoq-car-computer.
[Unit]
Description=UNO Q CPU scheduling for projection
Before=unoq-car-display.service
PartOf=unoq-car-display.service

[Service]
Type=oneshot
ExecStart=/usr/local/lib/unoq-car-computer/projection-performance.py start
ExecStopPost=/usr/local/lib/unoq-car-computer/projection-performance.py stop
RemainAfterExit=yes

[Install]
WantedBy=unoq-car-display.service
'''


def governors(root=Path('/'), restore=False):
    compatible = root/'sys/firmware/devicetree/base/sound/compatible'
    if not compatible.is_file() or b'qcom,qrb2210-sndcard' not in compatible.read_bytes().split(b'\0'):
        raise ValueError('Expected the UNO Q onboard device tree')
    directory = root/'sys/devices/system/cpu/cpufreq'
    backup = root/'run/unoq-projection-cpu.json'
    policies = {p.name:p for p in directory.glob('policy*') if re.fullmatch(r'policy[0-9]+',p.name)}
    if restore:
        if not backup.exists(): return
        saved = json.loads(backup.read_text())
        if not isinstance(saved,dict): raise ValueError('Invalid governor backup')
        for name,value in saved.items():
            if name not in policies or value not in (policies[name]/'scaling_available_governors').read_text().split():
                raise ValueError('Saved CPU governor unavailable')
        for name,value in saved.items():
            target = policies[name]/'scaling_governor'
            # Preserve an administrator's explicit intervening choice.
            if target.read_text().strip() == 'performance': target.write_text(value)
        backup.unlink()
        return
    if not policies or any('performance' not in (p/'scaling_available_governors').read_text().split() for p in policies.values()):
        raise ValueError('CPU performance governor unavailable')
    if not backup.exists():
        backup.parent.mkdir(parents=True,exist_ok=True)
        backup.write_text(json.dumps({name:(p/'scaling_governor').read_text().strip() for name,p in policies.items()}))
        backup.chmod(0o600)
    try:
        for p in policies.values(): (p/'scaling_governor').write_text('performance')
    except OSError:
        governors(root,restore=True)
        raise


def install(apply=False):
    script = Path('/usr/local/lib/unoq-car-computer/projection-performance.py')
    unit = Path('/etc/systemd/system/unoq-projection-performance.service')
    for target,content,mode in ((script,Path(__file__).read_text(),0o755),(unit,UNIT,0o644)):
        if target.is_symlink() or target.exists() and '# Managed by unoq-car-computer.' not in target.read_text().splitlines()[:2]:
            raise ValueError('Existing unmanaged projection performance file')
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(content);target.chmod(mode)
    subprocess.run(['systemctl','daemon-reload'],check=True)
    subprocess.run(['systemctl','enable',*(['--now'] if apply else []),'unoq-projection-performance.service'],check=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=('install','start','stop'))
    parser.add_argument('--apply',action='store_true',help='start the installed service now')
    args=parser.parse_args()
    if platform.system()!='Linux' or platform.machine()!='aarch64' or os.getuid()!=0:
        raise SystemExit('Run as root on the UNO Q only, using board sudo')
    if args.operation=='install': install(args.apply)
    else: governors(restore=args.operation=='stop')


if __name__=='__main__':
    try: main()
    except (OSError,ValueError) as error: raise SystemExit(str(error))
