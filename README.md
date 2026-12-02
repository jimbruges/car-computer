# UNO Q car computer

Turn an Arduino UNO Q and the Waveshare 10.1-inch DSI touchscreen into a wireless Android Auto display, with built-in speaker audio, a Bluetooth OBD telemetry bridge and optional Arduino Cloud publishing.

**Based on LIVI by Lasse Heitgres.** This repository provides the pinned software, board configuration, installer and telemetry services for repeating the setup on another UNO Q.

[Installation](docs/setup.md) · [Audio and troubleshooting](docs/use-and-troubleshooting.md) · [OBD and Cloud](docs/integrations.md) · [Themes](docs/themes.md) · [Maintenance](docs/maintenance.md)

![LIVI upstream Android Auto screenshot showing its navigation interface](docs/screenshots/aa.png)

*Android Auto UI example from LIVI 10.6.0. This is an upstream screenshot; the connected UNO Q has separately been tested with a Pixel 7a. [Screenshot sources and attribution](docs/screenshots/README.md).*

> **CarPlay needs additional authentication hardware.** LIVI requires an Apple MFi coprocessor over I²C or a networked LIVI Link. Under this project's no-additional-hardware constraint, CarPlay is disabled.

## What works today

Observed on the connected board on **December 2, 2026**:

| Feature | Status | Details |
| --- | --- | --- |
| Landscape display and touch | **Verified** | 1280×800 landscape; touch aligned at the centre and corners. |
| Wireless Android Auto | **Verified** | Pixel 7a connected; H.265 hardware decoding at 1280×720. |
| Display speaker audio | **Verified** | User heard Android Auto music after the 16-bit PipeWire fix. |
| Start at boot | **Verified** | Display and telemetry services start automatically. |
| Renault-inspired amber colours | **Implemented; live configuration verified** | Reversible native UI preset, with dark and orange-backlight modes. Custom LCD font/layout is a concept. |
| Animation smoothness | **Needs work** | Scrolling is jerky; 60 fps and lower main resolution did not help. |
| Bluetooth ELM327 telemetry | **Implemented; hardware test pending** | Service is running. Adapter has not yet been powered in the car. |
| Audio to the car over Bluetooth | **Hardware test pending** | Requires a car with A2DP media playback and testing concurrent Bluetooth roles. |
| Arduino Cloud | **Implemented; provisioning pending** | Needs per-board credentials and a verified internet uplink. |
| Phone internet and GPS export | **Not configured** | Projection alone has not been shown to provide either to Linux. |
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
```

Dashed connections still need vehicle/network testing. Local telemetry history continues without an internet connection.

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

Open **Settings → Audio → Audio Output** in LIVI:

| Output | Use |
| --- | --- |
| **Built-in Audio Lineout playback** | Display speakers; mono speaker connection. |
| **Built-in Audio Headphones playback** | Stereo MIC-IN/HPH jack; jack playback still needs testing. |
| **The car's Bluetooth output** | Car speakers after A2DP pairing; not yet tested with the car. |

Keep **Disable Audio** off and start with a low **Head Unit** volume. The installer applies the verified `S16LE` / 48 kHz workaround to the two built-in playback nodes. [Audio setup and troubleshooting](docs/use-and-troubleshooting.md#audio) cover updating an existing installation and rolling it back.

## Connect the OBD adapter

1. Plug the ELM327 into the car's OBD-II port and turn ignition on.
2. Bring the UNO Q within Bluetooth range and close any phone app using the adapter.
3. Pair/trust the adapter, find its RFCOMM channel and set `obd_address` / `obd_channel` in the board configuration.
4. Restart `unoq-car-telemetry` and verify fresh readings on LIVI's dashboard.

[The OBD guide](docs/integrations.md#bluetooth-elm327-mini) contains the pairing commands and configuration paths. Supported values include speed, RPM, temperatures, throttle, fuel percentage and ECU voltage when the vehicle exposes them. Readings expire individually after 15 seconds.

## Interface examples

| Settings | Telemetry dashboard |
| --- | --- |
| ![LIVI upstream settings menu, including Audio, Video and Connections](docs/screenshots/settings.png) | ![LIVI upstream telemetry dashboard with sample gauges and navigation](docs/screenshots/telemetry.png) |

*These are credited LIVI UI examples, not captures of this board or live readings from the user's car. Dashboard examples include gear/navigation features beyond the generic OBD bridge. [Sources and license notices](docs/screenshots/README.md).*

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
| [Maintenance and rollback](docs/maintenance.md) | Tests, service commands, local files and returning to the desktop. |
| [Orange LCD theme](docs/themes.md) | Applying/restoring amber colours and exploring the original LCD concept. |
| [Evidence](docs/evidence.md) / [Validation](docs/validation.md) | Sources, observed behaviour and unverified features. |

| Directory | Contents |
| --- | --- |
| `scripts/` | Fetch, deploy, install, configuration and diagnostic tools. |
| `carcomputer/` | OBD transport, telemetry state and optional Cloud publisher. |
| `config/` | Version pins, default settings, colour presets and WirePlumber audio rule. |
| `systemd/` | Display, telemetry and Cloud service templates. |
| `tests/` | PID parsing, freshness, persistence, HTTP, Cloud SDK and theme rollback checks. |

LIVI retains its GPL-3.0-or-later license and additional attribution terms. Downloads and screenshots preserve its license notices; upstream source is pinned in [config/versions.json](config/versions.json). Board credentials, paired-device data, diagnostics and downloaded artifacts are excluded from Git.
