# Vehicle Console: independent Arduino App Lab app

[Project overview](../README.md)

Vehicle Console runs alongside the pinned, unmodified LIVI installation. It adds
standard OBD diagnostics and motion recording in a touch interface inspired by
2000s Renault amber displays. The Python app uses Arduino's WebUI brick; an
Arduino sketch reads the Modulino Movement on the UNO Q's MCU and communicates
through RouterBridge.

![Actual Vehicle Console G-force page with the connected Movement module](screenshots/vehicle-console-motion-dark.png)

*Captured from the running app's WebKit view on the connected UNO Q on
December 3, 2026. This is a stationary sensor test, with actual readings near
zero after calibration. It is not a driving test or a capture of LIVI's full compositor.*

## What is implemented and checked

| Capability | Current evidence |
| --- | --- |
| Standalone App Lab app | Imported and running on the UNO Q; no LIVI fork. |
| Touch UI | All five pages, dark/light colours and recording controls exercised in the real WebKit runtime. |
| Native LIVI entry | Existing reverse-camera button opens the app; open, return to projection and reopen passed twice with generated touch events routed through the board's actual LIVI compositor. |
| Modulino Movement | MCU sketch compiled/flashed; real accelerometer and gyro batches received through RouterBridge. |
| Calibration and recording | Stationary calibration accepted 181 samples; a five-second bench recording exported 443 samples with no observed sequence gaps. |
| OBD diagnostics | Mode 03/07/0A codes and Mode 01 readiness parser/queue tests pass; ELM327 is not yet powered in the car. |
| Bluetooth internet | Pixel tethering supplied a DHCP lease/default route; DNS and HTTPS to Arduino's API succeeded alongside the projection AP. Reconnection is enabled. |
| Future MCU CAN | Decoded-signal contract, source priority and freshness handling prepared; no CAN hardware driver or Renault signal map yet. |

The installed sensor driver's nominal rate is 104 Hz, with ±4 g accelerometer
range and ±2000 degrees/s gyro range. The tested sketch delivered approximately
89–92 Hz using the Modulino library's default 100 kHz bus. The app reports its
actual rate using MCU timestamps. Samples accumulated while the app is stopped
can overflow the bounded MCU queue; MCU overflow and observed sequence gaps are
reported separately.

## Import on another board

Install the base display/telemetry setup first. The setup helper connects this
app to that existing telemetry service. It requires Arduino App Lab/CLI, its
WebUI brick and the UNO Q core. Checked versions are recorded in
[config/app-lab-versions.json](../config/app-lab-versions.json).

**On your computer:**

```sh
python3 scripts/package-vehicle-app.py /tmp/vehicle-console.arduino-app.zip
```

Import the ZIP in App Lab, then Run it. This default package contains Python
only, so it can use an already flashed Movement sketch. Open its WebUI on port
7000 using App Lab's app interface.

Alternatively, transfer the ZIP over ADB and import it in a board terminal:

```sh
arduino-app-cli app import /home/arduino/vehicle-console.arduino-app.zip --format json
```

Use the imported path returned by that command, or shown in App Lab. The checked
board's path is `/home/arduino/ArduinoApps/vehicle-console-arduino-app`; another
import may choose a different name.

**In a board terminal, as `arduino`:**

```sh
arduino-app-cli app start /home/arduino/ArduinoApps/vehicle-console-arduino-app
python3 ~/unoq-car-computer/scripts/configure-vehicle-app.py \
  /home/arduino/ArduinoApps/vehicle-console-arduino-app --autostart
```

The configure helper backs up the telemetry configuration, creates the app's
local host socket link, restarts telemetry and adds a desktop launcher. The
optional `--autostart` installs user services for the prepared Python app and
the native camera-button integration. **Tap LIVI's reverse-camera
button to open Vehicle Console.** It ensures the existing camera tab is
enabled and uses that tab as the console entry. There is no floating launcher.
The helper preserves an existing camera ID. If none is selected, it uses an
available device ID or a local marker so the stock camera tab stays visible;
the marker does not register camera hardware. `--no-native-launcher` removes
that marker if the helper created it.
Starting it uses `--no-prepare`, so it requires its cached runtime to be present.
Boot starts the backend; the native button opens its window. This setup does
not restart LIVI or reflash the MCU. A board user service must be able to run at
boot (`loginctl show-user arduino -p Linger` should report `yes`, as on the
checked Arduino image).

