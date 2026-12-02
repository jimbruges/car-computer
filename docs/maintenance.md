# Checks, services and rollback

[Project overview](../README.md) · [Troubleshooting](use-and-troubleshooting.md)

## Tests

```sh
python3 -m unittest discover -s tests -v
```

Tests cover PID decoding/error handling, per-reading expiry, bounded persistence, GPS validation, the HTTP telemetry contract, cloud freshness semantics, and theme IPC/isolation/rollback. They do not certify projection, vehicle communication or audio.

Physical acceptance: pair a phone, establish wireless Android Auto, verify reconnect after power cycling and touch alignment, play media and test calls, pair/read the real ELM327 with ignition on, test all Bluetooth roles concurrently, verify actual internet routing, and finally verify fresh Cloud properties with valid credentials/location. Driver AP capability alone is not a successful projection test.

## Service and file reference

| Item | Location or command |
| --- | --- |
| Display service | `systemctl status unoq-car-display.service` |
| Telemetry service | `systemctl --user status unoq-car-telemetry.service` |
| Cloud service | `systemctl --user status unoq-car-cloud.service` (disabled until provisioned) |
| LIVI settings | `~/.config/LIVI/config.json` |
| Restore native appearance | `python3 ~/unoq-car-computer/scripts/set-theme.py restore` |
| OBD and telemetry configuration | `~/.config/unoq-car-computer/config.json` |
| Cloud credentials | `~/.config/unoq-car-computer/cloud.env`, mode `600` |
| Latest snapshot and history | `~/.local/state/unoq-car-computer/` |
| LIVI logs | `~/.config/LIVI/log/` |
| Installation log | `~/unoq-car-computer/install.log` |

## Stop services and return to the desktop

To stop our telemetry/cloud services:

```sh
systemctl --user disable --now unoq-car-telemetry unoq-car-cloud
```

To return to the desktop, run `sudo systemctl disable --now unoq-car-display.service`, restore the target in `~/.local/state/unoq-car-computer/previous-boot-target.txt` with `sudo systemctl set-default TARGET` (initially `graphical.target` here), and reboot. Remove `/etc/systemd/system/unoq-car-display.service`, `/etc/pam.d/unoq-car`, and `/etc/udev/rules.d/91-unoq-car-touch.rules` if retiring the kiosk. Restore `~/.config/LIVI/config.before-unoq.json` to `config.json` if required. Stop/disable `livi-wifi-ap.service` before removing `/etc/sudoers.d/90-unoq-livi`, `/etc/systemd/system/livi-wifi-ap.service`, `/usr/local/sbin/livi-helperd`, `/usr/local/lib/unoq-car/bin/sudo`, `/etc/udev/rules.d/99-LIVI.rules`, and `/usr/local/lib/livi/livi-touch-filter`. These helpers/templates are dedicated to this setup; review `install.log` and any pre-existing LIVI installation before removing shared files.
