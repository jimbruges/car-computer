# UNO Q car computer

Turn an Arduino UNO Q and the Waveshare 10.1-inch DSI touchscreen into a wireless Android Auto display, with built-in speaker audio, a Bluetooth OBD telemetry bridge, an independent App Lab vehicle console and optional Arduino Cloud publishing.

**Based on LIVI by Lasse Heitgres.** This repository provides the pinned software, board configuration, installer and telemetry services for repeating the setup on another UNO Q.

[Installation](docs/setup.md) · [Vehicle Console / Movement](docs/vehicle-console.md) · [Audio and troubleshooting](docs/use-and-troubleshooting.md) · [OBD and Cloud](docs/integrations.md) · [Themes](docs/themes.md) · [Maintenance](docs/maintenance.md)

![LIVI upstream Android Auto screenshot showing its navigation interface](docs/screenshots/aa.png)

*Android Auto UI example from LIVI 10.6.0. This is an upstream screenshot; the connected UNO Q has separately been tested with a Pixel 7a. [Screenshot sources and attribution](docs/screenshots/README.md).*

> **CarPlay needs additional authentication hardware.** LIVI requires an Apple MFi coprocessor over I²C or a networked LIVI Link. Under this project's no-additional-hardware constraint, CarPlay is disabled.

## What works today

Observed on the connected board on **December 2–3, 2026**:

| Feature | Status | Details |
| --- | --- | --- |
| Landscape display and touch | **Verified** | 1280×800 landscape; touch aligned at the centre and corners. |
| Wireless Android Auto | **Verified** | Pixel 7a connected; H.265 hardware decoding at 1280×720. |
| Display speaker audio | **Verified** | User heard Android Auto music after the 16-bit PipeWire fix. |
| Start at boot | **Verified** | Display and telemetry services start automatically. |
| Renault-inspired amber colours | **Implemented; live configuration verified** | Reversible native UI preset, with dark and orange-backlight modes. Custom LCD font/layout is a concept. |
| Independent App Lab Vehicle Console | **Verified** | Open from LIVI's native reverse-camera button; five amber pages and return to projection checked through real Wayland touch routing. |
| Modulino Movement G-force recording | **Verified on the bench** | MCU → RouterBridge → App Lab; stationary calibration and real CSV recording passed. |
| Standard OBD fault codes/readiness | **Implemented; car test pending** | Reuses the single ELM327 owner; read-only stored/pending/permanent codes. |
| Animation smoothness | **Needs work** | Scrolling is jerky; 60 fps and lower main resolution did not help. |
| Bluetooth ELM327 telemetry | **Implemented; hardware test pending** | Service is running. Adapter has not yet been powered in the car. |
| Device pairing and audio settings | **Implemented; UI/discovery/routing verified** | Guided OBD pairing, A2DP receiver connection, live output/volume controls and Modulino mounting/calibration. Real ELM/car-audio pairing still pending. |
| Phone internet via Bluetooth tethering | **Verified** | Pixel supplied DHCP/default route and working DNS/HTTPS alongside projection Wi-Fi; reconnect enabled. |
| Arduino Cloud | **Implemented; provisioning pending** | Internet uplink checked; per-board credentials and real delivery still pending. |
| Phone GPS export | **Not configured** | A location producer is still required. |
| CarPlay / direct CAN | **Unavailable in this setup** | CarPlay needs authentication hardware; direct CAN transport is not implemented. |

The checked configuration is Debian 13.2 ARM64, kernel `7.0.0-g122c2c22d838`, 4 GB RAM and LIVI **10.6.0**. See [hardware observations](docs/evidence.md) and [validation results](docs/validation.md) for the evidence and remaining tests.

## Hardware and connections

| Item | Purpose |
| --- | --- |
| Arduino UNO Q | Runs LIVI, Bluetooth/Wi-Fi, audio and telemetry services. |
| Waveshare UNO-Q-DSI-TOUCH-10.1A | DSI display, I²C touch and two built-in speakers through the media carrier. |
| Compatible power supply | Power the board/display according to the Waveshare setup guide. |
| Android phone | Wireless Android Auto; the tested phone is a Pixel 7a. |
| Bluetooth Classic ELM327 mini, optional | Reads vehicle-supported OBD-II current-data PIDs. BLE variants need a different driver. |
| Modulino Movement, optional | Connects to the UNO Q's MCU over the Modulino/Qwiic connector; accelerometer and gyro recording. |

