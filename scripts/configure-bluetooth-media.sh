#!/usr/bin/env bash
# Enable phone-player export and LIVI playback status sync as the desktop user.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[[ $EUID -ne 0 && $(uname -m) == aarch64 ]] || {
  echo 'Run as the normal desktop user on the UNO Q.' >&2
  exit 1
}
[[ $# -eq 0 || ( $# -eq 1 && $1 == --restart ) ]] || {
  echo 'Usage: configure-bluetooth-media.sh [--restart]' >&2
  exit 1
}
command -v mpris-proxy >/dev/null
command -v dbus-run-session >/dev/null
TARGET="$HOME/.config/systemd/user/mpris-proxy.service.d/10-unoq-export.conf"
if [[ -f "$TARGET" ]] && ! grep -q '^# Managed by unoq-car-computer\.' "$TARGET"; then
  echo "Existing unmanaged media proxy override: $TARGET. Review before replacing." >&2
  exit 1
fi
STATUS_TARGET="$HOME/.config/systemd/user/unoq-bluetooth-playback-status.service"
if [[ -f "$STATUS_TARGET" ]] && ! grep -q '^# Managed by unoq-car-computer\.' "$STATUS_TARGET"; then
  echo "Existing unmanaged playback status service: $STATUS_TARGET. Review before replacing." >&2
  exit 1
fi
install -d -m 0755 "$(dirname "$TARGET")"
install -m 0644 "$ROOT/systemd/mpris-proxy-export.conf" "$TARGET"
{
  printf '%s\n' '# Managed by unoq-car-computer.'
  sed "s|__ROOT__|$ROOT|g" "$ROOT/systemd/unoq-bluetooth-playback-status.service"
} > "$STATUS_TARGET"
if [[ ${1:-} == --restart ]]; then
  export XDG_RUNTIME_DIR="/run/user/$(id -u)"
  export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
  systemctl --user daemon-reload
  systemctl --user enable mpris-proxy.service
  systemctl --user restart mpris-proxy.service
  systemctl --user enable unoq-bluetooth-playback-status.service
  systemctl --user restart unoq-bluetooth-playback-status.service
fi
echo 'Installed Bluetooth media forwarding and playback status sync; reopen Vehicle Console after its first update.'
