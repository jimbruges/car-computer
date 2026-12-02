#!/usr/bin/env bash
set -euo pipefail
if [[ $(uname -m) != aarch64 ]] || [[ ! -f /etc/systemd/system/unoq-car-display.service ]]; then
  echo 'Run this on the installed UNO Q, not the host computer.' >&2
  exit 1
fi
# Authentication and the service action are only on the board.
echo 'Updating and restarting the UNO Q display. Any sudo password requested is for the board.'
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT="$(mktemp)"
trap 'rm -f "$UNIT"' EXIT
sed -e "s|__USERNAME__|$(id -un)|g" -e "s|__HOME__|$HOME|g" -e "s|__ROOT__|$ROOT|g" \
  "$ROOT/systemd/unoq-car-display.service" > "$UNIT"
sudo -v
sudo install -m 0644 -o root -g root "$UNIT" /etc/systemd/system/unoq-car-display.service
sudo systemd-analyze verify /etc/systemd/system/unoq-car-display.service
sudo systemctl daemon-reload
# End any temporary ADB diagnostic session before the persistent service starts.
if [[ -f "$HOME/.local/state/unoq-car-computer/display-test.pid" ]]; then
  python3 - "$HOME/.local/state/unoq-car-computer/display-test.pid" <<'PY'
import os, pathlib, signal, sys, time
pidfile = pathlib.Path(sys.argv[1])
try:
    pid = int(pidfile.read_text())
    executable = os.readlink(f'/proc/{pid}/exe')
    if executable.endswith('/resources/core/livi-core'):
        os.kill(pid, signal.SIGTERM)
        for _ in range(50):
            if not pathlib.Path(f'/proc/{pid}').exists():
                break
            time.sleep(0.1)
except (ValueError, FileNotFoundError, ProcessLookupError):
    pass
pidfile.unlink(missing_ok=True)
PY
fi
sudo systemctl restart unoq-car-display.service
systemctl status unoq-car-display.service --no-pager
