# Twingo II Renaultsport 133 · OBD readings

[Device setup](vehicle-console.md#device-settings) · [Install/update](setup.md) · [Timing limits](race-monitor.md)

The target car is the Mk2 Twingo RS 133 1.6. Support is determined by its ECU's
responses, not a model-name preset. Saved car tests inspected on December 5,
2026 contain **19 data PIDs, 28 supported components and 27 populated readings**:
`01 03 04 05 06 07 0B 0C 0D 0E 0F 11 13 14 15 1C 21 30 31`.
The `20` support-page marker is excluded from the data-PID count.

Verified readings include speed/RPM, load, coolant/intake temperatures, MAP,
throttle, advance, bank-one fuel trims, fuel-system status, two narrowband
oxygen voltages/trims, MIL/code count/readiness masks, sensor mask, OBD standard
and MIL/clear counters. Fuel-system 2 is advertised but has no valid value.
MAF, oil temperature, fuel level, battery voltage and engine run time were not
advertised. Warm-ups `255` and distance since clear `65535` are saturated,
not exact fault ages.

Stationary ignition-only captures held exactly 206 or 244 RPM, MAP 102–103 kPa
and load 100%. The decoder is correct (`410C03D0` means 244 RPM); the value is
retained. Diagnostics has a guarded physical engine-off confirmation for this
pattern. The saved scan contained P0325, with MIL off and permanent-code service
unavailable. Standard OBD does not date the fault. These observations describe
this tested ECU, not every Twingo RS revision.

The old collector decoded eight Mode 01 PIDs. The new collector decodes **97
PIDs into 142 individually named values**, plus the existing future CAN gear
input. That covers every non-support-mask PID in the classic `01–5F` pages,
including status/counters, and the later torque PIDs `61–64`. Two values in one
oxygen response are retained independently. The same packaged JSON supplies
the host decoder, App Lab units/precision, display choices and graph ranges.

## What can be shown

| Group | Implemented candidates, when advertised/responding |
| --- | --- |
| Driving | Speed, RPM, calculated/absolute engine load, ignition advance |
| Intake | Manifold absolute pressure, barometric pressure, mass air flow |
| Temperatures | Coolant, intake air, ambient air, oil, catalyst temperatures |
| Fuel control | Short/long fuel trims for each bank, fuel-system loop status, commanded lambda |
| Oxygen | Narrowband voltages and associated trims; wideband lambda/voltage/current; sensor-presence masks |
| Throttle/pedal | Absolute/relative throttle, throttle B/C, accelerator D/E/F, relative pedal, commanded throttle |
| Fuel supply | Fuel level, fuel/rail pressures, fuel rate, injection timing, fuel type, ethanol percentage |
| Emissions | EGR command/error, EVAP purge/pressures, secondary oxygen trims, secondary-air status |
| Engine status | Live MIL/code count, spark/compression indicator, readiness support/incomplete masks, freeze-frame triggering DTC |
| Counters | Engine run time, warm-ups, distance/time since clear, distance/time with MIL |
| Other advertised data | ECU voltage, OBD/emissions standard, maximum scaling references, torque demand/actual/reference, torque points |

One supported PID can contain several values; its support bit does not guarantee
that every component is populated. For example, an oxygen voltage can be valid
while its trim byte is `FF` (unavailable). That voltage is kept and the trim
stays blank. Fuel-system status is decoded per system, and invalid combinations
do not become invented loop states. Conflicting ECU responses are rejected.

Fuel status/type and DTCs have readable labels; masks show hexadecimal. Numeric
readings use their correct unit and precision. Continuous quantities join the
trip averages/peaks and graphs. Status codes, masks, counters and scaling
references have no misleading trip average. Choosing them as an instrument
does not change the speed/RPM sources used by performance timing or shift cues.

Oil temperature, fuel pressure, fuel level and MAF appear only if the ECU
supplies them. Oil pressure and an actual gear value are not inferred from
unrelated standard PIDs. A model designation alone does not establish access to
ABS, airbag, body, steering or other Renault-specific ECU signals.

## Next connection to the car

1. Plug the ELM327 into the car, switch ignition on and use the saved adapter
   in **Settings → OBD adapter**. Close other apps using the adapter.
2. Wait for **Connected to the vehicle**. Discovery follows the supported-PID
   continuation bits through every advertised page, up to `01E0`. Only
   advertised current-data PIDs are polled.
3. Open **Settings → Readings → What the car provides**. It distinguishes
   supported/observed/live readings, unsupported values and invalid responses.
   The five existing instrument positions stay intact until capability
   discovery or a deliberate layout change supplies replacements.
4. Use the Vehicle/Race layout editors, **All screen readings**, or a three-second
   hold on any numeric panel. The popup's **Available** filter narrows choices;
   **All readings** keeps unobserved candidates reachable. **Original** always
   restores that panel's underlying metric.
5. Start **Vehicle → Record vehicle** for time-stamped decoded OBD/CAN samples.
   All fresh decoded values are logged, including values not currently shown.
   It continues when the window returns to LIVI. Export CSV from
   **Diagnostics → Recordings → Vehicle / OBD**.
6. Choose **Settings → Readings → Export OBD capabilities**. The downloaded
   `obd-capabilities.json` includes advertised masks, per-value observation
   evidence, supported PIDs without decoders and recent raw replies. It is
   also available at `/api/obd-capabilities.json`. Keep a capture after a warm
   engine/normal drive as well as ignition-only: some values need operating
   conditions before they respond.

Raw replies are capped at 512 characters each and 16 KiB of recent evidence per
adapter. Truncation is marked; older raw entries may be evicted. The host's
bounded SQLite history also retains snapshots. Evidence survives restart in
the saved adapter profile; it contains no Cloud credentials or phone pairing
settings. It does include the adapter address. The profile describes the last
car used with that adapter; it is not VIN identification.

## Polling and measurement limits

The Bluetooth ELM327 has one polling owner. Extended sets interleave speed/RPM
with up to three background queries; performance mode uses one background
query. Each accepted response is published before another slow request. Failed
background PIDs back off for 30 seconds (five seconds for speed/RPM), then retry.
Large sets use the existing 100 ms fast-loop pause instead of sleeping a second
after each small batch. Slow readings still have individual 15-second expiry;
polling them does not pretend that old values are fresh.

The adapter's actual response time still limits update rate and timing accuracy.
Requesting many supported sensors can make background values expire between
cycles. This expansion does not turn ELM speed sampling into GPS-based Dragy
accuracy, and it does not change the existing run-validity checks.

## Renault-specific parameters

Standard OBD support is now broadly implemented. Renault enhanced measurements
require the exact ECU identification and a matching, verified parameter
definition. DDT4All's own documentation describes matching returned ECU
identifiers against its DDT database, with legacy `2180` identification as a
fallback. It does not provide evidence that one guessed PID table applies to
every Twingo RS ECU revision.

No Renault write/coding/actuator requests or guessed `21`/`22` probes were added.
The next step for enhanced values is to identify the actual ECU and obtain an
appropriate definition. Unknown **advertised standard** PIDs are retained as
raw evidence and listed explicitly; they are not silently interpreted as
another sensor. Additional standard decoders can be added to the shared JSON;
the source, UI, trip summaries and recordings then use the new fields together.

## Decoder references and validation

The definitions were checked against the primary Python-OBD command/decoder
tables and ELMduino's PID/scaling implementation. References are pinned in
`apps/vehicle-console/python/vehicle_console/resources/obd-mode01.json`:

- Python-OBD: `a378bdd81d58c67d08050e4244173a9a7dbda73d`.
- ELMduino: `e9d6b55fd63f4afd7789d0981861e9990cdfcd8e`.
- DDT4All identification documentation: `6b6c4902049949e45a629e0118ebc2cb0b400c30`.

These are implementation references, not a Twingo support dataset. See
[validation](validation.md) for board/UI checks and remaining car acceptance
tests. No live ECU values were fabricated for this expansion.
