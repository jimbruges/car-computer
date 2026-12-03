# UNO Q vehicle sensor sketch

`vehicle-sensors.ino` samples Modulino Movement on the MCU and provides
`vehicle.motion_batch` through Arduino RouterBridge. Each bounded JSON batch
retains boot ID, sample sequence, MCU millisecond timestamp, raw acceleration
in g, raw gyro in degrees/s, sensor availability and ring overflow count.

The producer is separate from the App Lab UI. Use `scripts/package-vehicle-app.py
--with-mcu` to include this sketch in an App Lab import, or build offline with
`scripts/build-vehicle-mcu.py` and checksum-locked library archives. The pinned
profile is arduino:zephyr 1.1.0, RouterBridge 0.4.4 and Modulino 0.10.0.

Running the MCU package or `scripts/flash-vehicle-mcu.py --flash` replaces the
current MCU sketch. The board-local flash helper uses the installed core's
exact recipe and preserves a full MCU flash backup in ignored artifacts.

The app performs mounting-axis mapping, stationary calibration, freshness and
recording. The MCU continues sampling while Python is stopped; the 128-sample
ring drops oldest samples when full. RPC drains at most 32 at a time.

There is no CAN transmission/driver here. A future CAN node can add
`vehicle.can_signals` with decoded names/units, as documented in
`docs/vehicle-console.md`. Keep future hardware acquisition separate from
protocol serialization and keep ECU control outside this recorder.
