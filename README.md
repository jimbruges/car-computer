# UNO Q car computer

LIVI-based wireless Android Auto head unit for the Waveshare UNO-Q-DSI-TOUCH-10.1A, with Bluetooth ELM327 telemetry and an optional Arduino Cloud publisher. This repository is a deployment package, not a new phone projection implementation.

**CarPlay cannot be enabled with the current no-additional-hardware constraint.** LIVI's native implementation requires an Apple MFi authentication coprocessor on I²C or a networked LIVI Link. Wi-Fi and Bluetooth alone do not provide that authentication. Android Auto does not require the MFi chip. We explicitly disable CarPlay rather than advertise a connection that cannot authenticate.

## Status

On December 2, 2026 the connected board was inspected over ADB: Debian 13.2 ARM64, 4 GB RAM, kernel `7.0.0-g122c2c22d838`, DSI `800x1280`, Goodix touchscreen, `ath10k_snoc` Wi-Fi with 5 GHz/AP capability, BlueZ and PipeWire Bluetooth packages. The media carrier is already enabled with `display=10-dsi-touch-a`, and both cameras disabled.

After installation and reboot, ALSA exposes `Arduino-Imola-HPH-LOUT`, and PipeWire exposes headphone and lineout playback plus headset microphone input. Before that reboot the sound card was missing with deferred LPASS/codec probes. Jack playback and microphone capture still require physical tests. Bluetooth audio requires pairing and testing with the actual car.

Installation has completed on the connected board, and the display and telemetry services start at boot. ADB provides the `arduino` user; changes to system services require that user's board sudo authentication. No passwords are embedded. The first kiosk boot showed corrupted graphics with kernel framebuffer modifier errors. The launcher now defaults to `FD_MESA_DEBUG=noubwc,notile`, retaining GPU rendering while requesting compatible buffer layouts. The user confirmed that the picture works and touch is aligned. A Pixel 7a has established wireless Android Auto with H.265 hardware decoding. The user confirmed Android Auto music through the display speakers after applying the 16-bit PipeWire playback setting described below. Vehicle Bluetooth, calls and OBD still need acceptance tests.

## Repeat the installation

On a Mac/Linux host with Python 3, Git and ADB:

```sh
python3 scripts/fetch-artifacts.py
adb devices -l
python3 scripts/deploy.py --adb /path/to/adb --serial YOUR_BOARD_SERIAL
```

The artifact script downloads LIVI **10.6.0**, verifies its SHA-256, and fetches the installer from the matching source commit. Pins are in `config/versions.json`. Downloads are in ignored `artifacts/`; board-specific credentials are never in the deployment archive. The installer keeps a package inventory on the board. Debian packages and Python build dependencies still come from repositories, so this is a repeatable procedure rather than a bit-identical disk image.

Run on the board as its normal desktop user, and enter sudo there:

```sh
UNOQ_WIFI_COUNTRY=GB bash ~/unoq-car-computer/scripts/install.sh
```

Set the Wi-Fi country to the board's actual operating country. This example uses GB; it is not an automatic location determination. The script uses LIVI's pinned package manifest and resource templates, installs wireless/display dependencies, configures LIVI's direct DRM/DSI kiosk on tty1, rotates DSI and touch 90°, applies Waveshare's Goodix coordinate scaling through libinput, and enables the telemetry user service. It installs a root-owned helper at `/usr/local/sbin/livi-helperd`, with passwordless permission restricted to normal operation, AP teardown and named AP service actions. Its sudo rule uses `NOSETENV` and preserves only specific wireless variables. A root-owned compatibility script removes LIVI's unconditional `sudo -E` for that exact helper invocation. It does not grant root execution to a user-writable binary or permit arbitrary helper installation arguments. Existing LIVI settings get a one-time backup; per-board AP passwords are generated locally and preserved on reruns. Boot changes to `multi-user.target` so the kiosk owns the display; the previous target is recorded for rollback. No USB host mode change, reflashing, automatic reboot, or carrier update is performed.

After setup, reboot when ready:

```sh
sudo reboot
```

