# UNO Q car computer

An Android Auto head unit for the **Arduino UNO Q + Waveshare 10.1-inch
DSI touchscreen**, with display-speaker audio and a separate Arduino App Lab
**Vehicle Console** for OBD diagnostics, Bluetooth device setup and Modulino
Movement recording and Race Monitor.

LIVI runs projection; Vehicle Console runs alongside it. This repository pins
the software and supplies the board configuration, installer and app packages.
**Based on LIVI by Lasse Heitgres.**

[Hardware](docs/hardware.md) · [Install](docs/setup.md) · [Vehicle Console](docs/vehicle-console.md) ·
[Themes](docs/themes.md) · [Race Monitor](docs/race-monitor.md) · [OBD / internet / Cloud](docs/integrations.md) ·
[Troubleshooting](docs/use-and-troubleshooting.md) · [Update / recovery](docs/maintenance.md)

![R.S. Monitor theme in Vehicle Console on the UNO Q](docs/screenshots/vehicle-console-rs-monitor.png)

*Actual app screenshot from the UNO Q. Car readings remain blank until an OBD
adapter is connected. [Screenshot provenance](docs/screenshots/README.md).*

## What works

| Feature | Status |
| --- | --- |
| Landscape display and touch | Verified at 1280×800. |
| Wireless Android Auto | Connects with a Pixel 7a using full-resolution hardware decoding. Map movement and scrolling remain sluggish in current tests. |
| USB Android Auto | Verified with a powered replacement dongle and Pixel 7a. Maps feels smoother and music stays clean; sampled feed delivery reached about 28–30 records/s. [Comparison and measurement limits](docs/projection-options.md#usb-versus-wi-fi-observed-performance-6-december-2026). |
| Display-speaker audio | Music verified with the included 16-bit PipeWire workaround. |
| Vehicle Console | Four fixed main screens plus header Settings; opens from LIVI’s camera icon and returns to projection. |
| OBD setup and diagnostics | ELM327 and scan confirmed in the car. Saved car tests confirm 19 data PIDs and 27 populated readings. Vehicle pages show every supported value; 97 standard PID decoders cover other cars. |
| Navigation picture | Full projection beside vehicle readings. Physical map taps/drags and AA exit back to the full LIVI display confirmed; physical pinch assessment pending. |
| Vehicle logging | Start/stop OBD/CAN sessions from Vehicle or Diagnostics → Recordings; timestamped CSV with gaps and source labels. |
| Bluetooth audio | Car pairing/playback tested. Bench audio is more stable after retry/buffer changes; sustained car playback is still pending. |
| Modulino Movement | Real MCU → RouterBridge samples, stationary calibration and CSV recording verified on the bench. |
| Race Monitor | Independent automatic/custom OBD/CAN instruments, G forces, shift cue, estimated 0–30 / 0–60 / 0–100, ⅛/¼ mile and distance runs, trip average/top speed and manual laps; real car timing acceptance pending. |
| Console themes | Eight presets, including original orange-on-black R.S. Monitor, Renault LCD/Night, Arduino, Rally and Ice. |
| Phone internet | Bluetooth tethering verified alongside wireless projection. |
| Arduino Cloud / GPS | Publisher prepared; credentials and a fresh location source still needed. |
| Direct MCU CAN | Extension boundary prepared; hardware driver and vehicle map still needed. |

**CarPlay requires additional authentication hardware.** LIVI needs an MFi
coprocessor or LIVI Link; CarPlay is disabled under this project’s
no-additional-hardware constraint.

Checks were made on December 2–6, 2026, using a 4 GB UNO Q, Debian 13.2 and
LIVI 10.6.0. The tested board now runs Arduino kernel `7.0.14-arduino1+`, with
the former kernel retained. [Validation](docs/validation.md) distinguishes board tests from
features still awaiting the car or Cloud provisioning.

## Hardware

- Arduino UNO Q (tested on 4 GB)
- Waveshare UNO-Q-DSI-TOUCH-10.1A display with its media carrier
- A USB PD 12 V car charger
- An Android phone with Android Auto
- A Bluetooth Classic ELM327 OBD2 adapter
- Optional: Modulino Movement, a powered USB-C PD/OTG hub for wired Android Auto, and the 3D-printed case and mounts in [`cad/`](cad/README.md)

[Full parts list, screws and print settings](docs/hardware.md).

## Install

You need the configured Waveshare display/carrier, an internet-connected UNO Q,
Arduino App Lab, and a computer with Python 3, Git and ADB. The board’s `arduino`
user needs sudo for the base installation.

**On your computer:**

```sh
git clone https://github.com/jimbruges/unoq-car-computer.git
cd unoq-car-computer
python3 scripts/fetch-artifacts.py
python3 scripts/package-vehicle-app.py artifacts/vehicle-console.arduino-app.zip
adb devices -l
python3 scripts/deploy.py --adb adb --serial YOUR_BOARD_SERIAL
adb -s YOUR_BOARD_SERIAL shell -t bash
```

**In that UNO Q terminal:**

```sh
UNOQ_WIFI_COUNTRY=GB bash ~/unoq-car-computer/scripts/install.sh
sudo reboot
```

Use your actual Wi-Fi country. After reboot, pair the phone in LIVI’s device
settings. Then import/run the staged Vehicle Console ZIP in App Lab and link
its imported directory:

```sh
arduino-app-cli app import ~/unoq-car-computer/artifacts/vehicle-console.arduino-app.zip --format json
# Use the imported directory reported above; this is the example board’s path:
APP_DIR="$HOME/ArduinoApps/vehicle-console-arduino-app"
arduino-app-cli app start "$APP_DIR"
python3 ~/unoq-car-computer/scripts/configure-vehicle-app.py "$APP_DIR" --autostart
```

[The complete installation guide](docs/setup.md) covers carrier prerequisites,
finding Arduino’s ADB, App Lab import, optional Movement firmware and checks.
The default ZIP is Python only; Movement firmware is installed separately.

## Use it

In Android Auto, use its return-to-car control to reach LIVI, then tap LIVI’s
**camera icon** to open Vehicle Console. **Return to LIVI** closes the app and
selects projection. The launcher checks the real app endpoint; a backend outage
shows native recovery controls with an exit button.

Recordings, trip statistics and race timers keep running after returning to
LIVI. Reopening shows the same session. Motion captures stop after two minutes /
15,000 samples; vehicle logs after four hours / 100,000 rows. Backend restarts
end active sessions and keep saved logs.

Phone route guidance can appear above the instruments: next turn, distance,
road and ETA when supplied by Android Auto. Toggle it in **Settings → Appearance →
Phone navigation**. The separate **Navigation** bottom tab shows the full
phone picture beside speed, RPM and calibrated horizontal G. Select Maps in
LIVI before opening it. The native window supports map taps, drags and pinch
gestures after loading the updated touch relay. It reuses decoded video through
a small compositor relay, keeping LIVI unmodified. Browser access shows a
placeholder. A live Pixel route test is still pending; neither view supplies
phone GPS coordinates to telemetry.

| Console page | Purpose |
| --- | --- |
| Vehicle | Paged supported OBD values, editable cards, trip averages and peaks/minima. |
| Race Monitor | Instruments, G forces with calibration/recording, Performance and manual Laps. |
| Diagnostics | Fault codes, readiness and a Recordings sub-tab with vehicle/motion CSV exports and race results. |
| Navigation | Phone projection with map touch controls beside speed, RPM and calibrated horizontal G. |
| Header Settings | OBD pairing, audio, instrument choices, Modulino mounting, appearance and race setup. |

For OBD, plug the ELM327 into the car, turn ignition on and close competing
phone apps. Open **Settings → OBD adapter → Search for devices**, choose the
adapter and pair; common PINs are `1234` and `0000`. Pairing selects the adapter
and reconnects telemetry automatically.

For audio, open **Settings → Audio output**. Choose **Display speakers · Lineout (mono)** for the
speakers, **Aux / headphones · stereo jack** for the MIC-IN/HPH jack, or pair/connect an A2DP
receiver and select its output. Start at a low volume. The speaker Line Out
connection and display speakers share a mono route; use the stereo jack for
aux playback with the speakers switched off.
The saved **Display speakers: enabled/disabled** switch can silence that mono
route. Selecting Aux or Bluetooth keeps speakers silent even when enabled.

The launcher buffers stereo PCM music by 1,000 ms to absorb measured delivery
pauses. It keeps video and mono call/navigation audio on their original paths.
CPU performance policy, audio real-time limits and lighter backend work are
included in the installer. [Audio/projection troubleshooting](docs/use-and-troubleshooting.md)
explains the delay, validation limits and rollback controls.

Paired adapters/receivers have **Disconnect** to pause reconnects and
**Forget…** to remove pairing after confirmation. Logs and scans are retained.
After a failed connection, automatic OBD/receiver retries wait while phone
projection is active, avoiding repeated paging of an absent device on the
shared radio. **Reconnect / Connect & use** always requests a new attempt.

[USB Android Auto](docs/projection-options.md) is verified on this board with
hardware H.265 decoding at the retained 30 fps setting. I found
smoother Maps and clean music compared with Wi-Fi. The guide records the
performance samples, powered-dongle setup and timed USB/ADB rollback trial,
and compares a targeted LIVI fork with replacing the projection receiver.

The four large bottom buttons remain visible on every screen. Main screens
fit the display without scrolling; longer lists use pages. Settings may scroll.

For colours, tap **Theme** or open **Settings → Appearance**. The
R.S. Monitor option uses orange-red matrix lettering, outlined bars, an inverse
gear block and a dotted G-force grid on black. The other Renault options use
local matrix/segment fonts and an LCD/bezel treatment. Themes are
saved in the app; LIVI and Android Auto keep their own styling.

**Settings → Appearance → Button sounds** offers Soft click, LCD beep, Twin
chime and Off, with a separate volume slider and preview. The choice is saved
on the board. Sounds play locally through the device showing the app.

Movement shows raw readings including gravity until stationary calibration
succeeds. Vehicle’s header arrows page through all supported readings, with
three-second editing on every card. Race Monitor adds 0–30, 0–60, 0–100,
⅛/¼ mile and distance estimates plus trip average/top speed;
manual laps work without vehicle data. Phone GPS is not exposed by LIVI, so
location and automatic-lap controls are absent. [Timing limits](docs/race-monitor.md).

Vehicle and Race Monitor share a trip session. Dotted markers show running
averages; solid markers show vehicle peaks (minimum for fuel/battery), and the
G plot uses a dashed peak envelope. **Reset trip** in the header clears these
statistics after confirmation. They accumulate while other screens or LIVI
are open. App restart begins a new trip; G averages require calibration.
[How the averages work](docs/vehicle-console.md#trip-averages-and-peaks).

Choose instruments independently in **Settings → Readings**, or hold any numeric
reading for **three seconds** to change it from a popup. The same picker serves
Vehicle, every Race Monitor view, Diagnostics and Navigation. It includes OBD/CAN,
G forces, rotation, performance and lap metrics; **Original** always restores
the panel's underlying reading. **All screen readings** in Settings offers the
same choices without a hold. Each panel saves its own choice on the board.
Race Monitor uses one main value and up to three bars. Automatic mode follows
the car’s available data; display choices leave timing and logging inputs intact.

The [Twingo II RS OBD expansion](docs/twingo-rs-obd.md) adds load, manifold
pressure, ignition advance, fuel trims, oxygen/lambda values, accelerator/throttle
variants and other standard readings. The ECU selects what is supported;
**Export OBD capabilities** captures its masks and replies. Every decoded sensor
can join the display and CSV logs. Renault-specific ECU values need verified
definitions for the actual ECU revision.

## Project and maintenance

[Update an installed app](docs/setup.md#update-an-existing-board) using the
provided updater, which preserves its recordings, mounting and theme. The
repository source and App Lab’s imported app are separate directories.

| Directory | Contents |
| --- | --- |
| `scripts/`, `systemd/` | Fetch, install, package, update and boot helpers. |
| `carcomputer/` | Single-owner OBD transport, host settings and Cloud publishing. |
| `apps/vehicle-console/` | App Lab WebUI, processing, themes and recordings. |
| `firmware/vehicle-sensors/` | Pinned Arduino Movement/RouterBridge sketch. |
| `config/` | Version pins, board defaults and audio/native colour presets. |
| `tests/`, `docs/` | Contract tests, setup, screenshots and evidence. |

## Licence

This project is licensed under the [Mozilla Public License 2.0](LICENSE). LIVI is
downloaded at install time, not included here, and keeps its GPL-3.0-or-later
licence and attribution terms; the LIVI screenshots in `docs/screenshots/` are
covered by LIVI's licence ([NOTICE](docs/screenshots/NOTICE)).

Paired-device data, credentials, recordings and downloaded artifacts are
excluded from Git.
