#!/usr/bin/env python3
"""Try 60 fps for five minutes, restoring the saved frame rate automatically."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from livi_ipc import action, connect

UNIT = 'unoq-usb-fps-trial-restore'
STATE = Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')) / 'livi/usb-fps-trial.json'


def set_fps(fps):
    with connect('Vehicle Console USB frame-rate trial') as (connection, _):
        action(connection, 1, {'kind':'setConfig', 'patch':{'projectionFps':fps}})
        action(connection, 2, {'kind':'applySettings'})


def restore():
    if not STATE.exists():return
    previous = json.loads(STATE.read_text())['previous']
    if type(previous) is not int or previous not in (30,60):
        raise ValueError('Invalid saved frame rate')
    with connect('USB frame-rate restore') as (_, welcome):
        current = welcome['state']['config']['projectionFps']
    if current == 60:set_fps(previous)
    STATE.unlink()
    print('Saved frame rate restored. Reconnect the phone if needed.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('activate','restore','keep'))
    args=parser.parse_args()
    if args.operation == 'restore':restore();return
    if args.operation == 'keep':
        if not STATE.exists():raise ValueError('No active trial')
        subprocess.run(['systemctl','--user','stop',UNIT+'.timer',UNIT+'.service'],check=True)
        STATE.unlink()
        print('60 fps retained.');return
    if Path('/sys/class/usb_role/4e00000.usb-role-switch/role').read_text().strip() != 'host':
        raise ValueError('USB host mode is required')
    with connect('USB frame-rate baseline') as (_, welcome):
        previous=welcome['state']['config']['projectionFps']
    if previous != 30:raise ValueError('Expected the saved 30 fps baseline')
    with STATE.open('x') as file:
        os.chmod(STATE,0o600)
        json.dump({'previous':previous},file)
    try:
        subprocess.run(['systemd-run','--user','--unit='+UNIT,'--on-active=5m',
                        '--timer-property=AccuracySec=1s','--property=Restart=on-failure',
                        '--property=RestartSec=5s','/usr/bin/python3',str(Path(__file__).resolve()),'restore'],check=True)
    except Exception:
        STATE.unlink();raise
    try:set_fps(60)
    except Exception:
        restore();raise
    print('60 fps trial active. Automatic restore in five minutes; reconnect the phone.')


if __name__ == '__main__':
    try:main()
    except (OSError,ValueError,RuntimeError,subprocess.CalledProcessError) as error:
        raise SystemExit(f'Frame-rate trial failed: {type(error).__name__}')
