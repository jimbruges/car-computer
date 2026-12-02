#!/usr/bin/env bash
# Read-only diagnostics; missing tools are reported, not installed.
set -u
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
uname -a
cat /etc/os-release
df -h /
arduino-linux-config carrier show media-carrier
cat /sys/class/drm/card0-DSI-1/status /sys/class/drm/card0-DSI-1/modes
cat /proc/bus/input/devices
nmcli -f GENERAL.DRIVER,WIFI-PROPERTIES device show wlan0
command -v iw >/dev/null && iw list
bluetoothctl list
bluetoothctl devices
aplay -l
arecord -l
command -v pactl >/dev/null && pactl list short sinks
command -v wpctl >/dev/null && wpctl status
journalctl -k -b --no-pager | grep -Ei 'sound|codec|lpass|deferred probe|unsupported format modifier|unsupported pixel format|gpu.*fault' || true
systemctl status unoq-car-display.service seatd.service --no-pager || true
tail -n 60 "$HOME/.config/LIVI/log/compositor.log" 2>/dev/null || true
command -v iw >/dev/null && iw dev
command -v iw >/dev/null && iw reg get
systemctl --user status unoq-car-telemetry --no-pager || true
