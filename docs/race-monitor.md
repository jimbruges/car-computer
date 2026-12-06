# Race Monitor

[Vehicle Console](vehicle-console.md) · [Install / update](setup.md#update-an-existing-board)

Tap the large **Race Monitor** button at the bottom of Vehicle Console.
Its four fixed views are **Instruments**, **G forces**, **Performance** and
**Laps**. G forces has been merged here. None of these views scroll. **Settings** is now in the header beside **Theme**.

![Race Monitor on the UNO Q](screenshots/vehicle-console-rs-monitor.png)

This is a live board capture. The Modulino is connected; vehicle speed/RPM
stay blank until the ELM327 is connected to a powered car. No sample vehicle
values are included.

## Instruments and shift indicator

The instrument view combines a main reading, up to three bars and the Movement
G plot. Open **Settings → Readings → Race Monitor**, or hold an instrument
for **three seconds** to choose a replacement from its popup.
**Automatic** fills the instruments
from the car's available signals, prioritising speed, RPM, throttle and coolant,
then intake air and other readings. **Custom** lets you choose one to four
readings: the first is the large main value, the rest are bars. Empty slots remove
instruments. **Save layout** applies the choice independently of Vehicle's layout.
Intake/ambient temperatures, ECU voltage, fuel and future CAN gear use the same
catalog, availability status and trip summaries as Vehicle. A selected unavailable
reading shows `--`; gear has no trip average.

The hold picker saves an independent choice for that panel immediately; it also
works on G forces, Performance and Laps. Its catalog includes all built-in
timers, lap values, Movement and OBD/CAN metrics. **Original** is always first
and restores the underlying value, units and graph/summary. Cancel leaves settings
unchanged. Settings → Readings → **All screen readings** provides the same
choices and restore control. Automatic/custom controls and the full instrument
layout editor remain in Settings.

![Reading replacement popup on the UNO Q](screenshots/vehicle-console-reading-picker.png)

These are display choices. Performance still uses timestamped speed; shift
lights still use RPM; G forces uses Movement; logging still captures all
available vehicle signals. Changing the display does not substitute another
PID for those measurement inputs, stop a timer or change OBD polling.

Open **Settings → Race setup**, choose a **Shift indicator** RPM appropriate
for the engine and save the setup. It starts disabled, rather than guessing an engine's shift point.
The segmented bar builds toward the selected RPM; **SHIFT** appears at the
threshold. No throttle/ECU command is issued.

Generic OBD does not provide a reliable gear number. The screen reports gear
only if a future decoded CAN source supplies `gear` (1–10), or it is explicitly
selected as an instrument. The extra gear box is hidden when unavailable or
already selected elsewhere in the instrument layout. It does not infer
gear from an unconfigured RPM/speed ratio. A stale RPM reading disables the cue.

## G forces

Live forward, lateral and vertical values plus the G plot come from the
Modulino Movement. Before calibration, G readings and the plot stay blank with
a calibration prompt. Mounting axes are set in **Settings → Modulino**. Calibrate at rest
to remove gravity; a two-second stationary sample window is required.
A failed calibration explains what to retry; raw gravity never enters the G display.
Each axis sign can be changed independently, with distinct X/Y/Z channels.
Calibration is saved across app/MCU restarts. Changing axes clears it; moving
the mounted sensor requires a fresh stationary calibration. Tilt still affects
this fixed-offset measurement.

**Record motion** requires successful calibration. Saved CSV logs are in
**Diagnostics → Recordings → Motion logs**, three per page.

G cards also show **Avg abs** and **Peak** since the trip's G session began.
The plot's dotted lines/square show signed mean position; its dashed envelope
retains peak braking/acceleration and left/right extrema. The grid stays at
±1 g, with full peaks retained in the numeric summaries. Fresh calibrated,
unclipped samples are weighted using MCU sampling time, with missing intervals
excluded. Raw gravity readings never enter trip statistics.

**Reset trip** in the header clears Vehicle and G statistics together after
confirmation, preserving calibration and any recording or race timer.
Statistics accumulate even outside Race Monitor. App restart starts a new
trip; recalibration, mounting change or MCU restart starts new G summaries
without clearing Vehicle. Instrument bars share Vehicle's time-weighted
averages (dotted) and maxima (solid).
[Trip sampling rules](vehicle-console.md#trip-averages-and-peaks).

![Live G forces in R.S. Monitor](screenshots/vehicle-console-race-motion.png)

## Acceleration and distance timing

1. Select a finish distance in **Settings → Race setup**: 100, 200, 400 or
   1,000 metres, an eighth mile (201.168 metres), or a quarter mile
   (402.336 metres, the default). Save it before timing.
2. Confirm mounting and calibrate Movement at rest. Calibration is optional
   for speed-only timing, but required for launch onset detection and peak G.
3. Open **Performance**. Fresh speed must confirm standstill
   (≤1 km/h) for two seconds before **Arm at standstill** becomes available.
4. Arm on a closed course. Positive forward acceleration sustained above
   0.08 g for 0.1 seconds can identify onset; a fresh speed reading above
   2 km/h must confirm movement. Otherwise onset uses the speed standstill
   bracket.
5. Each run records every milestone reached before its selected finish:
   **0–30 mph**, **0–30 / 0–50 / 0–100 km/h**, **0–60 mph**, 100 / 200 /
   400 / 1,000 metres and **⅛ / ¼ mile**. It saves at the selected distance;
   later milestones remain blank. A short finish distance cannot produce
   timings for distances beyond it.

The six Performance panels start with **0–30 mph, 0–60 mph, ¼ mile, average
speed, top speed and peak G**. Average/top speed refer to the current trip.
Hold any panel for three seconds to select another timing, trip statistic,
run average/top speed, elapsed time, distance, G value or OBD sensor.
**Original** restores that panel's default. Existing panel overrides are kept.
The former 400 m default migrates once to ¼ mile; a subsequent explicit 400 m
choice remains saved.

**0–60 mph is 96.56064 km/h**, so it crosses before **0–100 km/h**. These
are separate interpolated thresholds, displayed to two decimal places with
an estimate marker. Sparse OBD observations can still limit their accuracy.

Speed crossings use linear interpolation between timestamped measurements.
Distance uses trapezoidal speed integration, with interpolation at the target.
The accelerometer supplies onset/peak G; its samples are not integrated into
speed or distance. Results have an estimate marker and show the combined
start/finish sample bracket. That bracket describes sampling resolution, not
a certified accuracy bound: ECU quantisation, wheel slip, transport latency,
and sensor alignment also affect measurements.

Gaps over two seconds, expired speed, source changes, implausible speed jumps,
stopping before the distance or a two-minute timeout invalidate the run. A
reconnect never resumes an interrupted measurement. Cancel and re-arm at
standstill. These are practical estimates, not Dragy-equivalent measurements.

While Race Monitor is open or timing is active, a short lease tells the existing
OBD polling owner to prioritise speed/RPM and rotate slower PIDs. It retains a
single ELM connection. Lease expiry restores ordinary polling. Achievable rate
depends on the adapter/ECU; an unresponsive PID can still invalidate timing.
Actual vehicle performance and Bluetooth concurrency testing remain pending.

![Performance view on the UNO Q](screenshots/vehicle-console-race-performance.png)

## Lap timing

**Start laps** starts a monotonic board timer. **Mark lap** completes
one lap and begins the next; **Stop laps** ends the session. Last/best times
are shown. Manual timing includes button reaction and HTTP request latency.
It works without vehicle data; estimated distance is marked partial/unavailable
if speed is missing. Completed laps survive restarting the app, but an active
lap/session does not resume after restart. Sessions stop after two hours.

![Lap timer on the UNO Q](screenshots/vehicle-console-race-laps.png)

## Phone location

The pinned LIVI adapters send receiver GPS toward Android Auto/CarPlay; they
do not expose the projected phone's location to Vehicle Console. Bluetooth
internet tethering does not provide location. Consequently the UI has no
GPS status, finish-line setting or automatic GPS lap controls. Manual laps
remain available. CarPlay remains disabled under the authentication-hardware
constraint.

Primary source references for the pinned GPS direction:
[LIVI GPS documentation](https://github.com/f-io/LIVI/blob/60e2d6572e775d81e6529cbef2a08e85c17b4ce3/README.md#gps),
[Android Auto adapter](https://github.com/f-io/LIVI/blob/60e2d6572e775d81e6529cbef2a08e85c17b4ce3/native/crates/livi-core/src/vehicle/aa_telemetry.rs),
[CarPlay adapter](https://github.com/f-io/LIVI/blob/60e2d6572e775d81e6529cbef2a08e85c17b4ce3/native/crates/livi-core/src/vehicle/cp_telemetry.rs).

## Data and extension points

Recent completed/invalid launches and completed laps are bounded to 20 records
in the imported app's private `data/race-results.json`. Configuration lives
in `data/settings.json`; both are excluded from shared packages.
Running timers are never persisted. A code update refuses active timing.

`python/vehicle_console/race.py` processes timestamped signals independently
of OBD transport, RouterBridge and the UI. Motion supplies launch events/peaks;
decoded CAN can replace OBD speed without rewriting the timers. The private
host `performance_poll` operation only grants a ten-second polling lease.
Race actions are explicit and validated; they cannot issue raw ELM/ECU commands.

An optional external-location adapter and gated lap detector remain isolated
in the processing layer for a future location producer; there are no UI
controls that imply the connected phone provides this data. No producer or
GPS hardware is bundled.
