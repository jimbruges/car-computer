# Vehicle Console

[Install / update](setup.md) · [Themes](themes.md) · [OBD / Cloud](integrations.md)

Vehicle Console is an independent **Arduino App Lab app** alongside unmodified
LIVI. Python provides the WebUI and processing; the UNO Q’s MCU reads Modulino
Movement and sends timestamped batches through RouterBridge. A host service
owns Bluetooth OBD and audio/device management.

![R.S. Monitor on the UNO Q](screenshots/vehicle-console-rs-monitor.png)

## Open and use the app

After [installing and linking the Python-only app](setup.md#4-import-and-prepare-vehicle-console),
tap LIVI’s **camera icon**. From Android Auto, use its return-to-car control
first to reach LIVI’s native menu. **Return to LIVI** closes the console window
and selects projection. App Lab’s browser WebUI on port 7000 also works.

| Page | Function |
| --- | --- |
| Vehicle | Fresh speed, RPM, temperatures and other supported OBD values. |
| Race Monitor | Instruments, G forces, Performance and manual Laps; calibration/recording included. |
| Diagnostics | Fault codes, emissions readiness and Recordings (vehicle/motion CSV logs and race results). |
| Navigation | Phone projection with map touch controls beside live speed, RPM and calibrated horizontal G. |
| Header Settings | OBD, audio, Modulino mounting, appearance and race setup; beside Theme. |

Four large buttons along the bottom switch main screens and remain visible
while using Settings. All main screens and Race Monitor views fit without
scrolling at 1280×800; diagnostic/recording lists use Previous/Next pages.
Settings may scroll. Vehicle’s header arrows reveal six supported readings
per additional page. Page one retains the saved layout; every additional card
supports the same three-second picker and Original restore. Unsupported
values stay out of automatic pages; explicitly chosen values may remain blank.

Missing readings stay blank; loss of a source never creates simulated values.
Before calibration, G forces stays blank and asks for calibration at rest.
It never displays raw gravity as vehicle acceleration. Stationary calibration
is saved across app and MCU restarts; moving the sensor requires recalibration.
[Race Monitor](race-monitor.md) explains timers and sampling limits. There are no phone-GPS controls.
The app’s native window checks `/api/state` before opening and while running.
If the backend fails, a native recovery view provides **Return to LIVI** without
requiring the app server. Escape also exits; the web view reloads when the
endpoint returns.

## Trip averages and peaks

Vehicle and Race Monitor share one session, starting when the app starts.
The backend keeps accumulating while you switch screens, return to LIVI or
close the console window. **Reset trip**, beside Settings in the header,
shows the elapsed hours/minutes and asks for confirmation before clearing
the summaries. Calibration, settings, recordings and active race timers are
preserved. Restarting the app begins a new trip; trip summaries are kept in
memory rather than saved to disk.

Vehicle cards show a compact average and maximum for speed, RPM, coolant and
throttle. Fuel and battery show average and minimum instead. Their bars use
a dotted average marker and a solid peak/minimum marker. Race Monitor uses
the same summaries for its speed display and engine/throttle/coolant bars.
The API also summarises intake and ambient temperatures when supplied; gear
is excluded because averaging gear numbers is not useful.

Averages are weighted by time between fresh observations, rather than by UI
refreshes or the number of samples. Genuine zero-speed observations count
while stationary. Missing, stale or invalid readings and source changes do
not fill gaps. There must be two continuous observations before an average
appears; a single reading can still establish a peak. These are averages over
the sampled intervals, not an estimate for disconnected portions of the trip.

**Race Monitor → G forces** shows each axis's average absolute acceleration
and peak magnitude. The plot retains directional extrema as a dashed envelope
and draws dotted signed-average lines with a square mean marker. Absolute
averages in the cards keep braking/acceleration or left/right turns from
canceling each other. Only fresh, calibrated, unclipped samples contribute;
the MCU clock supplies the time weighting. The plot's fixed ±1 g grid clips
marks beyond its range, while numeric summaries retain the full values.
Recalibration, mounting changes or MCU restart clear G summaries independently
so different coordinate systems are not combined; vehicle summaries continue.

## Device settings

### OBD adapter

![Actual OBD settings view](screenshots/vehicle-console-settings-obd.png)

1. Plug the ELM327 into the car, turn ignition on and close any phone app using it.
2. Open **Settings → OBD adapter → Search for devices**. Search runs for 15 seconds.
3. Choose the adapter by name/address and **Pair**. Try its documented PIN;
   `1234` and `0000` are common. **Other PIN…** opens a touch keypad.
4. Compare any confirmation code with the receiver before accepting.
5. Pairing trusts/selects the adapter and reconnects the existing telemetry
   owner. Wait for **Connected to the vehicle** before expecting readings.

**Disconnect OBD** (or a device row's **Disconnect**) keeps the pairing and
selected adapter but pauses automatic reconnect, including after app/board
restart. Choose **Reconnect OBD** or **Use for OBD** to resume. **Forget…** in
the device list asks for confirmation, removes the BlueZ pairing and clears
the selected target when it matches. Saved car history, logs and scans remain.

Use **Reconnect OBD** to retry or change **Serial channel** if the adapter uses
another RFCOMM channel; 1 is the starting value.

This driver supports Bluetooth Classic SPP/RFCOMM ELM327. BLE-only variants
need a different transport. Projection phones stay managed by LIVI and are
excluded from these lists. The user confirmed an actual ELM327 connection and
diagnostic scan in the car on December 4, 2026.

### Available readings and instrument layout

![Actual car capability and layout settings](screenshots/vehicle-console-settings-vehicle.png)

**Settings → Readings → Vehicle** opens the
layout controls. **Automatic** chooses up to six readings from advertised PID
support, confirmed car history and decoded CAN observations. **Custom** lets
you choose/order one to six readings; an empty slot removes an instrument.
Choose **Save layout** to apply edits. Instruments keep their positions during
temporary dropouts; expired values show `--`, never cached values as live data.
Intake and ambient temperatures participate in the same trip statistics as
coolant. Gear can be selected when a future CAN source supplies it.

Choose **Race Monitor** in those settings to edit its independent layout,
with one main reading and up to three bars.
Automatic prioritises speed/RPM/throttle/coolant, filling missing slots from
other available metrics; Custom lets you choose their order. Vehicle and Race
Monitor choices are saved separately. Draft edits survive switching between
these two targets. Timing, distance, shift lights, G forces and logging continue
to use their required sources regardless of the display choices.

For a quick change, hold any numeric reading for **three seconds**. A progress
line fills under the panel, then the popup opens. This works on Vehicle, Race
instruments (including the optional gear value), G forces, Performance, Laps,
Diagnostics and Navigation. The shared catalog includes every built-in reading:
OBD/CAN values, acceleration axes, horizontal G, rotation, launch/distance times,
lap times and diagnostic counts. Units and car availability appear beside choices.

**Original: [panel name]** is the first option and restores the panel's underlying
reading, title, units and graph/summary. Original metrics are also present in the
normal catalog, so replacing a timer or lap value cannot make it unreachable.
Each panel saves an independent override on the board; duplicates are allowed.
Timing, logging and the automatic/custom layout continue using their original
sources. A replacement hides the original graph/summary to avoid attaching it
to a different value. **Cancel** and choosing the current reading leave settings
unchanged. Short taps, finger movement, extra touches and leaving the screen
cancel the hold. Keyboard users can focus a panel and press Enter.

**Settings → Readings → All screen readings** offers the same panel/metric editor
and **Restore default** button without a hold. Vehicle/Race layout controls above
it still handle automatic selection, order and removal of base instruments.

![Three-second reading picker on the UNO Q](screenshots/vehicle-console-reading-picker.png)

*Actual app capture. Availability comes from the saved car history; disconnected
readings remain blank.*

The capability list distinguishes **Not supported**, **Not observed**, **Advertised · awaiting reading**,
**No valid response**, previously observed and live readings. The older host
logged successful values but not ECU support masks; those logs are migrated
as observation evidence only. New connections persist the advertised masks
and valid/failed response status. The profile describes the last vehicle on
the selected adapter, which is not a VIN. A different advertised mask replaces
the old evidence. Vehicles with identical masks cannot be distinguished.

The Twingo II RS 133 expansion decodes 97 standard PIDs into 142 vehicle values,
including load, manifold pressure, ignition advance, fuel trims, oxygen/lambda
readings and pedal/throttle variants. ECU responses determine the additional
supported set. Advertised support without a successful reading does not qualify
for the automatic layout or as an available instrument. **Available** narrows the hold picker; **All readings** retains
unobserved options and **Original** stays reachable in either view. **Export
OBD capabilities** downloads advertised masks and bounded recent raw replies.
[Candidate sensors, capture steps and Renault-specific limits](twingo-rs-obd.md).

The retained December 4 car log contains speed, RPM, coolant, intake air and
throttle. Fuel level, ECU voltage and ambient temperature have no successful
observations in it. Absence in that older log does not prove an unsupported PID.
Only these five confirmed readings populate the automatic layout until a new
successful ECU response or CAN source supplies further evidence. The later
saved mask contains 19 data PIDs and 27 populated readings. It does not
advertise ECU voltage (0142); an adapter supply-voltage measurement would be a
different reading. Future decoded CAN can also supply gear.

### Audio output

![Actual audio settings view](screenshots/vehicle-console-settings-audio.png)

Put the car stereo/speaker in pairing mode, search in **Settings → Audio
output**, then **Pair** or **Connect & use**. On the stereo, select the UNO Q as
its Bluetooth music player and disconnect any other phone using media playback.
Successful media connection is verified by a real PipeWire output, then selected
for LIVI and the app. **Use output** also selects another live output manually.
A receiver must offer **A2DP media playback**; hands-free-only
receivers are insufficient.

The RadioSat's **audio device / music player** selection is correct for this
route. LIVI forwards receiver playback commands to Android Auto, and the
status service keeps its advertised playing/paused state current. The Sony
resume test passed after correcting that state. Exported phone track
information is on a separate player; steering-column controls and the
factory radio display still need a RadioSat test. See
[music controls and track information](use-and-troubleshooting.md#radiosat-music-controls-and-track-information).

| Output | Route |
| --- | --- |
| Lineout playback | Display speakers. |
| Headphones playback | Stereo aux/HPH jack. |
| Paired A2DP output | Bluetooth speaker/car stereo. |

Output changes are saved through LIVI’s local IPC and move its live streams.
An explicit choice also sets the PipeWire default. Adjust volume and optionally
play a two-second tone. The existing 16-bit speaker fix is preserved.
The **Display speakers: enabled/disabled** switch saves the speaker preference
on the board. Enabled allows the display speaker output; Aux and Bluetooth
silence speakers regardless. Disabled silences the mono LineOut route too,
because the display speakers and that connector share a DAC. Use the stereo
Aux/headphones jack for external audio with the display speakers off.

Offline outputs are labelled; reconnect the receiver or choose a wired output.
A saved Bluetooth output retries every 30 seconds while selected; choosing a
wired output stops those retries. Pairing remains saved after a media failure.

Each paired receiver has **Disconnect** and **Forget…** controls. Disconnect
pauses automatic retries across restarts and switches the selected receiver's
playback to Lineout/another wired sink when available. If none is available,
LIVI output is disabled until you select an output. **Connect & use** resumes
the receiver and playback. Forget requires confirmation and removes its pairing
and saved target, keeping the other devices and all logs/scans. Projection
phones are managed in LIVI and are excluded from these controls.
The connection job keeps its scoped agent through profile negotiation and
retries a busy A2DP profile once. Failures are logged with their BlueZ cause and
shown separately from pairing success. The user's My_Radiosat paired in the
car, but media negotiation failed on December 4. These changes still need a
repeat car test. Call/microphone routing and simultaneous projection/OBD/A2DP
also remain unverified.

### Modulino and appearance

Open **Settings → Modulino** to see sensor status, delivery rate and queue drops.
Tap an axis to use its in-page picker, then **Save mounting** and calibrate at
rest. Choices remain intact while readings refresh. The same pickers serve
PIN presets, serial channels and audio outputs.

**Theme**, in the header, and **Settings → Appearance** offer the same eight
presets. Appearance is saved in `data/settings.json`; previous browser-local
amber preferences migrate on first connection. Themes change only this app.
See [theme screenshots and details](themes.md).

Under **Appearance → Button sounds**, choose **Soft click**, **LCD beep** or
**Twin chime**, or turn feedback **Off**. Selecting a sound previews it; a
separate **Button volume** slider and **Preview sound** button let you adjust
it without changing music volume. Choices are saved on the board and survive
app restarts and theme changes. Soft click at 25% is the initial setting.
The three waveforms use the full button-volume range; 100% is near full
digital level. Soft click is a rounded short pulse suited to the display's
small speakers.

Touch and keyboard button activation sound once, including dynamically added
option pickers and PIN keys. Screen refreshes and disabled buttons stay silent.
The short synthesized sounds need no internet or downloaded audio files.
In the native console, use **Settings → Audio output** to select the device's
output. If you open the WebUI on a laptop/phone, clicks play on that browser's
device. A missing board audio output is reported below the preview controls.

![Button sound settings on the UNO Q](screenshots/vehicle-console-settings-sounds.png)

**Settings → Race setup** holds the distance target and shift RPM. Configure
these before starting timing; the default shift cue is off.

## Movement firmware

Connect Movement to the UNO Q’s Modulino/Qwiic connector. The pinned library
selects `Wire1` automatically; the sketch detects/retries an absent module.
The MCU samples independently of the Python UI.

For the normal boot setup, use the default Python-only app ZIP and flash the
sketch separately as described in [installation step 7](setup.md#7-optional-add-modulino-movement).
The checked versions are Arduino Zephyr 1.1.0, RouterBridge 0.4.4 and Modulino
0.10.0; profiles/checksums are in `firmware/vehicle-sensors/`.

Alternatively, build an App Lab ZIP with a sketch on your computer:

```sh
python3 scripts/package-vehicle-app.py artifacts/vehicle-console-with-mcu.arduino-app.zip --with-mcu
```

Importing/running this variant replaces the current MCU sketch and can download
isolated build dependencies. Use the Python-only import for this project’s
user-service autostart. The offline build/flash helpers verify locked libraries
and preserve an MCU backup before flashing; an older board flash helper uses
a different offset and should not be substituted.

## Mount, calibrate and record

1. Mount the module firmly relative to the car.
2. Set axes pointing **Forward, Left and Up** in Settings. A valid mapping is a
   signed permutation with three different sensor axes: `[2, -1, 3]` means
   +Y, −X, +Z. Each sign can be flipped independently; gyro CSV values stay
   in raw sensor axes.
3. Keep the vehicle/sensor still and press **Calibrate while stationary**.
   The app gathers two seconds of fresh samples and rejects movement.
4. Open **Race Monitor → G forces** and start recording. It stops manually, after two minutes /
   15,000 samples, or when fresh sensor data/calibration is lost.
5. Export from Diagnostics → Recordings. Up to 20 sessions are retained. The native window
   saves to `~/Downloads/VehicleConsole/`; App Lab’s browser uses its downloads.

**Return to LIVI** closes the native window, not the App Lab backend. Motion
and vehicle recordings, trip statistics and active race timers continue while
LIVI is visible, and reopening shows the same session. Motion recording still
has its two-minute / 15,000-sample limit and stops if sensor freshness or
calibration is lost; it is intended for short captures. Vehicle logging can run
for four hours / 100,000 rows. Stopping App Lab, restarting its backend or
powering off the board ends active recordings/timers; saved sessions remain.

Mounting persists. Calibration is repeated after an app/MCU restart or changing
mounting; stop recording before changing either. The sketch’s nominal rate is
104 Hz, with ±4 g acceleration and ±2000°/s gyro ranges. Bench delivery was
approximately 89–92 Hz. Live rate is measured from MCU timestamps.

Calibration subtracts the stationary acceleration vector. It does not fuse
orientation, compensate changing road slope or determine speed by integration.
Tilt affects relative G readings. Dragy-equivalent accuracy is not implemented.
Race Monitor separately derives
speed/distance estimates from timestamped OBD/CAN speed; it does not integrate acceleration into a speed estimate.

CSV retains raw acceleration/gyro, relative G, boot ID, sequence, MCU uptime,
host observation time and clipping. Queue overflow and sequence gaps are
reported; interrupted recordings are marked after restart. Recent unflushed
samples may be lost on power failure.

## Diagnostics

The existing host polling thread owns every ELM command; the console queues
its scan rather than opening another RFCOMM connection. It reads stored,
pending and permanent standard codes, check-engine/MIL status and emissions
readiness. Unsupported/malformed replies remain unavailable.

Codes from headerless ECU replies are combined and do not identify individual
modules. The last completed scan is saved in `diagnostics.json` in the host
state directory and remains visible when disconnected or after restart. An
unsuccessful scan retains the previous report and its original timestamp.
Scans made before this release lived only in memory; a rebooted old scan cannot
be recovered if its code values were never logged.

Tap a code for a paged offline explanation. The bundled OBDex reference covers
9,533 generic codes under CC0; its upstream revision, source hashes and data
license are in `carcomputer/data/`. Unknown/manufacturer-specific codes explicitly
require the model/ECU's service information. These descriptions explain the
detected condition; they do not identify a failed part or prescribe a repair.
No local LLM brick or network connection is required. Reference import is an
optional developer operation using `scripts/import-dtc-database.py` and PyYAML;
the installer uses the bundled data.

**Clear codes…** is a separate engine/emissions Mode 04 operation. Read codes
on the current connection first. Park with ignition on and engine off; fresh
zero speed and RPM normally confirm readiness. This Twingo ECU held exactly
206/244 RPM with atmospheric MAP and 100% load when the engine was off. For
that narrow pattern, the dialog requires a physical engine-off confirmation;
the ELM owner checks unchanged RPM, zero speed, pressure and load three times
over five seconds. Opening the dialog queues fresh owner-thread speed/RPM
queries, plus MAP/load for the held-RPM pattern, ahead of background polling.
Stale background samples therefore do not block preparation. Missing or
inconsistent fresh replies and other nonzero RPM readings still block clearing.
The raw RPM is preserved. Review the effects and confirm within 30 seconds. The single ELM owner rechecks both readings before sending the command,
saves the pre-clear report and rescans afterwards. Confirmation is one-use and
expires on disconnect; an ambiguous acknowledgement never becomes success or
an automatic retry. Clearing also erases freeze frames and resets emissions
readiness. Permanent codes cannot be erased this way. This is not Renault
ABS/airbag/UCH clearing, ECU coding or actuator control.

Code details also show first/last **console observations**, persisted by adapter
and code group in `fault-history.json`. These are not ECU occurrence dates.
Standard OBD supplies no fault calendar timestamp. A matching Mode 02 frame
zero can provide historical RPM, speed, temperatures, pressure, load, throttle,
trims and advance. Advertised MIL/clear counters provide context, not code age;
maximum/saturated counters are labelled. Failed scans never mark codes absent.
Observation dates depend on the board clock.

### Vehicle / OBD recordings

Tap **Record vehicle** on Vehicle or **Diagnostics → Recordings → Vehicle / OBD**, then
**Stop vehicle log** when finished. The app records all available decoded
vehicle signals, independent of the chosen instruments. Returning to LIVI or
changing pages does not stop a log. **Export CSV** downloads to
`~/Downloads/VehicleConsole/vehicle-ID.csv` in the native window, or the browser's
download location. Motion recordings remain separate.

`data/vehicle.sqlite` retains the latest 20 sessions, each capped at 100,000
rows or four hours, whichever comes first. CSV contains UTC sample time, elapsed
seconds, field, value, unit, OBD/CAN source, host observation time and validity.
Repeated snapshots and pre-start/stale samples are not recorded as new readings.
Loss of a previously present signal creates one `unavailable` row with an empty
value. These are decoded signal observations sampled by the app, not every raw
ELM response or a CAN bus capture. Writes flush every half-second; interrupted
sessions are marked after restart, and recent unflushed rows may be lost on power
failure. The updater refuses to interrupt either recording type.

The host also keeps its existing rolling `history.sqlite` log of at most 10,000
snapshots. It is automatic, bounded and useful for troubleshooting; it is distinct
from these user-controlled exportable sessions.

## LIVI integration and recovery

The independent launcher watches LIVI’s published
`~/.config/LIVI/state/status.json` (`version: 2`, `payload.ui.path`) for entry
into `/camera`. It checks LIVI’s IPC protocol, prepares/starts the backend if
needed, validates the actual HTTP app response, then opens one GTK/WebKit
window. Repeated updates cannot create more windows; leaving the page cancels
a delayed launch. Saved camera state at startup is returned to projection so
it can be selected again.

The native web view paints black before the first page loads, avoiding WebKit’s
default white flash. Backend failures show a native recovery view with a Return
to LIVI button that works independently of the web app.

This reuses the stock camera destination while the launcher runs. The dashboard
retains its stock destination, and `autoSwitchOnReverse` is preserved. A camera
ID is kept if present; otherwise configuration uses an available ID or a local
marker to keep the stock tab visible. No camera device is created by the marker.

Return commands use LIVI’s telemetry HTTP endpoint; IPC `path` reports UI state
and does not navigate. There is no floating launcher or modified AppImage.
Disable the integration to restore the camera destination:

```sh
systemctl --user disable --now unoq-vehicle-launcher
```

The backend/MCU keep running. Reconfigure with `--autostart` to enable the entry
again. To keep the backend stopped too, disable both user services. Service
commands and data paths are in [maintenance](maintenance.md).

### Phone navigation inside Vehicle Console

Start a route in Android Auto, then open Vehicle Console from LIVI’s camera
icon. When the phone supplies route guidance, a strip above the instruments
shows the next instruction, road, distance and ETA/remaining journey information.
It also shows the phone’s maneuver image when available. It appears on all
main pages and follows the console theme. **Settings → Appearance → Phone
navigation → Directions: on/off** saves whether to show it.
While directions are visible, they use the small footer status area’s space
so the instrument panels and touch controls retain their height.

The host reads a small allowlist from the existing LIVI IPC status request;
the App Lab app receives no phone credentials, LIVI configuration or device
list. The strip follows LIVI’s selected projection session, clears when that
session or route ends, and disappears on a host/backend outage. Repeated IPC
snapshots provide current core state, not a guarantee that the phone has sent
a new instruction each second. Fields omitted by a navigation app stay absent.

The strip is turn-by-turn guidance; the separate Navigation tab displays the
full projection picture, as described below. Neither provides a GPS coordinate feed. LIVI’s pinned Android Auto discovery advertises a navigation
image channel, and its core publishes instruction/distance/ETA fields even when
the main screen is LIVI/camera. Its configuration IPC has no map-video subscription.
CarPlay route guidance uses the same state boundary if authentication is
provided; this board’s CarPlay remains disabled under the no-extra-hardware constraint.

The interface was checked against LIVI commit
`60e2d6572e775d81e6529cbef2a08e85c17b4ce3`, particularly
`native/crates/livi-aa-stack/src/discovery.rs`,
`native/crates/livi-core/src/projection/aa.rs`,
`native/crates/livi-core/src/projection/sessions.rs` and
`native/crates/livi-core-proto/src/message.rs`. Live phone-route behavior still
needs testing with the Pixel; layout fixtures are not evidence of phone delivery.

### Full picture-in-picture Navigation tab

![Recordings inside Diagnostics](screenshots/vehicle-console-recordings.png)

![Navigation tab without a connected phone](screenshots/vehicle-console-navigation.png)

*Actual UNO Q app captures; the car and phone were disconnected.*

**Navigation** replaces the former Recordings bottom button. Saved data lives
under **Diagnostics → Recordings**, with Vehicle / OBD, Motion logs and Race
results sub-tabs. Recording lifetime and CSV export behavior are unchanged.

Connect Android Auto, open Maps in LIVI, then open Vehicle Console
and tap Navigation. The full selected phone projection fits beside fresh
speed, RPM and calibrated horizontal G. It preserves the phone image's aspect
ratio; it displays whatever the phone has selected, rather than a separate
map API. The updated compositor relay maps taps, drags and pinch gestures to
the displayed picture. Restart the display service after updating the relay.
Missing readings stay blank and uncalibrated G is blank.
This board's CarPlay remains disabled without authentication hardware.

The base launch script uses LIVI's supported `LIVI_COMPOSITOR_BIN` override to
run `scripts/livi-compositor-relay.py`. It locates and launches the original
compositor from the mounted LIVI resources, without modifying the AppImage.
Stock `compositor.ctrl` accepts one controller, so the relay keeps LIVI's
control/event stream and exposes a separate private `vehicle-projection.sock`
for placement. Vehicle Console never takes over the native compositor socket.
The stock compositor fits its existing decoded video into the requested
rectangle; GTK/WebKit opens a matching transparent aperture. There is no second
video decoder, phone screen scraping or video feed over the App Lab HTTP server.

The native helper renews a two-second placement lease. Leaving Navigation,
returning to LIVI, endpoint loss or window closure restores LIVI's latest
normal geometry/visibility; a window crash expires the lease automatically.
Android Auto's exit/receiver action closes the native Console window and
reveals LIVI across the full display. The helper follows LIVI's front selection
because the phone's video session can remain connected after this action.
Repeated renewals do not reconfigure an unchanged plane. If the relay is missing,
no phone video is active, or this is a browser window, an explanatory placeholder
appears. The native recovery/Return controls remain available independently
of the App Lab endpoint.

The control format was checked against the pinned compositor's `ctrl.rs`,
`layout.rs` and `shell.rs`, and core resource/process startup. Tests cover real
Unix-socket forwarding, initial notifications, fragmented commands, connection
loss, restoration, bounded placement and repeated leases. The native aperture
and fixed layout can be verified without a phone; actual Maps delivery still
requires a live Pixel test. See [validation](validation.md) for observed results
and [maintenance](maintenance.md#projection-relay-recovery) for rollback.

## Source boundaries and future CAN

```mermaid
flowchart LR
    ELM[Bluetooth ELM327] --> Host[Single OBD owner and device settings]
    Host <-->|Private Unix socket| App[App Lab Python]
    Host --> LIVI[LIVI telemetry]
    LIVI -->|Read-only route guidance| Host
    Movement[Modulino Movement] --> MCU[Arduino sketch]
    CAN[Future CAN node] -.-> MCU
    MCU <-->|RouterBridge| App
    App --> UI[WebUI / native window]
    App --> Data[Local settings and motion CSV]
    Host --> Cloud[Optional Cloud publisher]
```

The app gets no system Bluetooth D-Bus/device access. Exact, validated host
operations handle asynchronous search/pairing, confirmation, selection and
audio. A target-scoped BlueZ agent never requests default-agent status or
replaces LIVI’s phone agent. PINs are not saved. OBD changes preserve unrelated
Cloud/GPS configuration and reach the single polling owner, which clears the
previous adapter’s live readings. The saved diagnostic report retains its adapter
identity and timestamp. No arbitrary shell or RPC is exposed.

MCU `vehicle.motion_batch` returns versioned JSON:

```json
{"v":1,"source":"modulino-movement","boot":123,"clock_ms":1010,"dropped":0,"available":true,"samples":[[1,1000,0.0,0.0,1.0,0.0,0.0,0.0]]}
```

Rows contain sequence, milliseconds, acceleration XYZ in g and gyro XYZ in
°/s. The ring holds 128 samples; a call drains at most 32. The entire batch is
validated; wrapping timestamps/sequences are handled and motion expires after
0.5 seconds without a fresh sample.

The reserved `vehicle.can_signals` contract carries decoded signals:

```json
{"v":1,"source":"mcu-can","values":{"speedKph":12.0,"rpm":850},"ages_ms":{"speedKph":0,"rpm":20},"ttl_ms":500}
```

The driver must preserve each signal’s age. Fresh CAN outranks OBD; OBD is the
fallback when CAN expires. CAN polling is an independent optional worker,
enabled with `can_enabled: true` in the app settings or `VEHICLE_CAN_ENABLED=1`.
The physical driver and vehicle map are future work. Feeding CAN to LIVI/Cloud
also requires extending the host publisher; motion CSV upload is not implemented.

### Adding editable readings

All numeric panels share `assets/readings.js`; pages do not need their own
gesture handlers or save endpoints. Add a new panel inside a `section.screen`
with a stable readout ID and a catalog key:

```html
<article><h2>Engine</h2><p id="new-screen-engine" class="reading"
  data-reading-metric="rpm">--</p><span>rpm</span></article>
```

Discovery adds the hold gesture, picker and Settings entry automatically. Static
panels with a catalog key also receive live values through the shared renderer.
Use stable IDs across versions; saved overrides are keyed by slot ID in
`settings.json` under `reading_overrides`. Dynamic instrument cards use stable
layout-slot IDs through `bindReadingHold`. Changing or removing a base field
does not remove that slot's saved override; **Original** returns to its current
base field. Avoid index-derived fallback IDs for new static panels.

Register new standard OBD metrics in the packaged
`python/vehicle_console/resources/obd-mode01.json` with payload length, byte
decoder, unit/precision, range and summary eligibility. `catalog.py` and the
host decoder read that same file; its fields automatically join the signal and
readout catalogs. Other source metrics can use `catalog.py` or `readings.py`;
add value/freshness handling in `readoutValue` for a new metric kind.
The one catalog then exposes it to every panel and settings picker. The
validated `reading_slot` action accepts `{slot, metric}`; `metric: null` removes
only that slot's override. Source polling, statistics and recordings are
independent of these display settings.

The HTTP state sends one vehicle capability catalog; Race instruments refer to
it using `catalog_source: vehicle`. The WebUI enriches it from the shared
`readings.catalog` and reuses it for both pages. Empty extended trip metrics are
omitted until a valid sample arrives. These keep the full catalog within the
native readiness response limit; clients should tolerate missing statistics.

## Data, updates and validation

The imported app’s `data/` holds `settings.json`, `motion.sqlite`, `vehicle.sqlite` and `host/`.
Race Monitor also keeps its bounded history in `race-results.json`.
It is excluded from packages. The repository and imported app are separate:
use [the updater](setup.md#update-an-existing-board) to copy new code/assets
without losing local data or reflashing the MCU.

Phone projection does not automatically give Linux internet or GPS.
[Bluetooth tethering / Cloud setup](integrations.md#internet-and-location)
explains the tested uplink and remaining provisioning.

[Validation](validation.md) records actual board/touch tests and hardware still
pending. Sources: [Arduino app specification](https://github.com/arduino/arduino-app-cli/blob/9b88d69daa1703a6e292ac9324e9ca10056a50c6/docs/app-specification.md),
[RouterBridge](https://github.com/arduino-libraries/Arduino_RouterBridge/tree/f7aab84a5623d466491e71a59f3c9ba962a91d67),
[Modulino](https://github.com/arduino-libraries/Arduino_Modulino/tree/24d08a94ac4e8f83aed211df0fa6f38e9994b164).