To keep LIVI's stock camera page instead, add `--no-native-launcher` to the
configure command. You can still open the console with its desktop launcher or
`python3 ~/unoq-car-computer/scripts/open-vehicle-console.py`.

The WebKit window needs GTK3/WebKitGTK 4.1, already present on the checked
Arduino Linux image. On a board without them, install `gir1.2-gtk-3.0` and
`gir1.2-webkit2-4.1` using the **board's** package manager.

## Add the MCU sketch

Connect Modulino Movement to the UNO Q's Modulino/Qwiic connector. The pinned
Modulino library selects `Wire1` automatically. The sketch detects the module
and retries if it is absent.

For an App Lab package that includes firmware:

```sh
python3 scripts/package-vehicle-app.py /tmp/vehicle-console-with-mcu.arduino-app.zip --with-mcu
```

Importing and running that package compiles/flashes its sketch through App Lab.
It replaces the existing MCU sketch. The profile pins the UNO Q core and all
transitive libraries. App Lab's first preparation can require internet to fetch
its isolated platform dependencies, even if a matching core is already installed.
Use the Python-only package for this project's user-service autostart.

For an offline board build using the installed core:

```sh
# On your computer, then deploy the downloaded archives to the board:
python3 scripts/fetch-mcu-libraries.py
python3 scripts/deploy.py --adb /path/to/adb --serial YOUR_BOARD_SERIAL

# On the UNO Q, with arduino:zephyr@1.1.0 already installed:
python3 ~/unoq-car-computer/scripts/build-vehicle-mcu.py
python3 ~/unoq-car-computer/scripts/flash-vehicle-mcu.py --flash
```

The build helper verifies every archive against
[libraries.lock.json](../firmware/vehicle-sensors/libraries.lock.json). It uses a
temporary sketch directory and the installed core, avoiding profile downloads.
The flash helper preserves a 2 MB MCU backup in `artifacts/vehicle-sensors/`
before applying the exact installed Arduino 1.1.0 flash recipe. GPIO debugging
can take several minutes. Do not disconnect power during flashing.

The older `arduino-flash` helper on the checked Linux image uses a different
sketch offset. Use App Lab or this version-specific helper for this build.
Flashing the MCU does not require rebooting Linux. All commands run on the
board; the computer does not need root.

## Mount, calibrate and record

1. Mount the module firmly so its orientation stays fixed relative to the car.
2. On **Settings → Modulino** (or **G forces → Sensor mounting axes**), select the sensor axes pointing
   forward, left and up. A valid mapping is a right-handed signed permutation
   of X/Y/Z. For example, `[2, -1, 3]` means forward is +Y, left is −X, up is +Z.
3. Keep the sensor/vehicle stationary and press **Calibrate while stationary**.
   Calibration collects fresh samples for two seconds and rejects movement or
   insufficient data.
4. Start recording. Stop manually, or it stops at two minutes/15,000 samples,
   loss of fresh data, or loss of calibration.
5. Open **Recordings → Export CSV**. Up to 20 sessions are retained locally.
   The native window saves exports in `~/Downloads/VehicleConsole/` on the
   board; an App Lab browser uses that browser's download destination.

Calibration subtracts the stationary accelerometer vector. It does not perform
orientation fusion, compensate for changing road slope, or estimate velocity by
integration. Changing tilt introduces gravity into the relative acceleration.
Recalibrate after moving the module or restarting the app/MCU. No GPS speed,
0–60 timing, distance or Dragy-equivalent accuracy is claimed.

CSV files retain raw accelerometer/gyro values, relative G forces, MCU boot ID,
sequence number, MCU uptime, host monotonic timestamp and clipping flag.
The MCU timestamps preserve sample spacing; mapping them to host receipt time
does not eliminate serial transport latency. An interrupted recording is marked
when the app restarts. Recent unflushed samples can be lost on power failure.

App state lives in its imported `data/` directory, including `motion.sqlite`
and mounting settings. That directory is excluded from this repository's app
packages and deployment bundles.

## Device settings

Open LIVI’s native camera icon, then **Vehicle Console → Settings**. Three
categories keep pairing and sensor setup together:

