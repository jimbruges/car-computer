# Checks, services and rollback

[Project overview](../README.md) · [Troubleshooting](use-and-troubleshooting.md)

## Tests

```sh
python3 -m unittest discover -s tests -v
```

Run socket/HTTP tests on the UNO Q if your host sandbox disallows listening sockets.

Tests cover OBD decoding and ownership, source expiry, motion calibration and
recording, estimated race timing, source-loss invalidation, manual laps, host
device settings, endpoint recovery, Cloud freshness, native theme rollback, console appearance persistence and data-preserving app updates.
They do not certify projection, vehicle communication or audio.

Physical acceptance: pair a phone, establish wireless Android Auto, verify reconnect after power cycling and touch alignment, play media and test calls, pair/read the real ELM327 with ignition on, test all Bluetooth roles concurrently, verify actual internet routing, and finally verify fresh Cloud properties with valid credentials/location. Driver AP capability alone is not a successful projection test.

## Service and file reference

| Item | Location or command |
| --- | --- |
| Display service | `systemctl status unoq-car-display.service` |
| Telemetry service | `systemctl --user status unoq-car-telemetry.service` |
| App Lab backend | `systemctl --user status unoq-vehicle-console` |
| Native console launcher | `systemctl --user status unoq-vehicle-launcher` |
| Imported app | `arduino-app-cli app ps` / the path returned by import |
| Console settings / recordings | `APP_DIR/data/settings.json` / `APP_DIR/data/motion.sqlite` |
| Race Monitor history | `APP_DIR/data/race-results.json` (20 results; active timers do not resume) |
| Vehicle / OBD recordings | `APP_DIR/data/vehicle.sqlite` (20 sessions; CSV from Diagnostics → Recordings → Vehicle / OBD) |
| Native CSV downloads | `~/Downloads/VehicleConsole/` |
| Saved diagnostic scan | `~/.local/state/unoq-car-computer/diagnostics.json` |
| Last pre-clear scan | `~/.local/state/unoq-car-computer/diagnostics-before-clear.json` |
| Last car capabilities per adapter | `~/.local/state/unoq-car-computer/obd-profiles.json` |
| App update code backups | `~/.local/state/unoq-car-computer/app-updates/` |
| Cloud service | `systemctl --user status unoq-car-cloud.service` (disabled until provisioned) |
| LIVI settings | `~/.config/LIVI/config.json` |
| Restore native appearance | `python3 ~/unoq-car-computer/scripts/set-theme.py restore` |
| OBD and telemetry configuration | `~/.config/unoq-car-computer/config.json` |
| Cloud credentials | `~/.config/unoq-car-computer/cloud.env`, mode `600` |
| Latest snapshot and history | `~/.local/state/unoq-car-computer/` |
| LIVI logs | `~/.config/LIVI/log/` |
| Installation log | `~/unoq-car-computer/install.log` |

## App updates and recovery

[Update instructions](setup.md#update-an-existing-board) distinguish repository
deployment from updating App Lab’s imported app. The updater backs up the old
`python/` and `assets/`, preserves `data/` and does not flash firmware.

For a stuck/offline console, use its native **Return to LIVI**, then inspect:

```sh
systemctl --user status unoq-vehicle-console unoq-vehicle-launcher
arduino-app-cli app ps
curl --fail http://127.0.0.1:7000/api/state
journalctl --user -u unoq-vehicle-console -n 40 --no-pager
```

The native window checks the real endpoint before opening and provides recovery
controls when it fails or its WebKit renderer terminates. A missing sensor
should show blank readings, not stop the HTTP app. For dependency/brick changes, re-import and prepare the matching
ZIP before configuring its new path; retain the old import’s `data/`.

For a live navigation check on the board, close the existing console first:

```sh
python3 ~/unoq-car-computer/scripts/open-vehicle-console.py --check-stability --check-return --page race
```

This switches Race Monitor views for 30 seconds while live samples refresh.
`--check-ui --check-return` also checks all themes, pagination, large values and
minimum touch sizes using temporary browser state; fixture data never enters
telemetry or saved recordings.

## Projection relay recovery

The base display launcher enables the full Navigation view using
`scripts/livi-compositor-relay.py`; no LIVI binary is replaced. The private
control socket is `/run/user/1000/livi/vehicle-projection.sock`. Native stock
control uses `compositor-native.ctrl` behind the relay; do not attach a second
client to either stock control endpoint. Use the app or its private rectangle
protocol. Restarting the display interrupts phone projection but does not
restart the App Lab recorder or MCU.

If Navigation reports the relay is unavailable after an update, restart the
board display service once:

```sh
sudo systemctl restart unoq-car-display.service
```

To return to the direct stock compositor, on the **UNO Q** run
`sudo systemctl edit unoq-car-display.service` and add:

```ini
[Service]
Environment=UNOQ_PROJECTION_PIP=0
```

Then run `sudo systemctl restart unoq-car-display.service`. The Navigation tab
shows an unavailable-view placeholder; Vehicle Console's other pages remain
usable. Remove that environment override and restart to re-enable the relay.
A separately configured `LIVI_COMPOSITOR_BIN` takes precedence and needs its
own compatibility check.

Close the existing native window before running this aperture check:

```sh
python3 ~/unoq-car-computer/scripts/open-vehicle-console.py --check-projection-alpha /tmp/navigation-alpha.png
```

This uses a temporary transparent rectangle only inside the test window and
checks alpha/opaque borders. It sends no projection placement commands and
stores no fake phone/vehicle samples. It does not validate a live moving map.

## Stop services and return to the desktop

To stop our telemetry/cloud services:

```sh
systemctl --user disable --now unoq-vehicle-launcher unoq-vehicle-console
systemctl --user disable --now unoq-car-telemetry unoq-car-cloud
```

To return to the desktop, run `sudo systemctl disable --now unoq-car-display.service`, restore the target in `~/.local/state/unoq-car-computer/previous-boot-target.txt` with `sudo systemctl set-default TARGET` (initially `graphical.target` here), and reboot. Remove `/etc/systemd/system/unoq-car-display.service`, `/etc/pam.d/unoq-car`, and `/etc/udev/rules.d/91-unoq-car-touch.rules` if retiring the kiosk. Restore `~/.config/LIVI/config.before-unoq.json` to `config.json` if required. Stop/disable `livi-wifi-ap.service` before removing `/etc/sudoers.d/90-unoq-livi`, `/etc/systemd/system/livi-wifi-ap.service`, `/usr/local/sbin/livi-helperd`, `/usr/local/lib/unoq-car/bin/sudo`, `/etc/udev/rules.d/99-LIVI.rules`, and `/usr/local/lib/livi/livi-touch-filter`. These helpers/templates are dedicated to this setup; review `install.log` and any pre-existing LIVI installation before removing shared files.
