#!/usr/bin/env python3
"""Enable PipeWire real-time scheduling on the UNO Q, including lingering sessions.

Run with board sudo. --apply also updates the running user manager's limits and
restarts its audio services, briefly interrupting projection audio. No reboot,
kernel change, graph quantum override or Bluetooth controller reset is needed.
Based on jimbruges/humdrum's measured audio fixes (a996e9616b290d100d7dec765ef1829a6bf168ee).
"""
import argparse
import os
from pathlib import Path
import platform
import pwd
import subprocess

LIMITS = '[Service]\nLimitRTPRIO=95\nLimitNICE=-19\nLimitMEMLOCK=infinity\n'


def write_managed(path, content):
    marker = '# Managed by unoq-car-computer.\n'
    if path.exists() and not path.read_text().startswith(marker):
        raise ValueError(f'Existing unmanaged configuration: {path}')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(marker+content)
    path.chmod(0o644)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='apply live limits and restart board audio now')
    args = parser.parse_args()
    if platform.system() != 'Linux' or platform.machine() != 'aarch64' or os.getuid() != 0:
        raise SystemExit('Run as root on the UNO Q only, using board sudo')
    user = pwd.getpwnam('arduino')
    # LIVI is a system service, so it does not inherit user@1000's limits.
    write_managed(Path('/etc/systemd/system/unoq-car-display.service.d/90-unoq-audio-realtime.conf'),
                  '[Service]\nLimitRTPRIO=20\n')
    write_managed(Path(f'/etc/systemd/system/user@{user.pw_uid}.service.d/90-unoq-audio-realtime.conf'), LIMITS)
    # The real-time module can fall back to RTKit; allow this board user even
    # without a desktop seat. Keep the existing PipeWire CPU-time safety limits.
    write_managed(Path('/etc/polkit-1/rules.d/90-unoq-audio-rtkit.rules'), '''polkit.addRule(function(action, subject) {
  if (subject.user == "arduino" &&
      (action.id == "org.freedesktop.RealtimeKit1.acquire-real-time" ||
       action.id == "org.freedesktop.RealtimeKit1.acquire-high-priority")) {
    return polkit.Result.YES;
  }
});
''')
    for service in ('pipewire', 'pipewire-pulse'):
        directory = Path(user.pw_dir)/f'.config/systemd/user/{service}.service.d'
        write_managed(directory/'90-unoq-audio-realtime.conf', LIMITS)
        os.chown(directory, user.pw_uid, user.pw_gid)
        os.chown(directory/'90-unoq-audio-realtime.conf', user.pw_uid, user.pw_gid)
    subprocess.run(['systemctl', 'daemon-reload'], check=True)
    if args.apply:
        pid = subprocess.check_output(['systemctl','show',f'user@{user.pw_uid}.service','-p','MainPID','--value'], text=True).strip()
        if not pid.isdecimal() or int(pid) == 0:
            raise ValueError('The arduino user manager is not running')
        subprocess.run(['prlimit', '--pid', pid, '--rtprio=95', '--nice=39', '--memlock=unlimited'], check=True)
        environment = os.environ | {'XDG_RUNTIME_DIR':f'/run/user/{user.pw_uid}', 'DBUS_SESSION_BUS_ADDRESS':f'unix:path=/run/user/{user.pw_uid}/bus'}
        for command in (['daemon-reload'], ['restart','pipewire','pipewire-pulse','wireplumber']):
            subprocess.run(['runuser','-u','arduino','--','systemctl','--user',*command], env=environment, check=True)
        if subprocess.run(['systemctl','is-active','--quiet','unoq-car-display.service']).returncode == 0:
            subprocess.run(['systemctl','restart','unoq-car-display.service'], check=True)
        print('Audio limits applied. Reconnect projection; PipeWire should show FF88 and LIVI audio FF10 with ps -eLo pid,tid,comm,cls,rtprio,ni.')
    else:
        print('Real-time limits installed; apply with --apply or reboot to activate.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
