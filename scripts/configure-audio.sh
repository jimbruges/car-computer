#!/usr/bin/env bash
# Run as the board's desktop user. No root access is needed.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[[ $EUID -ne 0 && $(uname -m) == aarch64 ]] || {
  echo 'Run as the normal desktop user on the UNO Q.' >&2
  exit 1
}
[[ $# -eq 0 || ( $# -eq 1 && $1 == --restart ) ]] || {
  echo 'Usage: configure-audio.sh [--restart]' >&2
  exit 1
}
SOURCE="$ROOT/config/wireplumber/51-unoq-pcm-format.conf"
TARGET="$HOME/.config/wireplumber/wireplumber.conf.d/51-unoq-pcm-format.conf"
if [[ -f "$TARGET" ]] && ! grep -q '^# Managed by unoq-car-computer\.' "$TARGET"; then
  echo "Existing unmanaged audio override: $TARGET. Review before replacing." >&2
  exit 1
fi
install -d -m 0755 "$(dirname "$TARGET")"
install -m 0644 "$SOURCE" "$TARGET"
BT_TARGET="$HOME/.config/wireplumber/wireplumber.conf.d/52-unoq-bluetooth.conf"
if [[ -f "$BT_TARGET" ]] && ! grep -q '^# Managed by unoq-car-computer\.' "$BT_TARGET"; then
  echo "Existing unmanaged Bluetooth audio override: $BT_TARGET. Review before replacing." >&2
  exit 1
fi
install -m 0644 "$ROOT/config/wireplumber/52-unoq-bluetooth.conf" "$BT_TARGET"
if [[ ${1:-} == --restart ]]; then
  export XDG_RUNTIME_DIR="/run/user/$(id -u)"
  systemctl --user restart wireplumber.service
fi
echo 'Installed UNO Q 16-bit playback override; select Lineout playback for speakers.'
