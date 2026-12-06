#!/usr/bin/env python3
# Managed by unoq-car-computer.
"""Stage a timed USB Android Auto trial, preserving ADB until activation.

Activation requires a real network SSH session and confirmed independent board
power. It installs a ten-minute rollback before changing USB roles. Preparation
and status never switch roles or disconnect the current ADB connection.
"""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import time
from urllib.request import urlopen

STATE = Path('/var/lib/unoq-car-computer/wired-trial')
INSTALLED = Path('/usr/local/lib/unoq-car-computer/wired-projection-trial.py')
ROLE = Path('/sys/class/usb_role/4e00000.usb-role-switch/role')
TYPEC = Path('/sys/class/typec/port0/data_role')
OVERRIDE = Path('/run/systemd/system/unoq-car-display.service.d/99-wired-trial.conf')
UNIT = 'unoq-wired-trial-rollback.service'
UNIT_FILE = Path('/etc/systemd/system')/UNIT
TIMER = 'unoq-wired-trial-timeout'
ROLE_TIMEOUT_SECONDS = 5.0


def wait_for_role(expected):
    """Allow the controller's asynchronous role change to finish."""
    deadline = time.monotonic() + ROLE_TIMEOUT_SECONDS
    while True:
        actual = ROLE.read_text().strip()
        if actual == expected:
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ValueError(f'USB role did not become {expected} within {ROLE_TIMEOUT_SECONDS:g}s (last role: {actual})')
        time.sleep(min(0.1, remaining))


def command(*args, **kwargs):
    return subprocess.run(list(args), check=True, **kwargs)


def save(value):
    STATE.mkdir(parents=True,exist_ok=True,mode=0o700)
    temporary=STATE/'state.new'
    temporary.write_text(json.dumps(value));temporary.chmod(0o600)
    temporary.replace(STATE/'state.json')


def read_state():
    try: return json.loads((STATE/'state.json').read_text())
    except FileNotFoundError: return {'active':False}


def require_idle():
    with urlopen('http://127.0.0.1:7000/api/state',timeout=3) as response:
        state=json.load(response)
    race=state.get('race') or {}
    if (state.get('recording',{}).get('active') or state.get('vehicle_recording',{}).get('active') or
            race.get('launch',{}).get('status') in ('armed','running') or race.get('laps',{}).get('active')):
        raise ValueError('Stop recording and race timers before the USB trial')


def ssh_connection(value):
    fields=value.split()
    if len(fields)!=4: raise ValueError('Activate from a network SSH terminal; ADB is kept until then')
    client=ipaddress.ip_address(fields[0]);server=ipaddress.ip_address(fields[2])
    if client.is_loopback or client.is_unspecified or server.is_loopback or fields[3]!='22':
        raise ValueError('A separate network SSH connection on port 22 is required')
    port=int(fields[1])
    if not 1<=port<=65535: raise ValueError('Invalid SSH client port')
    return str(client),port,str(server)


def verify_ssh():
    client,port,server=ssh_connection(os.environ.get('SSH_CONNECTION',''))
    if ':' in client or ':' in server:
        raise ValueError('Use an IPv4 SSH session for this first USB trial')
    listing=subprocess.check_output(['ss','-Htnp','state','established','sport','=',':22'],text=True)
    if not any(f'{server}:22' in line.split() and f'{client}:{port}' in line.split() and 'sshd' in line for line in listing.splitlines()):
        raise ValueError('The claimed independent SSH connection is not established')


def prepare():
    if read_state().get('active'): raise ValueError('Rollback the active trial before preparing again')
    if not ROLE.is_file() or not TYPEC.is_file(): raise ValueError('UNO Q USB role controls unavailable')
    command('systemctl','is-active','--quiet','ssh.service')
    for path in (INSTALLED,UNIT_FILE):
        if path.is_symlink() or path.exists() and '# Managed by unoq-car-computer.' not in path.read_text().splitlines()[:2]:
            raise ValueError('Existing unmanaged wired trial file requires review')
    INSTALLED.parent.mkdir(parents=True,exist_ok=True)
    if Path(__file__).resolve() != INSTALLED.resolve():
        shutil.copyfile(__file__,INSTALLED)
    INSTALLED.chmod(0o755)
    UNIT_FILE.write_text(f'''# Managed by unoq-car-computer.
[Unit]
Description=Restore UNO Q USB ADB after wired projection trial
After=local-fs.target
Before=unoq-car-display.service adbd.service

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 {INSTALLED} rollback

[Install]
WantedBy=multi-user.target
''')
    command('systemctl','daemon-reload')
    command('systemctl','enable',UNIT)
    print('Prepared. USB remains in device mode. SSH must be tested over Wi-Fi before activation.')