```mermaid
flowchart LR
    Phone[Android phone] <-->|Wi-Fi projection + Bluetooth setup| LIVI
    subgraph Board[Arduino UNO Q]
        LIVI[LIVI head unit]
        OBD[OBD telemetry bridge]
        History[Local snapshot + SQLite history]
        Publisher[Optional Cloud publisher]
        OBD -->|Telemetry HTTP| LIVI
        OBD --> History
        History --> Publisher
    end
    LIVI <-->|DSI video + touch + audio| Display[Waveshare touchscreen and speakers]
    Adapter[ELM327 in the car] -.->|Bluetooth Classic serial| OBD
    LIVI -.->|Optional Bluetooth A2DP| Car[Car speakers]
    Publisher -.->|Verified internet uplink required| Cloud[Arduino Cloud]
    Phone -->|Tested Bluetooth PAN internet| Publisher
```

Dashed connections still need vehicle/cloud testing. Local telemetry history continues without an internet connection. [Vehicle Console architecture](docs/vehicle-console.md#source-boundaries-and-future-can) shows the App Lab/MCU path.

## Install on another UNO Q

Use a Mac or Linux computer with Python 3, Git and ADB. The GitHub repository is private, so cloning requires access to `jimbruges/unoq-car-computer`.

**On your computer:**

```sh
git clone https://github.com/jimbruges/unoq-car-computer.git
cd unoq-car-computer
python3 scripts/fetch-artifacts.py
adb devices -l
python3 scripts/deploy.py --adb /path/to/adb --serial YOUR_BOARD_SERIAL
```

The fetch script verifies the pinned LIVI AppImage checksum. Deployment stages files on the board without rebooting it. [Full installation instructions](docs/setup.md) include carrier setup, finding ADB and opening a board terminal.

**In a terminal on the UNO Q, as `arduino`:**

```sh
UNOQ_WIFI_COUNTRY=GB bash ~/unoq-car-computer/scripts/install.sh
sudo reboot
```

Use the Wi-Fi country where the board will operate. Enter the **board's** sudo password when requested; installation does not need root on your computer. Each board generates and preserves its own Wi-Fi password.

After reboot, pair the phone with **UNO Q Car Computer** in LIVI's device settings. Check touch alignment, start Android Auto and play music. The tested board uses a 2.4 GHz AP because its firmware rejected the requested 5 GHz channel.

## Choose where audio plays

Open **Vehicle Console → Settings → Audio output** to pair an audio receiver, select an output, set volume and play a test tone. LIVI’s **Settings → Audio → Audio Output** also remains available:

| Output | Use |
| --- | --- |
| **Built-in Audio Lineout playback** | Display speakers; mono speaker connection. |
| **Built-in Audio Headphones playback** | Stereo MIC-IN/HPH jack; jack playback still needs testing. |
| **The car's Bluetooth output** | Car speakers after A2DP pairing; not yet tested with the car. |

Keep **Disable Audio** off and start with a low **Head Unit** volume. The installer applies the verified `S16LE` / 48 kHz workaround to the two built-in playback nodes. [Audio setup and troubleshooting](docs/use-and-troubleshooting.md#audio) cover updating an existing installation and rolling it back.

## Connect the OBD adapter

1. Plug the ELM327 into the car's OBD-II port and turn ignition on.
2. Bring the UNO Q within Bluetooth range and close any phone app using the adapter.
3. Tap LIVI’s camera icon → **Vehicle Console → Settings → OBD adapter → Search for devices**.
4. Choose the ELM327 and tap **Pair**. Start with PIN **1234**, then try **0000** if needed. **Other PIN…** opens a touch keypad.
5. Pairing saves/selects the adapter and reconnects telemetry automatically. Check the connection status, then open **Vehicle** or **Diagnostics**. The serial channel defaults to 1; Settings lets you change it if required.

[The OBD guide](docs/integrations.md#bluetooth-elm327-mini) covers the settings flow and terminal fallback. Supported values include speed, RPM, temperatures, throttle, fuel percentage and ECU voltage when the vehicle exposes them. Readings expire individually after 15 seconds.

## Interface examples

| Settings | Telemetry dashboard |
| --- | --- |
| ![LIVI upstream settings menu, including Audio, Video and Connections](docs/screenshots/settings.png) | ![LIVI upstream telemetry dashboard with sample gauges and navigation](docs/screenshots/telemetry.png) |

*These are credited LIVI UI examples, not captures of this board or live readings from the user's car. Dashboard examples include gear/navigation features beyond the generic OBD bridge. [Sources and license notices](docs/screenshots/README.md).*

## Vehicle Console: App Lab, motion and diagnostics

An independent Arduino App Lab app adds vehicle readings, G-force recording,
standard OBD diagnostics, device settings and CSV export. It uses Arduino's WebUI brick, with a
small GTK/WebKit window on the display. **Tap LIVI's native reverse-camera
button to open it.** **Return to LIVI** closes the app window and selects
projection. The integration reuses the existing camera button and runs as a
separate user service, with unmodified LIVI and no floating launcher.

During Android Auto, use the phone interface's return-to-car control to reach
LIVI's menu first. Its camera button is in the native side navigation bar.
The setup below installs this integration automatically; adding a separate new
navigation tab would require a custom LIVI UI build.

| G forces · dark amber | G forces · orange backlight |
| --- | --- |
| ![Actual Vehicle Console dark amber page with live stationary Movement data](docs/screenshots/vehicle-console-motion-dark.png) | ![Actual Vehicle Console orange-backlight page with live stationary Movement data](docs/screenshots/vehicle-console-motion-light.png) |

*Actual app WebKit captures from the connected UNO Q on December 3, 2026.
Readings are from the attached module at rest after calibration, not a driving test.*

![Vehicle Console OBD pairing settings on the UNO Q](docs/screenshots/vehicle-console-settings-obd.png)

**Settings** groups OBD pairing, Bluetooth/wired audio outputs and Modulino setup. The launcher checks the real app endpoint before opening a window. A backend outage shows native recovery controls with **Return to LIVI**, independent of the web server. Both failure paths were tested on the board.

The Arduino sketch samples Modulino Movement on `Wire1` and sends bounded,
timestamped batches through RouterBridge. The app stores raw acceleration,
gyro and calibrated G forces locally. Stationary calibration and a five-second
CSV export with 443 real samples passed. This is a motion recorder; accurate
Dragy-style speed/distance timing is not implemented.

Standard fault codes/readiness use the existing ELM327 connection. A separate
decoded-signal adapter is prepared for a future MCU CAN node, with source
priority and expiry independent of the UI. The adapter's live vehicle test and
CAN hardware/vehicle signal map remain pending.

```sh
# On your computer: import this ZIP in App Lab, then Run it.
python3 scripts/package-vehicle-app.py /tmp/vehicle-console.arduino-app.zip

# On the UNO Q, after importing/running the Python-only app:
python3 ~/unoq-car-computer/scripts/configure-vehicle-app.py \
  /home/arduino/ArduinoApps/vehicle-console-arduino-app --autostart
```

[Vehicle Console guide](docs/vehicle-console.md) covers the imported app path,
MCU package/offline build, calibration, startup, screenshots and CAN contracts.
The default package is Python only; `--with-mcu` includes the Movement sketch
and replaces the existing MCU sketch when Run in App Lab.

## Orange LCD theme

An optional native colour preset recalls 2000s Renault amber displays. It includes orange text on dark and dark text on orange-backlight modes, plus a restore command. Android Auto retains its phone-rendered styling.

**On the UNO Q:**

```sh
python3 ~/unoq-car-computer/scripts/set-theme.py renault-orange
```

Add `--mode light` for the orange backlight, or use `restore` to return to your previous colours. [Theme guide and interactive concept](docs/themes.md).

![Original concept of a Renault-era orange LCD interface with dark text on an orange backlight](docs/themes/renault-light.png)

*Design concept, not a board screenshot. The colour preset is implemented; this dot-matrix font and custom page layout would need a native LIVI UI build.*

## Guides and project layout

| Guide | What it covers |
| --- | --- |
| [Installation](docs/setup.md) | Carrier prerequisites, ADB, pinned downloads, deployment and boot setup. |
| [Using the display](docs/use-and-troubleshooting.md) | Audio selection, graphics fix, animation trials and quick diagnosis. |
| [OBD, internet and Cloud](docs/integrations.md) | Pairing, supported readings, GPS input, cloud properties and CAN limits. |
| [Vehicle Console](docs/vehicle-console.md) | Independent App Lab app, motion recording, diagnostics, MCU setup and extension contracts. |
| [Maintenance and rollback](docs/maintenance.md) | Tests, service commands, local files and returning to the desktop. |
| [Orange LCD theme](docs/themes.md) | Applying/restoring amber colours and exploring the original LCD concept. |
| [Evidence](docs/evidence.md) / [Validation](docs/validation.md) | Sources, observed behaviour and unverified features. |

| Directory | Contents |
| --- | --- |
| `scripts/` | Fetch, deploy, install, configuration and diagnostic tools. |
| `carcomputer/` | OBD transport, telemetry state and optional Cloud publisher. |
| `apps/vehicle-console/` | Independent App Lab WebUI, signal adapters, calibration and bounded motion recordings. |
| `firmware/vehicle-sensors/` | Arduino RouterBridge/Modulino sketch, pinned profile and library checksums. |
| `config/` | Version pins, default settings, colour presets and WirePlumber audio rule. |
| `systemd/` | Display, telemetry and Cloud service templates. |
| `tests/` | PID parsing, freshness, persistence, HTTP, Cloud SDK and theme rollback checks. |

LIVI retains its GPL-3.0-or-later license and additional attribution terms. Downloads and screenshots preserve its license notices; upstream source is pinned in [config/versions.json](config/versions.json). Board credentials, paired-device data, diagnostics and downloaded artifacts are excluded from Git.
