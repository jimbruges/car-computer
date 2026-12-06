# Install the complete head unit

[Overview](../README.md) · [Update / recovery](maintenance.md)

Install two parts: **LIVI and the board services**, then the **Vehicle Console
App Lab app**. Modulino Movement is optional and has its own MCU sketch.

## Before you start

| Required | Check |
| --- | --- |
| UNO Q running Debian ARM64 | Checked on the 4 GB model with Debian 13.2. |
| Waveshare UNO-Q-DSI-TOUCH-10.1A and media carrier | Configure/power it using the [vendor guide](https://docs.waveshare.com/UNO-Q-DSI-TOUCH-10.1A/Getting-Started). |
| Arduino App Lab | Installed and able to connect to the UNO Q. |
| Internet on the board | Needed for Debian packages and first App Lab preparation. |
| Board’s `arduino` sudo password | Used only for base Linux installation. |
| Mac/Linux computer | Python 3, Git, ADB and access to this private repository. |

The installer expects the carrier setup to be complete. On the tested board,
`display=10-dsi-touch-a` is enabled and both cameras are disabled. It does not
configure the carrier or reflash Linux. Phone projection is wireless; ADB is
used during setup.

## 1. Download and package on your computer

```sh
git clone https://github.com/jimbruges/unoq-car-computer.git
cd unoq-car-computer
python3 scripts/fetch-artifacts.py
python3 scripts/package-vehicle-app.py artifacts/vehicle-console.arduino-app.zip
```

LIVI’s release/source pins and checksum are in
[versions.json](../config/versions.json); App Lab/MCU versions are in
[app-lab-versions.json](../config/app-lab-versions.json). Downloads and the ZIP
are stored in ignored `artifacts/`. The ZIP includes the console’s fonts and
themes, Python and assets. It excludes recordings/settings and MCU firmware.

## 2. Find ADB, select the board and deploy

If ADB is on your PATH:

```sh
adb devices -l
python3 scripts/deploy.py --adb adb --serial YOUR_BOARD_SERIAL
adb -s YOUR_BOARD_SERIAL shell -t bash
```

If Arduino installed ADB outside PATH, use its actual executable. Example for
Mac; the installed version may differ:

```sh
ADB="$HOME/Library/Arduino15/packages/arduino/tools/adb/32.0.0/adb"
"$ADB" devices -l
python3 scripts/deploy.py --adb "$ADB" --serial YOUR_BOARD_SERIAL
"$ADB" -s YOUR_BOARD_SERIAL shell -t bash
```

Replace `YOUR_BOARD_SERIAL` with the serial from `devices -l`. Deployment stages
the repository and `artifacts/` in `/home/arduino/unoq-car-computer`; it does not
reboot, install packages or overwrite board configuration under `~/.config/`.
The final command opens an interactive terminal **on the board** as `arduino`.
App Lab’s board terminal or SSH is also suitable.

## 3. Install Linux services on the UNO Q

In the board terminal, run without an outer `sudo`:

```sh
UNOQ_WIFI_COUNTRY=GB bash ~/unoq-car-computer/scripts/install.sh
sudo reboot
```

Set the Wi-Fi country to where the board will operate; `GB` is an example.
Enter the board’s sudo password when requested. No host root access is needed.

This installs the pinned LIVI AppImage, root-owned helper, display/audio and
Bluetooth packages; configures landscape touch and the verified graphics/audio
workarounds; enables the display/telemetry services and switches the boot target
to the kiosk. Each board generates and retains its own Wi-Fi password. Cloud
remains disabled until provisioned.

The display launcher also enables the Navigation picture-in-picture relay,
which wraps the original compositor through LIVI's supported binary override.
No extra hardware or Python package is needed. On existing boards, deploy the
updated repository and restart `unoq-car-display.service` on the UNO Q to enable
it; updating App Lab assets alone does not start the relay. The separate app's
Recordings now lives inside Diagnostics. See [relay recovery](maintenance.md#projection-relay-recovery)
for the `UNOQ_PROJECTION_PIP=0` rollback.

Audio setup includes S16LE playback and real-time limits for both the
headless PipeWire session and LIVI's separate system service. Stereo PCM
music passes through a 1,000 ms buffer using LIVI's supported output override;
the stock binary remains unchanged. Video and mono navigation/call audio
are forwarded immediately. The installer also enables the CPU performance
governor while LIVI runs, with the former governor restored when it stops.
Kernel frequency/thermal limits remain active. LIVI's native dashboard is
disabled to avoid advertising a second phone video stream; Vehicle Console
continues receiving OBD data independently.
For an existing board, [apply the audio update](use-and-troubleshooting.md#audio-glitches-and-humdrum-findings)
after deploying the new source. It uses board sudo only.

Bluetooth setup also enables BlueZ's phone-player export and synchronizes
LIVI's receiver-facing playback status with the active Android Auto phone.
The Sony's physical play/pause controls use LIVI's player; exported track
information is available on a separate player and factory-display support
still needs testing. The native Console uses a private
D-Bus session so its button sounds do not compete for the radio's media
controls. Existing boards can apply
`bash ~/unoq-car-computer/scripts/configure-bluetooth-media.sh --restart`
as `arduino`, then reopen the Console. See
[RadioSat media controls](use-and-troubleshooting.md#radiosat-music-controls-and-track-information)
for the car acceptance checks and receiver-display limitations.

The tested board was updated separately to Arduino kernel `7.0.14-arduino1+`.
Display, touch, soundcard and WebUI passed a counted trial boot, with the
previous kernel/device trees retained. This is optional and is not performed
by the base installer; it has not resolved projection stutter. See the
[pinned package and fallback workflow](maintenance.md#radio-kernel-update).

After reboot, pair the Android phone with **UNO Q Car Computer** in **LIVI’s
device settings**. Check touch at the centre/corners and start Android Auto.
For speakers, select **LIVI Settings → Audio → Audio Output → Built-in Audio
Lineout playback** and start at low volume. Vehicle Console adds another audio
selection page in the next step.

The tested Pixel connected wirelessly. This board fell back to a 2.4 GHz AP;
the AP can replace its home-Wi-Fi connection. [Phone tethering](integrations.md#internet-and-location)
provides a separate Linux internet route when needed.

## 4. Import and prepare Vehicle Console

The base installer does **not** import the App Lab app. Open App Lab’s import
control on your computer and select
`artifacts/vehicle-console.arduino-app.zip`, or import the staged ZIP from a
fresh board terminal:

```sh
arduino-app-cli app import ~/unoq-car-computer/artifacts/vehicle-console.arduino-app.zip --format json
```

Use the imported directory reported by that command or shown in App Lab.
The example board uses the path below; another import can have a different name:

```sh
APP_DIR="$HOME/ArduinoApps/vehicle-console-arduino-app"
arduino-app-cli app start "$APP_DIR"
```

This first start prepares the app’s Python/brick runtime and may download
packages. Wait until its WebUI is available. Missing OBD/Movement hardware
shows unavailable readings and does not prevent using the app.

## 5. Link the app and enable boot/start controls

In the same board terminal:

```sh
python3 ~/unoq-car-computer/scripts/configure-vehicle-app.py "$APP_DIR" --autostart
```

The helper creates the private socket link to the existing OBD owner, restarts
telemetry and installs user services for the prepared backend/native launcher.
It preserves the app’s data and does not restart LIVI or flash the MCU. Boot
uses the already prepared Python runtime; complete step 4 first.

Tap **LIVI’s native camera icon** to open the console. From Android Auto, use
its return-to-car control first to reveal LIVI’s menu. **Return to LIVI** closes
the app window and selects projection. The camera shortcut changes its
destination while the independent launcher runs; no LIVI fork is installed.
To keep the stock camera destination, configure with `--no-native-launcher`.

Verify:

```sh
systemctl --user is-active unoq-car-telemetry unoq-vehicle-console unoq-vehicle-launcher
python3 ~/unoq-car-computer/scripts/open-vehicle-console.py --check-ui --check-return
```

You can also open the app through App Lab’s WebUI on port 7000. On the physical
screen, native recovery/exit controls remain available if the backend fails.

For an optional hardware-input regression check, close the console and stop
its launcher, then test a bounded contact through the configured Goodix input,
Wayland and WebKit. It opens/cancels pickers without changing saved readings;
keep hands off the screen during the check. Omit `--touch-check-slot` to check
every currently present numeric panel (about two minutes).

```sh
systemctl --user stop unoq-vehicle-launcher
python3 ~/unoq-car-computer/scripts/open-vehicle-console.py --check-native-touch-holds --touch-check-slot vehicle-0 --check-return
systemctl --user start unoq-vehicle-launcher
```

## 6. Set up devices and appearance

| Settings category | Action |
| --- | --- |
| OBD adapter | Power the ELM327 in the car with ignition on; search, pair and select. PIN `1234` or `0000` is common. |
| Audio output | Select Lineout for speakers, Headphones for aux, or pair/connect an A2DP receiver. |
| Readings | Choose base Vehicle/Race layouts with Automatic/Custom, or use All screen readings to replace any numeric panel and restore its default. Available/All readings filters keep new OBD choices manageable; Export OBD capabilities saves the ECU support evidence. |
| Modulino | Once firmware is installed, choose mounting axes, save and calibrate at rest. |
| Appearance | Choose Renault LCD/Night, Arduino, Rally, Ice or the classic amber themes. |

An ELM327 connection and diagnostic scan were confirmed in the car. Bluetooth
audio subsequently played but was choppy; the latest playback changes still
need another car test. Start exportable logs with **Vehicle → Record vehicle**,
and tap a diagnostic code for its offline description. Code clearing is a
separate confirmed operation while parked with engine off and ignition on.
[Device setup](vehicle-console.md#device-settings) explains status and retries.
Settings opens from the header beside Theme. Hold any numeric panel for **three
seconds** to change its reading; the progress line fills before the picker opens.
**Original** restores its underlying reading. All-screen choices, full layouts
and Automatic mode are in **Settings → Readings**. **Settings → Race setup** holds
shift RPM and distance targets; [the timing guide](race-monitor.md) explains its sources.

## 7. Optional: add Modulino Movement

Connect Movement to the UNO Q’s Modulino/Qwiic connector. It needs the pinned
MCU sketch in addition to the Python app. The repeatable boot setup above uses
**a Python-only imported app with the sketch flashed separately**.

For the checked Arduino core, download locked libraries on your computer,
then deploy again:

```sh
python3 scripts/fetch-mcu-libraries.py
python3 scripts/deploy.py --adb adb --serial YOUR_BOARD_SERIAL
```

On the UNO Q, with `arduino:zephyr@1.1.0` installed:

```sh
python3 ~/unoq-car-computer/scripts/build-vehicle-mcu.py
python3 ~/unoq-car-computer/scripts/flash-vehicle-mcu.py --flash
```

The flash helper backs up the MCU first and replaces its current sketch.
Keep power connected until it finishes; Linux does not need rebooting.
[The firmware guide](vehicle-console.md#movement-firmware) covers versions and
an alternative App Lab package containing a sketch. That package flashes on
Run and is not the Python-only autostart app.

## Update an existing board

From your computer, update this checkout, rebuild the app ZIP and deploy:

```sh
git pull --ff-only
python3 scripts/package-vehicle-app.py artifacts/vehicle-console.arduino-app.zip
python3 scripts/deploy.py --adb adb --serial YOUR_BOARD_SERIAL
```

On the board, use the existing imported app path:

```sh
APP_DIR="$HOME/ArduinoApps/vehicle-console-arduino-app"
python3 ~/unoq-car-computer/scripts/update-vehicle-app.py "$APP_DIR"
```

The updater stops/restarts the console backend and telemetry, copies Python
and assets into App Lab’s separate imported directory, and reloads the active
native launcher. It keeps `data/`, the manifest/runtime, board config and MCU
firmware, and backs up the previous app code. Stop any active recording first.
Simply deploying the repository does not update the imported app.

For a future change to bricks/Python requirements, re-import/prepare the
appropriate release rather than reusing the old runtime. If this update adds
system dependencies missing on an older board, install the packages listed in
`scripts/install.sh`; the app updater does not run apt.

Only apply these separately when display/audio configuration changes:

```sh
bash ~/unoq-car-computer/scripts/restart-display.sh
bash ~/unoq-car-computer/scripts/configure-audio.sh --restart
sudo python3 ~/unoq-car-computer/scripts/configure-audio-realtime.py --apply
sudo python3 ~/unoq-car-computer/scripts/projection-performance.py install --apply
```

These briefly interrupt projection/audio. A full installer rerun also works
but restores its original projection baseline. It preserves paired devices,
Wi-Fi credentials and audio output/volume settings.

The December 5 update needs the real-time/performance commands above as well
as the App Lab update. The real-time command also restarts active LIVI to load
the music relay. For existing installations, disable LIVI's native dashboard
in its Display settings; this prevents the auxiliary phone video feed. Keep
the main projection at 1280×800 / 30 fps. New installations configure this
automatically. [Playback comparison and rollback](use-and-troubleshooting.md#projection-audio-buffering)
describes the 1,000 ms music delay and what still needs a car test.

The installation is repeatable, with pinned LIVI/MCU assets and a per-board
package inventory; Debian/Python repositories are still used, so it is not a
bit-identical disk image. [Maintenance](maintenance.md) lists logs, backups and
rollback commands; [evidence](evidence.md) describes privileged helper scoping.
