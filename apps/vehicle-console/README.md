# UNO Q Vehicle Console

An independent Arduino App Lab app with an amber vehicle dashboard, standard
OBD fault-code/readiness views, device pairing/audio settings and Modulino Movement recording. WebUI runs on
Linux; an Arduino sketch samples the Movement module and sends timestamped
batches through RouterBridge. Missing sensors show unavailable values.

Import a ZIP made with `scripts/package-vehicle-app.py`, then Run in App Lab.
The default ZIP contains Python only. Add `--with-mcu` to include the pinned
Movement sketch; running that package replaces the current MCU sketch.

Connect the imported app to the existing telemetry service using
`scripts/configure-vehicle-app.py APP_PATH` on the board. The host owns the
ELM327 connection; the app requests diagnostic scans through a local socket.
No second Bluetooth serial connection is opened.

Configure with `--autostart` to open the app from LIVI's existing native
reverse-camera button. The independent launcher uses LIVI's published
UI page; no floating button or LIVI fork is required. Return to LIVI closes
the console window and selects projection. Use `--no-native-launcher` to
retain the stock camera destination.

You can also open port 7000 through App Lab's WebUI or use
`scripts/open-vehicle-console.py` for the local GTK/WebKit window.

The repository's `docs/vehicle-console.md` describes setup, firmware, data
contracts, extension points and validation. `data/` contains local settings
and recordings and must not be included when sharing an app.

Settings groups OBD search/PIN pairing, wired/Bluetooth audio outputs and
Modulino mounting/calibration. Host BlueZ/audio operations use the private
socket; the app needs no system Bluetooth access. Native HTTP preflight and
recovery controls keep Return to LIVI usable during a backend outage.
