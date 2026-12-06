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
They also cover output-relay framing/pacing, real Unix socket forwarding,
pause/route recovery, half-second delivery stalls and CPU governor restoration.
They do not certify projection, vehicle communication or audible audio quality.

Physical acceptance: pair a phone, establish wireless Android Auto, verify reconnect after power cycling and touch alignment, play media and test calls, pair/read the real ELM327 with ignition on, test all Bluetooth roles concurrently, verify actual internet routing, and finally verify fresh Cloud properties with valid credentials/location. Driver AP capability alone is not a successful projection test.

## Service and file reference

| Item | Location or command |
| --- | --- |
| Display service | `systemctl status unoq-car-display.service` |
| Projection CPU policy | `systemctl status unoq-projection-performance.service` |
| Telemetry service | `systemctl --user status unoq-car-telemetry.service` |
| App Lab backend | `systemctl --user status unoq-vehicle-console` |
| Native console launcher | `systemctl --user status unoq-vehicle-launcher` |
| Bluetooth media forwarding | `systemctl --user status mpris-proxy.service` |
| Bluetooth pause/resume status | `systemctl --user status unoq-bluetooth-playback-status.service` |
| Pending RadioSat audio capture | `systemctl --user status unoq-radio-audio-capture.service` |
| Imported app | `arduino-app-cli app ps` / the path returned by import |
| Console settings / recordings | `APP_DIR/data/settings.json` / `APP_DIR/data/motion.sqlite` |
| Race Monitor history | `APP_DIR/data/race-results.json` (20 results; active timers do not resume) |
| Vehicle / OBD recordings | `APP_DIR/data/vehicle.sqlite` (20 sessions; CSV from Diagnostics → Recordings → Vehicle / OBD) |
| Native CSV downloads | `~/Downloads/VehicleConsole/` |
| Saved diagnostic scan | `~/.local/state/unoq-car-computer/diagnostics.json` |
| Last pre-clear scan | `~/.local/state/unoq-car-computer/diagnostics-before-clear.json` |
| Fault first/last console observations | `~/.local/state/unoq-car-computer/fault-history.json` |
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

Stereo music buffering uses a separate `LIVI_OUTPUT_BIN` relay. For its
pass-through/stock rollback controls, see
[projection audio buffering](use-and-troubleshooting.md#projection-audio-buffering).
To disable the projection CPU policy and restore the previous governors, run
on the board:

```sh
sudo systemctl disable --now unoq-projection-performance.service
```

Re-enable it with `sudo systemctl enable --now unoq-projection-performance.service`.
This policy uses the supported governor; it does not override thermal limits
or overclock the board.

## Radio kernel update

The connected board booted Arduino `7.0.14-arduino1+` successfully on December 5,
2026. The Waveshare DSI panel, Goodix touch, soundcard and Console WebUI passed
health checks. The update addresses the radio defect reported by Humdrum, but
audio/map stutter remains; it is not a demonstrated projection-performance fix.

For another board still running Arduino **7.0.0**, first install/start Vehicle
Console and stop recordings/timers. Download this exact official ARM64 package
on the board, or download it on your computer and copy it to the same board path:

```sh
curl -fL 'https://apt-repo.arduino.cc/pool/main/l/linux-upstream/linux-image-7.0.14-arduino1%2B_7.0.14-gf2e5cd16ede5-1_arm64.deb' -o /tmp/unoq-radio-kernel.deb
sudo python3 ~/unoq-car-computer/scripts/upgrade-radio-kernel.py prepare --package /tmp/unoq-radio-kernel.deb
sudo reboot
```

The helper checks SHA-256
`c155f95ad39e69800ded3ba0f52e8bd7654d5f03f8e4875d7016a6d7a486f7d3`,
backs up the loader configuration/device trees and retains the previous kernel.
It reloads the existing carrier/display setup and prepares a one-attempt boot
entry. Boot counting works even with this board's read-only EFI variables.
The temporary health check explicitly selects the previous kernel and restores
its device trees before rebooting on a failed display/touch/audio/app check.
It disables itself after success. Preparation does not reboot or reflash the MCU
and refuses newer kernels, active timers/recordings and repeat trials with an
existing backup. Inspect that backup before attempting another trial.
Failed installation hooks restore the saved loader and device trees before
returning an error. Missing driver files count as failed health checks, allowing
the boot guard to recover rather than exiting early.
If boot counting selects the old kernel before the new boot reaches the guard,
the guard restores the old shared device trees and reboots once with itself
disabled, so the retained kernel uses its original hardware definitions.

Backups and `health.json` are under
`/var/lib/unoq-car-computer/radio-kernel/`. After a successful boot, a manual
rollback uses the retained entry and device trees:

```sh
sudo python3 ~/unoq-car-computer/scripts/upgrade-radio-kernel.py rollback
sudo reboot
```

The original connected-board trial used the same package, boot counting and
health checks; its backup was subsequently copied to this standard path.
The reusable helper's boot selection/recording guards have regression tests;
its entire preparation workflow has not been rerun on a second board.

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