def activate(power_ready):
    if not power_ready: raise ValueError('Independent board/display power must be confirmed before removing the Mac USB cable')
    verify_ssh();require_idle()
    if not INSTALLED.is_file(): raise ValueError('Run prepare first')
    if read_state().get('active') or OVERRIDE.exists(): raise ValueError('A USB trial is already active; rollback first')
    role=ROLE.read_text().strip()
    if role!='device': raise ValueError('Expected the current ADB USB device role')
    adb_active=subprocess.run(['systemctl','is-active','--quiet','adbd.service']).returncode==0
    save({'active':True,'original_role':role,'adb_active':adb_active})
    try:
        # Timer and boot recovery are in place before any USB mutation.
        command('systemd-run','--unit='+TIMER,'--collect','--on-active=10m',
                '--timer-property=AccuracySec=1s','/usr/bin/python3',str(INSTALLED),'rollback')
        command('systemd-run','--unit=unoq-wired-trial-switch','--collect',
                '/usr/bin/python3',str(INSTALLED),'switch')
    except (OSError,subprocess.CalledProcessError):
        rollback();raise
    print('USB host trial scheduled. Automatic rollback in ten minutes; keep this SSH connection open.')


def switch():
    if not read_state().get('active'): raise ValueError('Activate the timed trial before switching roles')
    try:
        command('systemctl','stop','adbd.service')
        # Keep the existing AP for SSH. Wired AA runs on USB, and does not
        # supply an internet route. The relay remains for counter collection.
        OVERRIDE.parent.mkdir(parents=True,exist_ok=True)
        OVERRIDE.write_text('[Service]\nEnvironment=UNOQ_AUDIO_BUFFER_MS=0\n')
        command('systemctl','daemon-reload')
        command('systemctl','restart','unoq-car-display.service')
        TYPEC.write_text('host')
        ROLE.write_text('host')
        wait_for_role('host')
        print('USB host enabled. Connect the Pixel with a data cable; select its USB session in LIVI if needed.')
    except (OSError,ValueError,subprocess.CalledProcessError):
        rollback();raise


def rollback():
    state=read_state()
    if not state.get('active'): return
    failures=[]
    for path,value in ((TYPEC,'device'),(ROLE,state.get('original_role','device'))):
        try: path.write_text(value)
        except OSError as error: failures.append(type(error).__name__)
    try:
        wait_for_role(state.get('original_role','device'))
    except (OSError,ValueError) as error: failures.append(str(error))
    OVERRIDE.unlink(missing_ok=True)
    recovery=[('systemctl','daemon-reload')]
    if state.get('adb_active'):
        recovery.append(('systemctl','start','--no-block','adbd.service'))
    # --no-block also avoids an ordering cycle when recovery runs at boot.
    recovery.append(('systemctl','restart','--no-block','unoq-car-display.service'))
    for args in recovery:
        try: command(*args)
        except (OSError,subprocess.CalledProcessError) as error: failures.append(type(error).__name__)
    if failures:
        raise ValueError('USB recovery incomplete; ADB/display restart requested. State and timeout kept for retry; a cable replug may be needed')
    subprocess.run(['systemctl','stop',TIMER+'.timer'],check=False,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    save({**state,'active':False})
    print('Wireless baseline and USB device role restored. Reconnect the Mac USB cable for ADB.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=('prepare','status','activate','switch','rollback'))
    parser.add_argument('--power-ready',action='store_true',help='confirm separate stable board/display power during the phone cable swap')
    args=parser.parse_args()
    if platform.system()!='Linux' or platform.machine()!='aarch64' or os.getuid()!=0:
        raise SystemExit('Run as root on the UNO Q only; host root is never required')
    compatible=Path('/sys/firmware/devicetree/base/sound/compatible')
    if not compatible.is_file() or b'qcom,qrb2210-sndcard' not in compatible.read_bytes().split(b'\0'):
        raise SystemExit('Expected the UNO Q onboard device tree')
    if args.operation=='prepare': prepare()
    elif args.operation=='activate': activate(args.power_ready)
    elif args.operation=='switch': switch()
    elif args.operation=='rollback': rollback()
    else: print(json.dumps({'active':read_state().get('active',False),'usb_role':ROLE.read_text().strip(),
                           'prepared':INSTALLED.is_file(),'ssh_required_before_activation':True}))


if __name__=='__main__':
    try: main()
    except (OSError,ValueError,subprocess.CalledProcessError) as error: raise SystemExit(str(error))
