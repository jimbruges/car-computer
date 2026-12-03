# UNO Q Vehicle Console

An independent Arduino App Lab app with an amber vehicle dashboard, standard
OBD fault-code/readiness views and Modulino Movement recording. WebUI runs on
Linux; an Arduino sketch samples the Movement module and sends timestamped
batches through RouterBridge. Missing sensors show unavailable values.

Import a ZIP made with `scripts/package-vehicle-app.py`, then Run in App Lab.
The default ZIP contains Python only. Add `--with-mcu` to include the pinned
Movement sketch; running that package replaces the current MCU sketch.

Connect the imported app to the existing telemetry service using
`scripts/configure-vehicle-app.py APP_PATH` on the board. The host owns the
ELM327 connection; the app requests diagnostic scans through a local socket.
No second Bluetooth serial connection is opened.

Open port 7000 through App Lab's WebUI, or use
`scripts/open-vehicle-console.py` to open the touch UI over LIVI. Return to
LIVI closes that window and selects projection. No LIVI fork is required.

The repository's `docs/vehicle-console.md` describes setup, firmware, data
contracts, extension points and validation. `data/` contains local settings
and recordings and must not be included when sharing an app.
