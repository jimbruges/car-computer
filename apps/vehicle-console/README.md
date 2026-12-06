# Vehicle Console · Arduino App Lab

Recordings and trip/race processing continue when the native window returns
to LIVI. Reopen to resume viewing the same session; normal recording limits
and sensor freshness still apply. Stopping/restarting App Lab ends active sessions.

Optional phone directions appear above the instruments through LIVI’s existing
read-only navigation IPC. Configure them in Settings → Appearance. Turn-by-turn
guidance is supported by the pinned source; a real phone-route test is pending.

**Diagnostics → Recordings** contains vehicle/OBD logs, motion CSV exports and
race results. The fourth bottom button is **Navigation**, a full phone-picture
view beside speed, RPM and calibrated horizontal G. Select Maps in LIVI first.
The picture appears only in the UNO Q native window, through the repository's
compositor relay; the browser shows a placeholder. The updated relay maps
touches to the picture for taps, pan and pinch gestures. Restart the display
service after updating the relay. No phone GPS coordinates are extracted.

Automatic/custom vehicle readings, saved OBD diagnostics with an offline code
reference and confirmed code clearing, OBD/CAN CSV logs, Modulino Movement recording,
Bluetooth/audio setup and eight local themes alongside unmodified LIVI.
Race Monitor combines engine/G instruments with estimated speed/distance runs,
an RPM shift cue and manual laps. G forces is inside Race Monitor. Four large
main navigation buttons stay visible; main screens do not scroll. Settings
can scroll and opens beside Theme in the header.
The WebUI runs in Python; Movement sampling runs on the MCU via RouterBridge.

Vehicle and Race Monitor share running trip averages and peaks, with dotted
average markers and peak/minimum markers. The header's **Reset trip** starts
a new statistics session without stopping recordings or race timers.
Statistics stay in memory and restart with the app; G summaries require
calibration and restart when calibration or mounting changes.

**Settings → Readings** configures Vehicle and Race Monitor independently.
Hold any numeric reading for **three seconds** to open its replacement picker,
including G forces, performance, laps, Diagnostics and Navigation. A progress
line shows the hold; **Original** restores the underlying reading. The picker
includes all built-in readings, including timers and lap values. Settings →
Readings → **All screen readings** offers the same per-panel choices.
Selections persist independently of the automatic/custom instrument layouts.
Race Monitor has one main value and up to three bars.
Both layouts support automatic capability selection or custom order;
display choices do not change timing, shift or logging inputs.

The extended OBD catalog decodes 97 standard PIDs into 142 values, plus future
CAN gear. ECU discovery determines availability; no model-name preset invents
sensor support. The picker includes **Available / All readings**. Export OBD
capabilities in Settings → Readings to capture masks and recent raw replies;
CSV records every fresh decoded value. See `docs/twingo-rs-obd.md` for the
Twingo II RS 133 candidates and Renault-specific ECU limits.

OBD and Bluetooth audio rows provide **Disconnect** and confirmed **Forget…**.
Disconnect pauses reconnect across restarts; Forget removes pairing while
keeping recordings and scans. A selected audio receiver falls back to a wired
output on disconnect when available.

**Settings → Appearance → Button sounds** adds Soft click, LCD beep and Twin
chime, plus Off, preview and a separate volume control. Feedback plays locally
on the device showing the WebUI; preference changes persist on the board.

Follow `docs/setup.md` in the repository for the complete base + App Lab
installation. Build/import the default Python-only ZIP, Run once to prepare
its runtime, then link its imported directory on the UNO Q:

```sh
python3 ~/unoq-car-computer/scripts/configure-vehicle-app.py APP_DIR --autostart
```

Tap LIVI’s camera icon to open it. Return to LIVI also works from native
recovery controls if the backend fails. Settings includes OBD pairing, audio,
Modulino mounting/calibration, appearance and race setup; hardware operations stay behind
the host’s private socket.

The default package does not flash the MCU. The optional `--with-mcu` ZIP
includes the Movement sketch and replaces firmware on Run. Use Python only
for this project’s boot setup, with Movement flashed separately.

Update an existing prepared Python-only import with
`scripts/update-vehicle-app.py APP_DIR`. It preserves `data/` (recordings,
mounting and theme); never include that directory in a shared app package.
`docs/vehicle-console.md` documents device setup, firmware and extension contracts.
See `docs/race-monitor.md` for timing limits and why there are no phone GPS controls.
