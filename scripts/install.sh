#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec > >(tee -a "$ROOT/install.log") 2>&1
if [[ $EUID -eq 0 ]]; then
  echo 'Run as the desktop user (arduino), without sudo; the script requests sudo internally.' >&2
  exit 1
fi
if [[ $(uname -m) != aarch64 ]] || ! command -v apt-get >/dev/null; then
  echo 'This installer targets Debian ARM64 on UNO Q.' >&2
  exit 1
fi
if [[ ! -f "$ROOT/artifacts/LIVI.AppImage" || ! -f "$ROOT/artifacts/livi/COMMIT" ]]; then
  echo 'Run scripts/fetch-artifacts.py on the host, then scripts/deploy.py.' >&2
  exit 1
fi
python3 - "$ROOT" <<'PY'
import hashlib, json, pathlib, sys
root=pathlib.Path(sys.argv[1]); lock=json.loads((root/'config/versions.json').read_text())
with (root/'artifacts/LIVI.AppImage').open('rb') as f:
    digest=hashlib.file_digest(f, 'sha256').hexdigest()
if digest != lock['livi_sha256']:
    raise SystemExit('AppImage checksum mismatch')
if (root/'artifacts/livi/COMMIT').read_text().strip() != lock['livi_commit']:
    raise SystemExit('Installer source version mismatch')
PY
sudo -v
sudo apt-get update
sudo apt-get install -y python3-venv python3-pip python3-gi curl git xdg-user-dirs dbus \
  gir1.2-gtk-3.0 gir1.2-webkit2-4.1 pulseaudio-utils \
  pipewire pipewire-pulse wireplumber libspa-0.2-bluetooth alsa-utils \
  gstreamer1.0-tools seatd libseat1 libinput10 libgbm1 libegl1 libgles2 \
  libwayland-client0 libwayland-cursor0 libwayland-egl1
mapfile -t LIVI_PACKAGES < <(awk -F '|' '$1 == "core" {print $2}' "$ROOT/artifacts/livi/scripts/install/packages.txt")
sudo apt-get install -y "${LIVI_PACKAGES[@]}"
mkdir -p "$HOME/LIVI"
install -m 0755 "$ROOT/artifacts/LIVI.AppImage" "$HOME/LIVI/LIVI.AppImage"
# Extract fixed-version resources ourselves. Do not execute upstream installer:
# it grants SETENV/root to a helper stored in a user-writable directory.
EXTRACT_DIR="$(mktemp -d)"
trap 'rm -rf "$EXTRACT_DIR"' EXIT
for resource in driver/livi-helperd 99-LIVI.rules.template livi-touch-filter livi-wifi-ap.service.template; do
  (cd "$EXTRACT_DIR" && "$ROOT/artifacts/LIVI.AppImage" --appimage-extract "resources/$resource" >/dev/null)
done
RESOURCES="$EXTRACT_DIR/squashfs-root/resources"
sudo install -m 0755 -o root -g root "$RESOURCES/driver/livi-helperd" /usr/local/sbin/livi-helperd
sudo install -d -m 0755 -o root -g root /usr/local/lib/unoq-car/bin /usr/local/lib/livi
sudo install -m 0755 -o root -g root "$ROOT/scripts/livi-sudo-shim.sh" /usr/local/lib/unoq-car/bin/sudo
sudo install -m 0755 -o root -g root "$RESOURCES/livi-touch-filter" /usr/local/lib/livi/livi-touch-filter
sudo install -m 0644 -o root -g root "$RESOURCES/99-LIVI.rules.template" /etc/udev/rules.d/99-LIVI.rules
sudo udevadm control --reload-rules
sudo udevadm trigger
sed -e "s|__USERNAME__|$USER|g" -e "s|__USER_DATA__|$HOME/.config/LIVI|g" \
  "$RESOURCES/livi-wifi-ap.service.template" > "$EXTRACT_DIR/livi-wifi-ap.service"