In LIVI, pair an Android phone under Settings → Devices/Connections. The head unit is named **UNO Q Car Computer**. Wireless Android Auto uses Bluetooth for setup/HFP and the head unit's Wi-Fi AP for projection. The configured 5 GHz channel 36 was rejected by this board's current regulatory/firmware channel list; LIVI fell back to 2.4 GHz channel 6. Projection works with the Pixel 7a on that fallback; 5 GHz operation remains unverified. LIVI starts its AP when wireless projection is enabled; it can replace the board's home Wi-Fi station connection. `wifiDedicatedInterface=false` prevents reserving the radio independently at boot, but does not guarantee simultaneous AP/STA operation. Logs confirm QCM2290 hardware video decoding; sustained performance has not been measured. Start at 30 fps and validate before changing resolution/frame rate. Check the touchscreen center and all four corners after rotation.

To apply a launcher update without reinstalling packages, run on the board:

```sh
bash ~/unoq-car-computer/scripts/restart-display.sh
```

The linear-buffer setting addresses observed Mesa 26.1.6/kernel compatibility errors. It can increase memory bandwidth use. Revalidate it after graphics stack updates; an explicit `FD_MESA_DEBUG` environment setting overrides the default.

Android Auto animation remains jerky in the user's testing. Full-resolution 60 fps was worse; a lower-resolution 30 fps stream gave similar lag and a softer image. The current baseline remains 30 fps at the original resolution. To run a reversible comparison through LIVI's local settings API, use the board terminal:

```sh
python3 ~/unoq-car-computer/scripts/set-projection-fps.py 60 --apply
# Restore the original canvas and frame rate:
python3 ~/unoq-car-computer/scripts/set-projection-fps.py 30 --resolution full --apply
```

`--apply` briefly reconnects the phone. `--resolution low` selects an 800×500 canvas and the 800×480 Android Auto tier; the physical display and touch calibration are unchanged. These choices are saved locally. Installer reruns restore the original projection baseline.

LIVI also advertises an Android Auto instrument-cluster stream when its dashboard is enabled on the main screen. The initial auxiliary settings were 1280×720 at 60 fps. A trial reduced that auxiliary stream while keeping the main image sharp; a smoother result has not yet been confirmed. To reproduce it, or restore the original auxiliary settings:

```sh
python3 ~/unoq-car-computer/scripts/set-projection-fps.py 30 --resolution full --cluster light --apply
python3 ~/unoq-car-computer/scripts/set-projection-fps.py 30 --resolution full --cluster original --apply
```

This keeps LIVI's dashboard available for OBD data; it changes the phone's auxiliary video configuration rather than disabling the dashboard.

## Bluetooth ELM327 mini

This implementation supports **Bluetooth Classic SPP/RFCOMM ELM327**, not every product sold under the “mini” name. If your adapter exposes BLE GATT instead, a model-specific transport is still needed. Pair with BlueZ while parked, using the adapter's documented PIN:

```sh
bluetoothctl
# In the interactive prompt:
power on
agent on
default-agent
scan on
pair AA:BB:CC:DD:EE:FF
trust AA:BB:CC:DD:EE:FF
scan off
quit
```

Find the Serial Port service's RFCOMM channel from the adapter's SDP record (`sdptool browse AA:BB:CC:DD:EE:FF` if available). Channel 1 is a configurable starting value, not a guarantee. No `/dev/rfcomm0` binding or root daemon is needed; Python opens a Bluetooth socket directly.

Edit `~/.config/unoq-car-computer/config.json`: set `obd_address` and `obd_channel`. Then:

```sh
systemctl --user restart unoq-car-telemetry
journalctl --user -u unoq-car-telemetry -f
```

The bridge discovers supported Mode 01 PIDs before polling. It can publish speed, RPM, coolant/intake/ambient temperature, throttle, fuel percentage, and ECU voltage to LIVI's dashboard. Availability depends on the car/ECU. No supported reading is replaced with fake data. Malformed, truncated or conflicting ECU replies are ignored. A disconnected adapter retries; readings expire individually after 15 seconds, and lost GPS fixes are cleared in LIVI. Values may remain visible until this timeout. Only ELM initialization and Mode 01 current-data queries are exposed; no ECU coding, actuator control or trouble-code clearing.

