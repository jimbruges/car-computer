# Drive report: 6 December 2026

The user reports RadioSat pairing without a working connection, occasional
incomplete boots, slow startup, a Pixel wired-AA reconnect loop, blocked OBD
code clearing and a G meter held near 1 g. Wi-Fi projection remained usable
but sluggish; audio otherwise worked. This replaces the earlier assumption
that successful Sony bench tests established readiness for the car.

## Evidence and changes

| Issue | Evidence | Change / remaining verification |
| --- | --- | --- |
| RadioSat | Cached device is paired, bonded, trusted and not blocked. It offers A2DP Sink, AVRCP, HFP and Serial Port. | Receiver recovery incorrectly excluded devices with Serial Port, so RadioSat missed the receiver-link reset used successfully with Sony. Audio receivers now receive that bounded recovery even with Serial Port. Actual RadioSat connection still requires a car test. |
| OBD / projection Bluetooth conflict | Drive logs repeatedly show LIVI paging the ELM327 and dropping its connected link because no projection session follows. The native registry treats named devices of unknown projection protocol as phone candidates. | The telemetry monitor filters known nonphone serial adapters and audio receivers out of the helper's transient reconnect list. Recognized projection phones, wireless settings, active/secondary sessions and physically cabled phone identities are preserved. This removes a software source of OBD interruptions; actual concurrent OBD/RadioSat use still needs a car test. |
| Startup audio | Both retained full boots lacked a soundcard until the recovery service restarted ADSP. The service took about 63 seconds; the card appeared about two seconds after recovery. Current total startup is 83.038 seconds; the display service starts at about 16 seconds after kernel start. | Reduce the normal-probe grace period from 60 to 15 seconds, retaining the healthy-card check and one ADSP-only recovery. This should save about 45 seconds when recovery is needed; boot timing and audio after a cold start remain to be measured. It does not establish the cause of every incomplete boot. |
| Wired AA | Retained LIVI logs show a working USB session followed by broken-pipe closure, repeated `phone unplugged` events and reset failures with errno 19. Some replacement sessions received zero frames. USB remains in host role. The phone's runtime-power control is already `on`. | Device loss is confirmed. Cable/PD power, phone state and host-controller behavior remain possible causes; the retained kernel journal does not cover the first drive failure. No codec, USB-role or autosuspend change is claimed to solve it. |
| Clear codes | The gate used five-second background speed/RPM ages and 15-second MAP/load ages, while extended polling rotates background PIDs and diagnostics can take longer. This can block a stopped-engine request. | Dialog preparation now queues fresh reads through the sole ELM owner and interrupts background PID rotation. One-use confirmation, current-connection scan, explicit held-RPM confirmation, fresh execution checks and real Mode 04 acknowledgement remain required. No real ECU clear is issued as a test. |
| ECU voltage | Actual saved support mask omits PID 0142; its profile is `supported=false`, with no observation. | Do not describe ECU voltage as working. Advertised but unobserved fields also stay out of automatic/available instruments. Manual choices remain possible and explicitly blank. |
| G meter | Calibration was only in memory and cleared on MCU boot changes. UI and editable readings fell back to raw acceleration including gravity. Current stationary calibration gives relative readings near zero. | Save validated stationary offsets and mounting across restarts. Axes changes clear calibration. Every G renderer uses calibrated relative acceleration; without calibration it displays a prompt and blank readings. Ordinary changes in tilt still affect a stationary-offset measurement. |

## Bluetooth failure evidence

The earlier RadioSat capture only starts after successful music playback, so
it cannot diagnose a receiver that never connects. Audio connect/pair attempts
now retain the latest eight results, exact error, duration, cached service
roles and selected output in:

`~/.local/state/unoq-car-computer/bluetooth-audio/connection-attempts.json`

This private file contains receiver identity and negotiation evidence, never
pairing PINs, audio or projection configuration. It complements the existing
playback capture. No global codec or Bluetooth profile setting is changed.

The reconnect filter uses the pinned helper's `/tmp/cp-bt.sock` command
interface. It reapplies the filtered list while known hardware appears in the
native projection list, since the core can refresh that list on device events.
It neither forgets devices nor edits LIVI's registry or wireless configuration.
Saved USB identities are matched against sysfs so a cabled phone is excluded
even before its projection session becomes active. Unknown policy or failed
identity verification leaves the existing reconnect policy alone. This is an
app-side workaround for the pinned core; it depends on the telemetry service
and remains subject to the short interval between native updates and filtering.

## Wired evidence and performance

`scripts/probe-wired-projection.py` now includes bounded tails from the current
log and four rotated logs. It reports fixed counts for USB session closures,
phone-unplugged closures, broken pipes, reset failures and device-loss errors,
without exporting native log text or phone identities. USB device runtime-power
control/status are also reported. Counts can overlap, and accessory-mode
re-enumeration or a reset during teardown does not alone establish a fault.
After a recurrence, save a private report without overwriting an earlier one:

```sh
python3 ~/unoq-car-computer/scripts/probe-wired-projection.py \
  --output /tmp/unoq-usb-drive-report.json
```

The user's earlier USB comparison reported smoother Maps and clean music.
During this drive the Wi-Fi fallback worked but felt sluggish. Those are user
observations; this drive did not produce a controlled, measured USB-versus-Wi-Fi
FPS comparison. Neither observation proves the cause of the USB reconnect loop.

## Validation

Regression tests cover restart persistence and invalid calibration, advertised
voltage without replies, fresh clear preparation with stale background data,
connection changes during preparation, unavailable/moving/running fresh replies,
RadioSat's combined audio/serial services and bounded private failure history.
Live RadioSat testing is unavailable on the bench. Physical USB reliability,
OBD clearing and the corrected G display still require the next car test.

## Installed and checked on the bench

The app and host fixes are deployed to the UNO Q, with code and app-data backups
retained. The shorter audio-recovery unit is installed and systemd reports
`--wait 15` and a 45-second startup timeout. No cold boot has yet measured its
benefit or resolved the intermittent incomplete-boot report.

After the app update/restart, its saved calibration remains intact; the actual
stationary relative readings were approximately -0.007, +0.007 and -0.005 g.
The live ECU-voltage catalog entry is unavailable, unsupported and unobserved.
The reconnect filter received a successful acknowledgement from the actual
helper using an in-memory view of cached hardware; the active USB projection
session stayed active. The test does not establish RadioSat connectivity or
long-drive USB stability. No real ECU code clearing was performed.

The complete local suite ran 287 tests (286 passed, one optional test skipped).
The installed board suite ran 280 (279 passed, one optional test skipped).
UI JavaScript syntax checks also passed.