sudo install -m 0644 -o root -g root "$EXTRACT_DIR/livi-wifi-ap.service" /etc/systemd/system/livi-wifi-ap.service
# No arguments means normal helper operation. Arbitrary --install-* requests
# are intentionally excluded. Only protocol variables survive sudo, not PATH,
# Python/loader variables or arbitrary file paths. No SETENV permission.
cat > "$EXTRACT_DIR/90-unoq-livi" <<EOF
Defaults!/usr/local/sbin/livi-helperd env_keep += "LIVI_AA_WIRELESS LIVI_CP_WIRELESS LIVI_CP_NAME LIVI_BT_ADAPTER LIVI_WIFI_IFACE LIVI_PASSPHRASE LIVI_WIFI_TYPE LIVI_CHANNEL LIVI_COUNTRY LIVI_LIFELINE"
$USER ALL=(root) NOPASSWD: NOSETENV: /usr/local/sbin/livi-helperd "", /usr/local/sbin/livi-helperd --wifi-ap-teardown, /usr/bin/systemctl start livi-wifi-ap.service, /usr/bin/systemctl stop livi-wifi-ap.service, /usr/bin/systemctl restart livi-wifi-ap.service, /usr/bin/systemctl enable livi-wifi-ap.service, /usr/bin/systemctl disable livi-wifi-ap.service
EOF
sudo visudo -cf "$EXTRACT_DIR/90-unoq-livi"
sudo install -m 0440 -o root -g root "$EXTRACT_DIR/90-unoq-livi" /etc/sudoers.d/90-unoq-livi
sudo systemctl daemon-reload
python3 "$ROOT/scripts/configure.py"
bash "$ROOT/scripts/configure-audio.sh"
sudo python3 "$ROOT/scripts/configure-audio-realtime.py"
sudo install -d -m 0755 -o root -g root /usr/local/lib/unoq-car-computer
sudo install -m 0644 -o root -g root "$ROOT/scripts/recover-audio.py" /usr/local/lib/unoq-car-computer/recover-audio.py
sudo install -m 0644 -o root -g root "$ROOT/systemd/unoq-audio-recovery.service" /etc/systemd/system/unoq-audio-recovery.service
sudo systemctl daemon-reload
sudo systemctl enable unoq-audio-recovery.service
mkdir -p "$HOME/.config/systemd/user" "$HOME/.config/autostart" "$HOME/.local/state/unoq-car-computer"
for name in telemetry cloud; do
  sed "s|__ROOT__|$ROOT|g" "$ROOT/systemd/unoq-car-$name.service" \
    > "$HOME/.config/systemd/user/unoq-car-$name.service"
done
sudo loginctl enable-linger "$USER"
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
for attempt in 1 2 3 4 5 6 7 8 9 10; do
  [[ -S "$XDG_RUNTIME_DIR/bus" ]] && break
  sleep 0.5
done
systemctl --user daemon-reload
bash "$ROOT/scripts/configure-bluetooth-media.sh" --restart
systemctl --user enable --now unoq-car-telemetry.service
# Cloud remains disabled until a Thing, properties, credentials and internet exist.
# Scale raw Goodix coordinates before LIVI applies panel rotation.
printf '%s\n' 'SUBSYSTEM=="input", KERNEL=="event*", ATTRS{name}=="Goodix Capacitive TouchScreen", ENV{LIBINPUT_CALIBRATION_MATRIX}="5.2 0 0 0 3.2 0"' \
  > "$EXTRACT_DIR/91-unoq-car-touch.rules"
sudo install -m 0644 -o root -g root "$EXTRACT_DIR/91-unoq-car-touch.rules" /etc/udev/rules.d/91-unoq-car-touch.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=input
sed -e "s|__USERNAME__|$USER|g" -e "s|__HOME__|$HOME|g" -e "s|__ROOT__|$ROOT|g" \
  "$ROOT/systemd/unoq-car-display.service" > "$EXTRACT_DIR/unoq-car-display.service"
sudo install -m 0644 -o root -g root "$EXTRACT_DIR/unoq-car-display.service" /etc/systemd/system/unoq-car-display.service
sudo tee /etc/pam.d/unoq-car >/dev/null <<'EOF'
auth required pam_permit.so
account required pam_permit.so
session optional pam_keyinit.so force revoke
@include common-session
EOF
sudo systemctl enable --now seatd.service
sudo systemctl daemon-reload
sudo systemctl enable unoq-car-display.service
sudo python3 "$ROOT/scripts/projection-performance.py" install
if [[ ! -f "$HOME/.local/state/unoq-car-computer/previous-boot-target.txt" ]]; then
  systemctl get-default > "$HOME/.local/state/unoq-car-computer/previous-boot-target.txt"
fi
sudo systemctl set-default multi-user.target
dpkg-query -W > "$HOME/.local/state/unoq-car-computer/packages.tsv"
echo 'Installed. Reboot when ready to start the direct DSI kiosk. Pair the Android phone in LIVI Settings > Devices.'
echo 'Use Vehicle Console > Settings > OBD adapter to pair/select an ELM327.'
echo 'Physical audio needs a working kernel sound card; check scripts/probe.sh.'