Latest state: `~/.local/state/unoq-car-computer/latest.json`. SQLite history retains at most 10,000 snapshots in the same directory. This bounded local history continues through cloud outages. It is not an ignition-aware trip logger; mounting power and orderly shutdown remain deployment concerns.

## Audio

The Waveshare display has two built-in speakers. Its Line Out speaker connection is mono; MIC-IN/HPH is stereo headphone output with microphone input, and the separate Earphones Out is mono. After installation/reboot this board exposes the headphone and lineout sinks in the HiFi profile.

In **LIVI Settings → Audio → Audio Output**, choose:

- **Built-in Audio Lineout playback** for the display speakers.
- **Built-in Audio Headphones playback** for the stereo MIC-IN/HPH jack.
- The car's Bluetooth output after it has been paired and connected for A2DP.

Keep **Disable Audio** off. Start with **Head Unit** volume around 20%, then adjust. The output choice is optional and can be changed in the same menu. Android Auto music through the display speakers was confirmed by the user on December 2, 2026. Jack playback and calls still need separate listening tests.

On this board, the default PipeWire `S24_LE` hardware format was silent even with an active stream and unmuted controls. A controlled tone through ALSA `S16_LE` was audible; setting PipeWire to `S16LE` at 48 kHz made both built-in playback routes audible through the speakers. The installer copies [the scoped WirePlumber rule](config/wireplumber/51-unoq-pcm-format.conf) into `~/.config/wireplumber/wireplumber.conf.d/`. It changes only the UNO Q's two built-in playback nodes and preserves output selection and volume settings. This is an observed compatibility workaround, not a diagnosis of the underlying driver defect. Revalidate after kernel or audio-stack updates.

To apply this audio update to an existing installation without reinstalling packages, deploy the updated files and run as the board's normal user:

```sh
bash ~/unoq-car-computer/scripts/configure-audio.sh --restart
```

This restarts WirePlumber and briefly interrupts audio. The setting survives service restarts and is loaded at boot. Playback after a fresh WirePlumber restart was confirmed without any codec-reset service. To roll back the format setting, remove `~/.config/wireplumber/wireplumber.conf.d/51-unoq-pcm-format.conf` and restart WirePlumber.

For car Bluetooth audio, pair/trust the car, connect its A2DP audio sink, and select that output in LIVI or PipeWire. The UNO Q is the A2DP **source**, and the car is the **sink**. Android Auto also needs the phone-facing HFP role. Keep LIVI's own Bluetooth role management: its helper handles the phone connection while PipeWire handles playback. Simultaneous phone HFP, car A2DP and OBD RFCOMM must be tested on the shared adapter. Car microphone/call routing and latency are unverified. If the car only supports phone calls rather than A2DP media, this output path is unavailable.

Useful diagnostics:

```sh
bash ~/unoq-car-computer/scripts/probe.sh
bluetoothctl info CAR_MAC
pactl list short sinks
wpctl status
```

## Internet and location

Projection is not assumed to give the UNO Q internet access. A phone using cellular data for its projected apps does not automatically route arbitrary Linux traffic. While the board's only Wi-Fi interface is the projection AP, a separate home/hotspot station connection may be unavailable. Bluetooth PAN tethering is a no-USB candidate if the phone supports it concurrently with projection; it needs a verified DHCP/default route and DNS, and is not automatically configured here. With no working uplink, cloud stays offline and local history continues.

Likewise, a projected navigation map is not a generic phone-GPS API. LIVI documents GPS input from the vehicle toward the phone. The current bridge accepts an explicit local GPS file via `gps_file`; obtaining a fix from a phone companion app, a separate receiver, or a vehicle-specific CAN decoder is not implemented. No location is fabricated or uploaded without a fresh fix.

An external location producer can atomically write this JSON and configure its path. `ts` is Unix seconds; `lat`/`lng` are decimal degrees. Fixes expire using `stale_seconds`:

```json
{"lat": 51.5, "lng": -0.12, "ts": 1796212800}
```

This example is illustrative and will be rejected when stale. Position data can also feed LIVI's vehicle-to-phone GPS channel; it does not prove phone-to-vehicle GPS access.

## Arduino Cloud