| Category | Controls |
| --- | --- |
| OBD adapter | 15-second device search, PIN/confirmation, pair and select, status, reconnect, RFCOMM channel and stop using OBD. |
| Audio output | Pair/connect an A2DP receiver, choose a live wired/Bluetooth output, output volume and a two-second test tone. |
| Modulino | Live module/rate/drop status, saved mounting axes and stationary calibration. |

![Actual OBD settings view on the UNO Q](screenshots/vehicle-console-settings-obd.png)

### Pair the ELM327

1. Plug the adapter into the car, turn ignition on, bring the UNO Q within
   range and close any phone app using the adapter.
2. Select **Settings → OBD adapter → Search for devices**.
3. Choose the adapter by its name/address and tap **Pair**. PIN `1234` and
   `0000` are common; **Other PIN…** opens a touch keypad for another numeric PIN.
4. If the device requests code confirmation, compare the code on both devices
   before accepting. Search/pairing can be cancelled without leaving the page.
5. Pairing trusts and selects the adapter, saves its address/channel in the
   host configuration, and requests a telemetry reconnect. A **paired** adapter
   is not yet a verified ECU connection: wait for **Connected to the vehicle**.
6. If connection fails, check power/ignition, competing phone apps and the
   adapter's RFCOMM channel. Channel 1 is the starting value. **Save channel**
   and **Reconnect OBD** do not require terminal access or restarting the app.

Discovery searches Bluetooth Classic devices. BLE-only adapters require a
separate transport; known BLE devices cannot be selected for this driver.
The projection phone remains managed by LIVI and is excluded from these lists.
The ELM327 was not discoverable during the board test; actual pairing/ECU
readings remain pending until it is powered in the car.

### Choose Bluetooth or wired audio

![Actual audio settings view on the UNO Q](screenshots/vehicle-console-settings-audio.png)

Put the car stereo/speaker in pairing mode, search in **Audio output**, and tap
**Pair** (or **Connect** for an already paired receiver). The receiver must
advertise A2DP media playback; hands-free-only equipment is insufficient.
Once its output appears, select it and press **Use output**. Select **Lineout
playback** for the display speakers or **Headphones playback** for the aux jack.
Set output volume and optionally play a test tone.

Output selection is saved through LIVI’s pinned local IPC and moves its live
streams without restarting the phone session. Its PipeWire default follows an
explicit selection. The existing S16LE speaker fix is preserved. A saved output
that is offline is shown explicitly; connect it again or choose a wired output.
Receiver reconnection is manual in this version. Real car-audio pairing and
projection/OBD/A2DP concurrency still require testing with the equipment.

### Configure the Movement module

![Actual Modulino settings view on the UNO Q](screenshots/vehicle-console-settings-sensor.png)

Tap an axis to open its in-page touch picker, choose the direction and press
**Save mounting**. Choices are preserved while state updates arrive. The same
picker is used for audio outputs, PIN presets and serial channels.

The module is detected by the MCU sketch automatically. Settings exposes its
actual delivery rate, queue drops, mounting axes and calibration. Mounting is
saved; calibration is repeated after an app/MCU restart. Recording guards also
apply to these controls. Sensor range/sample-rate changes and a physical CAN
node driver are not implemented; firmware owns those capabilities.

### Host boundary and persistence

BlueZ and audio operations run in the host telemetry service, behind the
existing private Unix socket. The App Lab container gets no system D-Bus or
Bluetooth device access. Operations accept exact, validated payload fields;
there is no shell-command or arbitrary RPC endpoint. Searches and pairings
are asynchronous, with one job at a time and explicit confirmation/cancellation.

A target-scoped BlueZ agent registers only for requested pairing; it never
requests default-agent status or replaces LIVI’s phone agent. PINs are not
saved. The host configuration preserves unrelated Cloud/GPS fields. Changes
reach the existing ELM polling owner, which closes/reopens its own connection
and clears the old adapter's readings/diagnostic report. No second RFCOMM
client is created. App mounting settings and recordings stay in `data/`.

The board needs `python3-gi`, BlueZ, PipeWire/Pulse tools and normal desktop-user
Bluetooth permissions. The installer includes these dependencies. Discovery,
agent registration, output switching and UI controls passed on the connected
board; a real ELM327 and A2DP receiver are still needed for pairing validation.

## OBD diagnostics

