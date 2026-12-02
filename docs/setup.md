# Install on another UNO Q

[Project overview](../README.md) · [Using the display](use-and-troubleshooting.md)

## Before starting

Use a UNO Q running Debian ARM64, the Waveshare UNO-Q-DSI-TOUCH-10.1A and its media carrier. Connect and power the hardware according to the [Waveshare Getting Started guide](https://docs.waveshare.com/UNO-Q-DSI-TOUCH-10.1A/Getting-Started).

The installer expects the display carrier to be configured already. On the tested board, `display=10-dsi-touch-a` is enabled and both cameras are disabled. Follow the vendor's carrier setup for a new board; this installer does not rewrite it or reflash the board.

Your Mac/Linux computer needs Python 3, Git and ADB. The board needs internet access during package installation, and you need its normal `arduino` user's sudo password. ADB is used for setup; phone projection is wireless.

## 1. Get the project and pinned LIVI release

Run on your computer, with GitHub access to the private repository:

```sh
git clone https://github.com/jimbruges/unoq-car-computer.git
cd unoq-car-computer
python3 scripts/fetch-artifacts.py
```

The fetch script downloads LIVI **10.6.0**, checks its SHA-256 and retrieves installer resources from the matching commit. Pins are in [config/versions.json](../config/versions.json). Downloads go into ignored `artifacts/`.

Debian packages and Python build dependencies still come from repositories. This procedure is repeatable; it does not create a bit-identical disk image. The installer records a package inventory on each board.

## 2. Find ADB and stage the files

If ADB is on your PATH:

```sh
adb devices -l
python3 scripts/deploy.py --adb adb --serial YOUR_BOARD_SERIAL
```

Arduino's tooling may install ADB outside PATH. The Mac used for this setup had:

```sh
ADB="$HOME/Library/Arduino15/packages/arduino/tools/adb/32.0.0/adb"
"$ADB" devices -l
python3 scripts/deploy.py --adb "$ADB" --serial YOUR_BOARD_SERIAL
```

Adjust the tool version/path for your installation. Select the serial reported by `devices -l`; no serial or phone identity is committed as a deployment default.

Files are staged in `/home/arduino/unoq-car-computer`. Deployment does not install packages, change USB host mode or reboot the board. Per-board configuration and credentials under `~/.config/` are not included in the deployment archive.

## 3. Open a terminal on the board

Run on your computer, using the same ADB executable and serial:

```sh
adb -s YOUR_BOARD_SERIAL shell -t bash
```

For the Arduino-installed Mac binary above:

```sh
"$ADB" -s YOUR_BOARD_SERIAL shell -t bash
```

The resulting shell runs on the UNO Q as `arduino`. App Lab's board terminal or SSH can also be used when available.

## 4. Install and reboot

Run **inside the board terminal**, without putting `sudo` before the installer:

```sh
UNOQ_WIFI_COUNTRY=GB bash ~/unoq-car-computer/scripts/install.sh
```

Choose the country where the board will operate. The example is GB. Enter the board's sudo password when requested; no Mac/Linux host root access is needed.

The installer:

- Installs the verified ARM64 AppImage, display/audio/wireless packages and root-owned LIVI helper.
- Configures a direct DRM kiosk, landscape display rotation and Goodix touch scaling.
- Applies the graphics buffer-layout workaround and 16-bit built-in audio setting verified on this board.
- Enables the display and telemetry services at boot; Cloud remains disabled until provisioned.
- Creates a per-board Wi-Fi password and preserves it on reruns.
- Records the previous boot target, then selects `multi-user.target` so the kiosk owns the display.

Existing LIVI settings receive a one-time backup. Installer reruns restore the original projection baseline, while preserving paired devices, the Wi-Fi password and output/volume choices. The auxiliary projection trial is configured separately with `scripts/set-projection-fps.py`.

When installation completes, reboot from that same board terminal:

```sh
sudo reboot
```

## 5. Pair the phone and check the display

The head unit advertises **UNO Q Car Computer**. Pair the Android phone in LIVI's device settings and accept the matching phone prompts. Wireless Android Auto uses Bluetooth for setup/HFP and the head unit's Wi-Fi AP for projection.

Check the touchscreen centre and all four corners, then start Android Auto and play music. Select **Settings → Audio → Audio Output → Built-in Audio Lineout playback** for the display speakers.

The tested Pixel 7a completed wireless projection with H.265 hardware decoding. This board's firmware rejected 5 GHz channel 36 and LIVI fell back to 2.4 GHz channel 6. The AP can replace the board's home Wi-Fi connection; `wifiDedicatedInterface=false` does not guarantee simultaneous AP/station operation. See [internet limits](integrations.md#internet-and-location) before enabling Cloud.

## How administrative access is scoped

The installer places the verified helper at `/usr/local/sbin/livi-helperd`, owned by root. A restricted `NOSETENV` sudo rule permits its normal operation, AP teardown and named AP service actions, preserving only the required wireless variables. A root-owned compatibility shim handles the pinned release's helper invocation.

The upstream privileged installer is not executed. No root permission is granted to a user-writable helper or arbitrary helper installation arguments. See [source evidence](evidence.md) for the implementation rationale.

## Update an existing installation

Fetch and deploy the updated project files from your computer as above. On the board, use these targeted updates without reinstalling every package:

```sh
bash ~/unoq-car-computer/scripts/restart-display.sh
bash ~/unoq-car-computer/scripts/configure-audio.sh --restart
```

Both interrupt the relevant display/audio service briefly. Re-running the full installer is also supported but restores its projection baseline.

For OBD pairing, follow [the integration guide](integrations.md#bluetooth-elm327-mini). For recovery, see [maintenance and rollback](maintenance.md).