Create a device compatible with the official SDK's device ID/secret-key authentication and associate it with a Thing. Creating cloud resources and granting credentials is not automated. Give each replicated board its own device identity. Configure **read-only** properties matching the publisher:

| Property | Cloud type | Purpose |
| --- | --- | --- |
| `speedKph`, `rpm`, `coolantC`, `fuelPct`, `batteryV` | Floating Point Number | Available OBD values |
| `obdFresh`, `gpsFresh` | Boolean | Validity of the latest readings |
| `sampleTime` | Character String | Original UTC sample time |
| `validFields` | Character String | Comma-separated properties fresh at publish time |
| `location` | Location | Latitude/longitude, only with a fresh fix |

Remove unwanted numeric properties from `cloud_fields` in the board configuration and from the Thing consistently. Numeric/map values can retain their last cloud value after a sensor outage: always display `validFields`, the freshness flags and sample time beside them. An individual PID may be unavailable while another remains fresh, so `obdFresh` alone does not validate every gauge.

Create `~/.config/unoq-car-computer/cloud.env`, mode 600, on the board:

```text
ARDUINO_DEVICE_ID=your-device-id
ARDUINO_SECRET_KEY=your-device-secret
```

Then run:

```sh
bash ~/unoq-car-computer/scripts/enable-cloud.sh
journalctl --user -u unoq-car-cloud -f
```

The official Arduino SDK is pinned to a source commit; this optional step creates a Python virtual environment. The cloud service publishes the latest fresh sample every ten seconds when connectivity exists. SDK reconnects are independent of OBD collection. Local SQLite history is retained through outages, but historical samples are **not** backfilled into Cloud charts and delivery is not claimed as exactly-once. Credentials and actual cloud delivery have not been tested on this board.

## CAN alternative

Direct CAN remains a future integration, not an implemented transport. A CAN controller requires a compatible physical transceiver and verified UNO Q pins/firmware; never connect CAN-H/CAN-L directly to MCU GPIO. Car-specific CAN IDs and signal scaling require the make/model/year and a validated DBC or equivalent. With no extra hardware, the existing Bluetooth OBD adapter is the supported starting point. The vehicle's generic Mode 01 data does not guarantee GPS, gear, doors or other manufacturer-specific signals.

## Checks and rollback

```sh
python3 -m unittest discover -s tests -v
```

Tests cover PID decoding/error handling, per-reading expiry, bounded persistence, GPS validation, the HTTP telemetry contract and cloud freshness semantics. They do not certify projection, vehicle communication or audio.

Physical acceptance: pair a phone, establish wireless Android Auto, verify reconnect after power cycling and touch alignment, play media and test calls, pair/read the real ELM327 with ignition on, test all Bluetooth roles concurrently, verify actual internet routing, and finally verify fresh Cloud properties with valid credentials/location. Driver AP capability alone is not a successful projection test.

To stop our telemetry/cloud services:

```sh
systemctl --user disable --now unoq-car-telemetry unoq-car-cloud
```

To return to the desktop, run `sudo systemctl disable --now unoq-car-display.service`, restore the target in `~/.local/state/unoq-car-computer/previous-boot-target.txt` with `sudo systemctl set-default TARGET` (initially `graphical.target` here), and reboot. Remove `/etc/systemd/system/unoq-car-display.service`, `/etc/pam.d/unoq-car`, and `/etc/udev/rules.d/91-unoq-car-touch.rules` if retiring the kiosk. Restore `~/.config/LIVI/config.before-unoq.json` to `config.json` if required. Stop/disable `livi-wifi-ap.service` before removing `/etc/sudoers.d/90-unoq-livi`, `/etc/systemd/system/livi-wifi-ap.service`, `/usr/local/sbin/livi-helperd`, `/usr/local/lib/unoq-car/bin/sudo`, `/etc/udev/rules.d/99-LIVI.rules`, and `/usr/local/lib/livi/livi-touch-filter`. These helpers/templates are dedicated to this setup; review `install.log` and any pre-existing LIVI installation before removing shared files.

See [source evidence and hardware observations](docs/evidence.md). LIVI retains its GPL-3.0-or-later license, NOTICE and source availability requirements. Redistribution of its AppImage or modifications must preserve those terms and the attribution “Based on LIVI by Lasse Heitgres”.
