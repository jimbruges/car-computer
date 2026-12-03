#!/usr/bin/env python3
"""Recover the UNO Q audio DSP only when no kernel soundcard registered."""
import argparse
import os
from pathlib import Path
import platform
import time


def recover(root=Path('/'), wait=0, sleep=time.sleep):
    compatible = root/'sys/firmware/devicetree/base/sound/compatible'
    if not compatible.exists() or b'qcom,qrb2210-sndcard' not in compatible.read_bytes().split(b'\0'):
        raise ValueError('Expected the UNO Q onboard sound-card device tree')
    cards = root/'proc/asound/cards'
    def ready():
        text = cards.read_text().strip()
        return bool(text) and 'no soundcards' not in text
    if ready():
        print('Soundcard already registered; audio DSP left running.', flush=True)
        return False
    # Give normal boot probing time to finish. A working soundcard is never reset.
    for _ in range(wait*4):
        sleep(.25)
        if ready():
            print('Soundcard registered during boot grace period.', flush=True)
            return False
    candidates = [node for node in (root/'sys/class/remoteproc').glob('remoteproc*')
                  if (node/'name').read_text().strip() == 'adsp']
    if len(candidates) != 1:
        raise ValueError('Expected one UNO Q audio DSP')
    state = candidates[0]/'state'
    if state.read_text().strip() != 'running':
        raise ValueError('Audio DSP is not running; inspect boot logs before recovery')
    print('No soundcard registered; restarting the UNO Q audio DSP once.', flush=True)
    try:
        state.write_text('stop')
        sleep(.5)
    finally:
        if state.read_text().strip() != 'running':
            state.write_text('start')
    for _ in range(40):
        if ready():
            print('Soundcard registered; PipeWire can discover the outputs.', flush=True)
            return True
        sleep(.25)
    raise ValueError('Audio DSP restarted but soundcard is still absent; inspect kernel logs')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wait', type=int, choices=range(0, 61), default=0,
                        metavar='SECONDS', help='allow normal boot probing first (0–60)')
    args = parser.parse_args()
    if platform.system() != 'Linux' or platform.machine() != 'aarch64' or os.getuid() != 0:
        raise SystemExit('Run as root on the UNO Q only, for example with board sudo')
    try:
        recover(wait=args.wait)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))


if __name__ == '__main__':
    main()