The app requests a scan from the existing host telemetry service. Its polling
thread owns the ELM327 and runs all PID/diagnostic commands, so the app does not
open a competing Bluetooth serial connection. Pair the adapter using
[the OBD guide](integrations.md#bluetooth-elm327-mini) first.

The scan reads stored, pending and permanent standard fault codes, MIL status,
reported code count and emissions readiness. Unsupported/malformed replies
remain unavailable. With ELM headers disabled, codes from different ECU replies
are combined; this view does not identify individual control modules.

It includes a small set of generic descriptions and an explicit fallback for
unknown codes. Renault-specific ABS/airbag/UCH diagnostics, freeze-frame
capture, clearing codes and ECU control are not implemented.

## LIVI integration

![Actual amber-backlight variant of the independent app](screenshots/vehicle-console-motion-light.png)

**Open it from LIVI's existing reverse-camera button.** In Android Auto,
use the return-to-car control first to reach LIVI's native menu, then tap the
camera icon in its side navigation. **Return to LIVI** in the console selects
projection and closes its window. The native button and return flow passed
twice on the connected UNO Q using generated touchscreen events through
libinput and LIVI's actual Wayland compositor.

The stock LIVI 10.6.0 UI has no external app-tile/plugin API. This integration
**reuses its camera entry**, replacing the destination while the launcher
service is running. It does not add a sixth tab, draw an overlay button, change
the AppImage, or require compiling LIVI. The console itself is an independent
GTK/WebKit window presented above LIVI by the existing compositor.
The native dashboard button shows LIVI's normal dashboard. Automatic camera
switching when reverse gear is reported remains controlled by LIVI's existing
`autoSwitchOnReverse` setting; this shortcut follows manual camera-page entry.

LIVI writes the selected native page to
`~/.config/LIVI/state/status.json` (`version: 2`, `payload.ui.path`). The small
launcher watches entry into `/camera`, ensures the App Lab backend is
running, then opens one console window. It checks LIVI's IPC protocol before
using the status file. Repeated telemetry updates do not open more windows;
leaving the native page cancels a delayed start. If startup fails, LIVI's
stock camera page remains available. Select another native page and return to
the camera button to retry.

After a reboot or launcher restart, a saved camera page is returned to
projection so the button can be selected again. Only a new entry opens the
console. The status location can be overridden with `--livi-status` when
running the launcher on a differently configured installation.

Page-opening commands use upstream's documented telemetry HTTP endpoint:
`POST /telemetry` with `{"path":"/projection"}`. The IPC `path` message only
reports the current UI page and does not navigate; the shared helper uses the
actual command for Return to LIVI. Settings and ordinary native navigation
remain handled by stock LIVI.

Before presenting the console, both the starter and native window validate a
bounded `/api/state` HTTP response with the app schema; an open TCP port is
insufficient. The window repeats this check while open. If the backend goes
down or WebKit cannot load the page, a native recovery view replaces the web
error page. Its **Return to LIVI** button calls LIVI directly and closes the
window without relying on App Lab. The ordinary web-page return button uses
the same native path. Escape also exits. When the endpoint recovers, the app
reloads automatically. A real container stop/start test verified recovery,
native exit and refusal to open against an unavailable endpoint.

```mermaid
flowchart LR
    Button[LIVI native reverse-camera button] --> Status[Published UI page]
    Status --> Launcher[Independent launcher service]
    Launcher --> Console[App Lab Vehicle Console window]
    Console -->|Return to LIVI| Command[Projection page command]
    Command --> LIVI[LIVI projection]
```

The app can also be used through App Lab's browser interface. Returning from
that browser selects LIVI projection; close the browser to reveal LIVI.
The desktop launcher and `open-vehicle-console.py` also open the local window.
Adding arbitrary additional native tabs needs upstream UI extension support
or a custom UI selected with `LIVI_UI_CMD`; that hook replaces the interface
and does not inject buttons into the compiled stock UI.

To restore the stock camera destination immediately:

```sh
systemctl --user disable --now unoq-vehicle-launcher.service
```

This leaves the App Lab backend and MCU running. To enable the native entry
again, run the configure command with `--autostart`.

## Source boundaries and future CAN

```mermaid
flowchart LR
    ELM[Bluetooth ELM327] --> Host[Existing telemetry owner]
    Host -->|Telemetry HTTP| LIVI[LIVI]
    Host <-->|Local Unix socket| Python[App Lab Python app]
    Movement[Modulino Movement] --> Sketch[Arduino MCU sketch]
    CAN[Future MCU CAN node] -.-> Sketch
    Sketch <-->|RouterBridge RPC| Python
    Python --> Signals[Named signals + freshness]
    Python --> Motion[Calibration + motion recording]
    Signals --> Web[WebUI / GTK touch window]
    Motion --> Web
    Motion --> DB[Local SQLite + CSV]
    Host --> Cloud[Existing optional Cloud publisher]
```

The web pages consume `/api/state` and a small explicit action API. Hardware
code stays in source adapters; processing and recording are independent Python
modules with contract tests. No browser action names an arbitrary RPC or shell
command. The host socket is inside `data/host/`, automatically mounted by App
Lab, and accessible only to the board user.

The MCU currently provides `vehicle.motion_batch`, returning a JSON string:

```json
{"v":1,"source":"modulino-movement","boot":123,"clock_ms":1010,"dropped":0,"available":true,"samples":[[1,1000,0.0,0.0,1.0,0.0,0.0,0.0]]}
```

Each row is sequence, milliseconds, accelerometer X/Y/Z in g and gyro X/Y/Z in
degrees/s. The ring holds 128 samples; an RPC drains at most 32. The app validates
the entire batch, detects wrapping clocks/sequences and expires motion after
0.5 seconds without a fresh sample.

The reserved future method `vehicle.can_signals` returns decoded values:

```json
{"v":1,"source":"mcu-can","values":{"speedKph":12.0,"rpm":850},"ages_ms":{"speedKph":0,"rpm":20},"ttl_ms":500}
```

Known names/units are in `vehicle_console/signals.py`. The driver must preserve
each signal's age rather than refreshing an old CAN value on every RPC. Fresh
MCU CAN values take priority over OBD; OBD is the fallback after CAN expiry.
The Python entry point has an opt-in `VEHICLE_CAN_ENABLED=1` switch for that
future producer. Alternatively, set `"can_enabled": true` in the app's
`data/settings.json` and restart it. CAN polling has its own worker so an absent
producer does not stall motion polling. It stays off with the current sketch.

Adding a CAN node means implementing the MCU transport/vehicle signal map and
enabling this adapter. The current CAN contract feeds the independent console;
feeding CAN into LIVI and Cloud also requires extending the host publisher
boundary. Motion CSV is local and is not yet uploaded to Arduino Cloud.

## Internet and operation

Android Auto uses the phone's internet for projected applications. The tested
Linux uplink is a separate Bluetooth PAN connection to the same Pixel.

Enable mobile data and **Bluetooth tethering** on the phone, then on the board:

```sh
python3 ~/unoq-car-computer/scripts/connect-phone-internet.py PHONE_BT_MAC --autoconnect
```

This leaves LIVI's Wi-Fi AP in place. It verifies the route and an HTTPS request,
but does not provision Cloud credentials or create GPS data. On the checked
Pixel, the first PAN attempts disconnected immediately; toggling tethering off
and on resolved that. Long-term concurrent projection/OBD/audio testing remains.

Useful board commands:

```sh
systemctl --user status unoq-vehicle-console
systemctl --user status unoq-vehicle-launcher
arduino-app-cli app ps
curl -s http://127.0.0.1:7000/api/state
systemctl --user disable --now unoq-vehicle-console
```

Disabling the app service leaves LIVI running. Disable the launcher too if
you want to keep the backend stopped; otherwise its next native-button tap
starts the prepared app again. To disconnect its host link,
remove `console_socket` from the telemetry configuration and restart
`unoq-car-telemetry`. The original configuration is saved as
`config.before-vehicle-console.json` beside the live configuration. The MCU
sketch keeps sampling into its bounded queue until replaced or reset.

References: [Arduino App specification](https://github.com/arduino/arduino-app-cli/blob/9b88d69daa1703a6e292ac9324e9ca10056a50c6/docs/app-specification.md),
[RouterBridge](https://github.com/arduino-libraries/Arduino_RouterBridge/tree/f7aab84a5623d466491e71a59f3c9ba962a91d67),
[Modulino library](https://github.com/arduino-libraries/Arduino_Modulino/tree/24d08a94ac4e8f83aed211df0fa6f38e9994b164),
[LIVI custom UI support](https://github.com/f-io/LIVI/blob/60e2d6572e775d81e6529cbef2a08e85c17b4ce3/DEBUGGING.md).
