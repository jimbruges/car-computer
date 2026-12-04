#!/usr/bin/env python3
"""Update an imported, prepared Python-only Vehicle Console on the UNO Q."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = ('python', 'assets')


def validate_app(app, source):
    if app.resolve() == source.resolve():
        raise ValueError('Use the imported App Lab directory, not the repository app source')
    manifest = app / 'app.yaml'
    if not manifest.is_file() or not (app / 'python/main.py').is_file():
        raise ValueError('Expected an imported Vehicle Console app')
    if 'name: UNO Q Vehicle Console' not in manifest.read_text().splitlines():
        raise ValueError('This directory is not UNO Q Vehicle Console')
    if (app / 'sketch').exists():
        raise ValueError('Use a Python-only import for updates/autostart; keep Movement firmware separate')
    for folder in FOLDERS:
        if not (source / folder).is_dir():
            raise ValueError('Repository app source is incomplete')
        if (app / folder).is_symlink():
            raise ValueError('Imported app code folders must not be symlinks')


def copy_app(app, source, backup):
    validate_app(app, source)
    with tarfile.open(backup, 'w:gz') as archive:
        for folder in FOLDERS:
            if (app / folder).exists():
                archive.add(app / folder, arcname=folder,
                            filter=lambda item: None if '__pycache__' in Path(item.name).parts else item)
    backup.chmod(0o600)
    for folder in FOLDERS:
        shutil.copytree(source / folder, app / folder, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('__pycache__', '.cache'))
    # Keep app.yaml/runtime dependencies and all data/ untouched. Re-import if
    # a future release changes the brick list or Python requirements.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path, help='imported App Lab directory')
    args = parser.parse_args()
    if platform.system() != 'Linux' or platform.machine() != 'aarch64' or os.getuid() == 0:
        raise SystemExit('Run on the UNO Q as arduino, without sudo')
    app, source = args.app.expanduser().resolve(), ROOT / 'apps/vehicle-console'
    validate_app(app, source)
    # Refuse to interrupt a recording; stale/unavailable state is acceptable.
    try:
        with urlopen('http://127.0.0.1:7000/api/state', timeout=2) as response:
            state = json.load(response)
        if state.get('recording', {}).get('active') or state.get('vehicle_recording', {}).get('active'):
            raise SystemExit('Stop recording in Vehicle Console before updating')
        race = state.get('race', {})
        if race.get('launch', {}).get('status') in ('armed','running') or race.get('laps', {}).get('active'):
            raise SystemExit('Stop race timing in Vehicle Console before updating')
    except (OSError, ValueError):
        pass
    environment = {**os.environ, 'XDG_RUNTIME_DIR': f'/run/user/{os.getuid()}',
                   'DBUS_SESSION_BUS_ADDRESS': f'unix:path=/run/user/{os.getuid()}/bus'}
    def run(*command, **kwargs):
        return subprocess.run(command, env=environment, check=True, **kwargs)
    active = subprocess.run(['systemctl', '--user', 'is-active', '--quiet', 'unoq-vehicle-launcher'],
                            env=environment).returncode == 0
    backup_root = Path.home() / '.local/state/unoq-car-computer/app-updates'
    backup_root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    backup = backup_root / f'vehicle-console-{stamp}.tar.gz'
    if active:
        run('systemctl', '--user', 'stop', 'unoq-vehicle-launcher')
    try:
        # Standalone windows show their native recovery view during the restart.
        run('arduino-app-cli', 'app', 'stop', str(app))
        copy_app(app, source, backup)
        run('systemctl', '--user', 'restart', 'unoq-car-telemetry')
        run('python3', str(ROOT / 'scripts/start-vehicle-app.py'), str(app))
        print(f'Updated Vehicle Console. Code backup: {backup}')
        print('Recordings, mounting, theme and board configuration preserved.')
    finally:
        if active:
            run('systemctl', '--user', 'start', 'unoq-vehicle-launcher')


if __name__ == '__main__':
    try:
        main()
    except ValueError as error:
        raise SystemExit(str(error))
