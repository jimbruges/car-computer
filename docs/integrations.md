# OBD, internet, location and Arduino Cloud

[Project overview](../README.md) · [Using the display](use-and-troubleshooting.md)

## Bluetooth ELM327 mini

**Current hardware status:** an ELM327 connection and diagnostic scan were
confirmed in the car. The December 5 saved evidence contains 19 data PIDs,
28 supported components and 27 populated readings. Vehicle pages expose that
supported set; the wider standard catalog also supports other cars.
[Implemented sensors and verification steps](twingo-rs-obd.md).

Before pairing, plug the adapter into the vehicle, turn ignition on, bring the UNO Q within Bluetooth range, and close any phone app using the adapter.

This implementation supports **Bluetooth Classic SPP/RFCOMM ELM327**, not every product sold under the “mini” name. If your adapter exposes BLE GATT instead, a model-specific transport is still needed. Use **Vehicle Console → Settings → OBD adapter** while parked. **Search for devices**, choose the adapter and **Pair** using its documented PIN (commonly `1234` or `0000`). **Other PIN…** opens a touch keypad. Successful pairing selects/saves the adapter and reconnects the existing telemetry owner automatically. The page shows the actual OBD connection status and provides serial-channel, reconnect and disable controls. [Device settings guide](vehicle-console.md#device-settings).

For a terminal fallback, pair with BlueZ:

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

The bridge discovers supported Mode 01 PIDs before polling. It can publish speed, RPM, coolant/intake/ambient temperature, throttle, fuel percentage, and ECU voltage to LIVI's dashboard. Availability depends on the car/ECU. No supported reading is replaced with fake data. Malformed, truncated or conflicting ECU replies are ignored. A disconnected adapter retries; readings expire individually after 15 seconds, and lost GPS fixes are cleared in LIVI. Values may remain visible until this timeout. Vehicle Console offers automatic/custom instruments, saved standard diagnostic scans, an offline code reference and a separately confirmed engine/emissions code-clear operation through this same owner. See [the diagnostics and recording controls](vehicle-console.md#diagnostics). No ECU coding or actuator control is exposed.

Vehicle Console additionally decodes load, manifold/barometric pressure, ignition
advance, fuel trims, oxygen/lambda values, pedal/throttle variants, counters and
other advertised standard data: 97 PIDs produce 142 values, plus future CAN gear.
Every numeric panel can show them. Unknown advertised PIDs keep bounded raw
evidence; **Settings → Readings → Export OBD capabilities** downloads masks and
replies. Extended polling interleaves speed/RPM with background queries and
backs off failed readings. These additional values are available to App Lab,
CSV and configured Cloud fields; stock LIVI only consumes its own supported
telemetry keys. [Full catalog and Renault-specific limits](twingo-rs-obd.md).

Latest state: `~/.local/state/unoq-car-computer/latest.json`. SQLite history retains at most 10,000 snapshots in the same directory. `obd-profiles.json` retains advertised support and observation evidence; `diagnostics.json` retains the last scan. These survive Cloud outages. Exportable user-controlled OBD/CAN sessions are in the app's `data/vehicle.sqlite`; start them with **Record vehicle**. Logging is not ignition-aware.

## Internet and location

Projection does not automatically give Linux a route for its own traffic. On December 3, 2026, **Bluetooth PAN tethering from the Pixel 7a worked alongside the projection Wi-Fi AP**: the board obtained DHCP/default route, DNS resolved and an HTTPS request reached Arduino's API. The first attempts were closed by the phone immediately after negotiation; toggling Bluetooth tethering off and on resolved that. Reconnection is enabled for the paired phone. Long-term projection/OBD/audio concurrency still needs testing.

Enable mobile data and Bluetooth tethering on the phone, then on the board:

```sh
python3 ~/unoq-car-computer/scripts/connect-phone-internet.py PHONE_BT_MAC --autoconnect
```

The helper preserves the projection AP and checks HTTPS reachability. Failed
automatic tethering attempts are limited to one per NetworkManager retry cycle;
the December 5 logs showed repeated phone-rejected attempts. Use the same
command to retry after enabling tethering. This limits connection churn but
has not been shown to fix projection stutter. Cloud credentials and a location
source are still needed. With no working uplink, Cloud stays offline and local
history continues. [Vehicle Console data notes](vehicle-console.md#data-updates-and-validation).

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

Additional decoded IDs such as `mapKpa`, `timingAdvanceDeg`, `stftB1Pct`,
`ltftB1Pct`, `o2B1S1V`, `pedalDPct` and `oilC` can be added to `cloud_fields`
with matching numeric properties. This does not create Cloud resources or
upload unsupported/stale values. The packaged catalog defines the complete IDs.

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
