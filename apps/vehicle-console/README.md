# Vehicle Console · Arduino App Lab

Vehicle readings, standard OBD diagnostics, Modulino Movement recording,
Bluetooth/audio setup and seven local themes alongside unmodified LIVI.
The WebUI runs in Python; Movement sampling runs on the MCU via RouterBridge.

Follow `docs/setup.md` in the repository for the complete base + App Lab
installation. Build/import the default Python-only ZIP, Run once to prepare
its runtime, then link its imported directory on the UNO Q:

```sh
python3 ~/unoq-car-computer/scripts/configure-vehicle-app.py APP_DIR --autostart
```

Tap LIVI’s camera icon to open it. Return to LIVI also works from native
recovery controls if the backend fails. Settings includes OBD pairing, audio,
Modulino mounting/calibration and appearance; hardware operations stay behind
the host’s private socket.

The default package does not flash the MCU. The optional `--with-mcu` ZIP
includes the Movement sketch and replaces firmware on Run. Use Python only
for this project’s boot setup, with Movement flashed separately.

Update an existing prepared Python-only import with
`scripts/update-vehicle-app.py APP_DIR`. It preserves `data/` (recordings,
mounting and theme); never include that directory in a shared app package.
`docs/vehicle-console.md` documents device setup, firmware and extension contracts.
