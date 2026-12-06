# Validation on December 2, 2026

- Fifteen telemetry tests passed on the Mac and the actual UNO Q, including the loopback HTTP integration test.
- An additional test using the pinned official Arduino Cloud SDK passed on the Mac without starting a network client. It confirms registration, typed property updates, Location lat/lon and scheduled task registration.
- Python syntax and Bash/sh syntax checks passed.
- The deployed ARM64 LIVI AppImage SHA-256 matches the pinned release digest.
- `LIVI.AppImage telemetry help` executes successfully on the actual UNO Q.
- A one-cycle telemetry bridge run on the board creates its local latest snapshot/history. LIVI's endpoint correctly reports connection refused while the GUI/core is not running; no live OBD data or location was fabricated.
- The DSI panel and Goodix touchscreen are detected; raw axis ranges were read without recording touch events.
- Installation completed and the board rebooted. The direct display and telemetry services are running; LIVI's compositor and UI attach to DSI-1 in landscape.
- The first rendered kiosk was corrupted. Kernel logs rejected framebuffer modifier `0x0500000000000003` for AR24/XR24, and the compositor logged a legacy framebuffer fallback. After restarting with Freedreno `noubwc,notile`, the user confirmed the picture and aligned touch. No further framebuffer errors appeared during the wireless Android Auto session.
- The installed display service was corrected to remove an `ExecStopPost` console start that canceled automatic recovery. The board-only updater installed/validated the unit and restarted it successfully.
- After reboot, ALSA enumerates `Arduino-Imola-HPH-LOUT`; PipeWire provides headphone/lineout sinks and a headset microphone source. Sound through the jacks has not been tested.
- A Pixel 7a paired and established wireless Android Auto via the 2.4 GHz AP (channel 6); configured 5 GHz channel 36 was rejected. Logs show the TLS session, first video frame and `v4l2h265dec` hardware decoding to NV12 DMA buffers at 1280×720. The user confirms phone connection and, after the audio format fix, music through the display speakers.
- Official Waveshare documentation confirms two built-in speakers and the LineOut speaker connection. LIVI's existing Audio Output selector exposes headphone/lineout routes; no new projection UI is required for optional speaker output.
- Controlled S16_LE ALSA PCM 0 playback was audible; PipeWire's default S24_LE playback through the same PCM was silent. Both PipeWire playback nodes were then constrained to S16LE/48 kHz, and actual `/proc/asound/.../hw_params` confirmed S16_LE. The user heard tones through both routes and Android Auto music through the display speakers. The user later selected System default, which resolved to the headphone PCM. A fresh WirePlumber restart followed by a continuous LineOut tone was audible without resetting codec controls. The format override is installed in the user's persistent configuration and included in deployment/installation; the experimental codec-reset service is removed.
- The existing board tests passed again: fifteen telemetry tests, with the optional Cloud SDK integration test skipped because that SDK is not installed on the board. Local Python/Bash syntax checks passed. The Mac sandbox blocked the loopback HTTP test; that test passed on the board.
- Animation tuning: the Wi-Fi link showed approximately −46 to −48 dBm, 72.2 Mbit/s and no reported retries. An eight-second CPU sample showed about 5% of one core for LIVI output and 3.4% for the compositor; memory/swap pressure was absent. User found full-resolution 60 fps worse and reduced-resolution 30 fps similarly jerky with poor image quality. Hardware decoding at the reduced 800×480 tier was confirmed. Restored the 1280×800 canvas / 1280×720 stream at 30 fps. No smoothness improvement is claimed from these trials; sustained frame pacing remains to be investigated.
- Auxiliary-stream trial: `dashboard.main=true` causes LIVI to advertise the Android Auto instrument-cluster stream despite the single physical display. Initial settings were 1280×720/60 fps, and earlier logs showed both main and cluster video feeds. Reduced the auxiliary configuration to 800×480/30 fps; new-session logs confirm that tier while the main decoder remains 1280×720. Main image quality is restored, and the native OBD dashboard remains enabled. User assessment of this auxiliary trial is pending. The CLI includes explicit trial/rollback options; installer defaults are unchanged.
- The temporary GPU-clock trial did not execute because the board sudo session had expired. No GPU policy was changed. Read-only sampling showed the GPU reaching 844.8 MHz during activity with a changing minimum constraint; no fixed-clock performance benefit is asserted.
- Native theme: nine focused appearance/IPC tests passed on the Mac. Both dark amber and orange-backlight presets persisted on the UNO Q; restore matched the exact original appearance in live state and on disk. Every non-appearance configuration value was unchanged. Reapplied dark amber and retained the original baseline. The complete board suite passed twenty-four tests, skipping the optional Cloud SDK test. The host's loopback HTTP test remained blocked by its sandbox; the same test passed on the board. The original LCD preview's mode/page/keyboard handlers passed JavaScript checks, and all fifty-five local documentation links/anchors resolved. The separate dot-matrix LCD preview is a design concept, not an installed skin or hardware screenshot.

## Vehicle Console and internet: December 3, 2026

- Independent Arduino App Lab Python app imported and running with the WebUI brick. WebUI declares port 7000; the app's own port list stays empty to avoid duplicate publication.
- MCU sketch compiled against arduino:zephyr 1.1.0 and checksum-locked libraries: 98,088 bytes program storage and 44,020 bytes static RAM. A full 2 MB MCU flash backup was preserved before flashing via the installed platform's exact recipe. The older board flash helper uses another sketch offset and was not used.
- Real Modulino Movement samples arrive through `vehicle.motion_batch`. The app reports around 89–92 Hz from MCU timestamps at the library's default 100 kHz I²C bus. Stationary calibration accepted 181 samples. A five-second recording exported 443 real samples, with matching MCU timestamps and no observed sequence gaps during that test. The MCU's cumulative overflow counter includes samples accumulated during app stops/restarts; zero lifetime overflow is not claimed.
- Actual WebKit runtime checks passed all four page controls, both themes, recording-control enablement and live backend state. A real session's CSV downloaded through the native window to `~/Downloads/VehicleConsole/`. Return to LIVI sent the projection action and closed the native app window. WebKit snapshots are included and labelled as app captures, with real stationary sensor data and absent car readings.
- Pixel Bluetooth tethering was accepted then immediately closed by the phone on initial attempts. A short, temporary Bluetooth trace identified the phone's L2CAP disconnection. Toggling phone tethering resolved it: NetworkManager obtained a default route on `bnep0` alongside the LIVI Wi-Fi AP; DNS and TLS/HTTPS reached Arduino's API. HTTP 404 from the API root proves reachability, not authenticated Cloud delivery. The phone profile's auto-connect is enabled.
- The user startup service recognises an app already started in App Lab, waits for WebUI readiness and restarted successfully; user lingering is enabled. Startup configuration and service restart are checked separately from a physical power-cycle. The final app reports fresh motion data with no malformed batches; LIVI's display service remains active.
- The complete board suite passed 43 tests; the optional Cloud SDK test was skipped (44 total). New contracts cover source expiry/priority, delayed CAN polling, diagnostics parsing/ownership, stationary calibration, MCU timestamps/rollover and bounded recording/export. Local Python syntax and documentation links also passed.

Pending: power-cycle reconnect and sustained projection/app tests; 5 GHz AP operation; jack playback, microphone capture, navigation/call audio, car A2DP and Bluetooth concurrency; ignition-on ELM327 queries; a location producer; real Arduino Cloud delivery; CAN hardware/signal map; positioning-based performance timing. CarPlay is disabled because the user ruled out the MFi authentication hardware LIVI requires.

## Device settings and endpoint recovery · December 3, 2026

Vehicle Console now has a fifth page, **Settings**, for OBD adapters, audio
outputs and Modulino Movement. The full board suite ran 73 tests: 72 passed
and the optional Cloud SDK test was skipped. Live WebKit checks passed for
all five pages, all three settings categories, the numeric PIN keypad and
Forward/Left/Up option pickers. Axis edits survived repeated state refreshes.
A temporary virtual touchscreen routed through libinput/LIVI selected
`[2, -1, 3]` with the actual in-page buttons, saved it through the app API and
verified the resulting motion state. The original mounting was restored.

BlueZ discovery completed through the real host socket. Scoped pairing-agent
registration succeeded without requesting default-agent status; the existing
Pixel pairing was preserved. The ELM327 and an A2DP receiver were not present,
so actual OBD/car-audio pairing and concurrent projection/OBD/audio remain
pending. Live audio selection switched LIVI to its Lineout sink, and a
two-second PipeWire tone completed. This verifies software routing; the tone
was not separately confirmed by the user in this test. The previous audio
selection was restored.

The native window now checks the actual bounded `/api/state` response before
opening. Stopping the live app container after opening caused the native
recovery view to appear with an enabled Return to LIVI button. That button
closed the window through LIVI's own endpoint, independent of the app backend.
Opening a new window while the container was stopped was rejected before any
web view appeared. Starting the same container restored a healthy endpoint.
The test preserved app data and did not reflash or reboot the MCU.

Screenshots in `docs/screenshots/vehicle-console-settings-*.png` capture the
real app's final touch controls. Native dropdown popups were replaced with
in-page option pickers because they were unusable on this kiosk; mounting
choices also no longer reset during polling. Hardware pairing remains clearly
labelled as pending rather than inferred from discovery or parser tests.

## Console themes and repeatable updates · December 3, 2026

The complete UNO Q suite ran 77 tests: 76 passed and the optional Cloud SDK
test was skipped. Four new contracts cover theme validation/persistence,
preserving mounting/CAN settings, matching the offline UI catalog, and keeping
app data/runtime during a code update. Those four also passed on the Mac.

The data-preserving updater ran against the actual prepared Python-only
App Lab import. The previous Python/assets were backed up, existing settings
were unchanged by the update, and the backend/telemetry/launcher returned to
service. Neither Linux nor the MCU was reflashed or rebooted.

Actual UNO Q WebKit checks passed all seven palettes across all five pages,
all four Settings categories, the header theme dialog, numeric PIN keypad and
Forward/Left/Up pickers. Both local LCD fonts loaded. No horizontal overflow
was detected at 1280×800. Appearance uses four columns to keep all seven theme
cards visible in two rows; smaller windows use fewer columns.

A real Appearance button selection saved Arduino to `data/settings.json`.
Closing and reopening the native window retained the choice and matched the
backend state. The original theme was then selected through the same UI and
all other saved settings were verified unchanged. Theme changes do not imply
new OBD, audio or projection hardware acceptance.

The final window/capture check also left the settings file’s modification time
unchanged: an already-saved browser preference is not migrated repeatedly.
One earlier capture emitted a WebKit allocator warning during shutdown; the
final check exited successfully without that warning. Its cause is unconfirmed.

Seven theme views and Appearance were captured from the connected board.
The comparison image scales those actual captures and adds labels. No car
readings were supplied for the screenshots. Both portable App Lab ZIPs were
rebuilt and checked for the theme catalog/fonts, valid ZIP contents and
exclusion of local data/cache; only the optional variant includes MCU code.
Python syntax, whitespace and local documentation links/anchors were checked.


## Race Monitor, fixed screens and axis signs · December 3, 2026

The live Modulino delivered roughly 88–90 Hz with no malformed batches; blank
G values were caused by missing stationary calibration. The app now exposes
mapped raw acceleration with an explicit gravity label before calibration.
A fresh two-second calibration succeeded on the connected module and returned
near-zero relative G. A newly completed calibration applies immediately to
current samples. Independent axis sign inversions are accepted, while duplicate
X/Y/Z assignments remain rejected; changing mounting clears calibration.

Race Monitor combines Instruments, G forces, Performance and manual Laps.
Timestamped speed supplies interpolated 0–100 km/h / 0–60 mph crossings and
speed-integrated distance; calibrated acceleration supplies onset and peak G.
Short-distance runs omit speed targets reached after the distance finish.
Source loss, gaps, source changes and implausible jumps invalidate launches.
Shift RPM defaults off and gear is displayed only for a decoded CAN signal.
The existing ELM owner has a bounded fast-poll lease; no second connection is
opened. The car/ELM327 is still absent, so accuracy and achievable sample rate
have not been accepted on a vehicle.

Four persistent large main buttons replace the earlier page row. Main views
never scroll at 1280×800; Settings may. Diagnostics and recordings paginate.
Actual WebKit checks exercised all eight themes, all main views and Race
Monitor tabs, long lists, maximum displayed values and touch controls at least
58 pixels high. The checks verify both viewport bounds and eight-pixel panel
interior padding. This caught and corrected text crossing the Performance
progress and lap-summary borders. Fixtures are confined to browser memory and
never sent to the backend or included in screenshots.

Thirty real Race Monitor navigation/render cycles passed with live samples.
The user reported navigation working again after the update. The initial
reported crash was not independently reproduced. A deliberate termination of
the owned WebKit renderer showed native recovery with an enabled exit while
the HTTP endpoint remained healthy. One screenshot process emitted
`free(): corrupted unsorted chunks` during shutdown but exited successfully;
the allocator warning's cause remains unconfirmed. Renderer errors now reach
the launcher log and the native window can recover without the web process.

Actual Start/Mark/Stop lap buttons saved a lap and showed last/best times;
original race-history bytes were restored after this test. The updater
preserved settings/recordings and refused active timing. Neither Linux nor
MCU firmware was reflashed or rebooted. The phone GPS direction was verified
in the pinned LIVI adapters: receiver-to-phone only. No GPS status/automatic
lap controls remain in the console UI.

The original R.S. Monitor reference informed orange-red pixel text on black,
outlined bars, an inverse gear block and a dotted G plot. Touch layout is an
adaptation to this larger screen, not an exact OEM pixel reproduction.
Screenshots show the actual app and real Modulino values without car fixtures.

The final full board suite ran 95 tests: 94 passed and the optional Cloud SDK
test was skipped. Eighteen race/motion/polling contracts also passed on the Mac.
Both Python-only and optional-MCU App Lab ZIPs were rebuilt and checked for
race code, all eight themes, fonts and exclusion of data/cache. Documentation
file links, Python syntax and whitespace passed. The normal backend, telemetry
and native launcher were restored with the user's settings intact.

## Shared trip statistics · December 3, 2026

The complete UNO Q suite ran 106 tests: 105 passed and the optional Cloud SDK
test was skipped. Eleven new trip contracts also passed on the Mac. They
cover time weighting, stationary zero speed, duplicate snapshots, missing and
stale data, source changes/older fallback observations, reset boundaries,
signed versus absolute G averages, MCU clock rollover, clipped samples,
sequence gaps and calibration changes. Reset preserves an active lap and
calibration; it does not write settings or erase saved recordings.

The actual header Reset trip/confirmation buttons changed the live trip ID,
reset elapsed time, closed the dialog and resumed calibrated G collection.
Calibration and recording history were preserved. Two live state reads while
the normal window opened on Vehicle confirmed that the same session's G
sample count continued to increase independently of Race Monitor.

Actual WebKit checks passed all eight themes, Vehicle and every Race Monitor
view, diagnostics/recordings paging, the trip dialog/cancel control and header
layout. Controls remained at least 58 pixels high. Browser-only fixtures
stressed 350 km/h, 15,000 RPM, 215°C, long session clocks and ±3.99 g peaks.
The panel-padding check caught the extra legend squeezing Renault instrument
rows; relocating the legend restored a fit without scrolling or clipped text.
Fixtures were never sent to the backend or included in screenshots.

Both portable App Lab ZIPs include the shared trip processor and UI, exclude
private data/cache, and contain MCU code only in the optional variant.
Python syntax, whitespace and 72 local documentation links/anchors passed.
Vehicle statistics remain awaiting an ignition-on ELM327/car test; no live
speed, RPM or temperature acceptance is inferred from contract tests.

The final updater preserved the imported app's exact settings bytes and
recording history. Restart began a new trip as designed; stationary
recalibration succeeded and fresh real G summaries resumed at roughly 88 Hz.
Final WebKit checks also verified negative coolant bar positions and that an
offline UI clears live bar fills while retaining historical trip markers.
Vehicle, Instruments and G forces screenshots were refreshed from the actual
board, and the normal native launcher was restored. Neither Linux nor MCU
firmware was flashed or rebooted.

## Button sounds · December 3, 2026

Soft click, LCD beep and Twin chime are synthesized locally, with Off and a
separate volume/preview control in Appearance. The complete UNO Q suite ran
108 tests: 107 passed and the optional Cloud SDK test was skipped. Two new
feedback contracts also passed on the Mac, covering bounded preference
validation, restart persistence and preservation of theme, axes, CAN settings
and the active trip. The App Lab updater preserved existing app data.

Actual WebKit checks passed all eight main-screen layouts and the four sound
choices. Volume edits survived state refreshes. Selecting Twin chime through
the actual UI saved its preference; the original setting was restored. The
Web Audio context ran, all three short waveforms contained finite nonzero
samples with bounded levels, and Off/zero volume produced no playback.
Synthetic navigation checks remained silent. Native previews started
successfully; no internet audio assets or new runtime dependencies are used.

Initial physical speaker testing was blocked on this boot: `/proc/asound/cards`
reports no soundcards and PipeWire exposes only Dummy Output. Kernel logs
show deferred LPASS/codec/sound-card probes, including a missing audio clock.
This existed before the button-sound update. The settings panel reports the
missing speaker output. Board sudo required a password and root ADB was
unavailable. A temporary local Docker container subsequently provided the
user-authorized board root access, with no root on the Mac. Restarting only
the audio DSP registered Arduino-Imola-HPH-LOUT and cleared deferred probes.
PipeWire exposed Lineout and Headphones in S16LE/48 kHz. The app selected
Lineout at 40% and completed its real two-second test tone; user listening
confirmation is recorded separately from software playback success.

The recovery helper validates the UNO Q device tree and audio DSP, never
resets a registered soundcard, and starts the DSP even if an intermediate
wait fails. The installer supplies a root-owned boot service with a 60-second
normal-probe grace period. Four recovery contracts and the dummy-output
rejection contract passed on the Mac. A native WebKit key event produced one
trusted button activation and one sound. No physical power-cycle test of the
boot recovery service is claimed.

The final complete board suite ran 113 tests: 112 passed, with one optional
Cloud SDK skip. The recovery unit was installed/enabled and executed on the
live board; its healthy-card path returned successfully without resetting
the DSP. The final UI capture shows the new controls after recovery. Portable
packages, Python/Bash syntax and documentation links were checked, and the
normal native console/telemetry services were restored.
PipeWire inspection during the final native preview confirmed the WebKit
playback stream attached to the real Lineout sink, rather than Dummy Output.

### Button loudness adjustment · December 3, 2026

The user found the initial soft click inaudible and the beeps too quiet.
The updated waveforms are normalized to a 0.92 peak instead of a hidden 0.24
multiplier. Soft click now uses a 65 ms rounded tonal/noise pulse; LCD beep
lasts 100 ms with sustained amplitude, and Twin chime uses two 80 ms notes
within 190 ms. Rounded endpoints and one active source avoid clipping and
overlapping gain. The button slider remains independent of speaker volume;
its live value is also used when switching sound presets.

Actual JavaScriptCore waveform checks at 44.1/48 kHz confirmed finite samples,
0.92 peaks, zero start samples and RMS above 0.3 for all three. Relative RMS
level increased approximately 12× for Soft click, 9× for LCD beep and 5× for
Twin chime. These are waveform measurements, not perceived loudness claims.
Live UNO Q WebKit checks confirmed previews, mute, preference persistence and
one trusted button sound. PipeWire showed the browser stream at 100%, unmuted,
on the real Lineout sink. All three revised sounds were played at full button
volume for listening; the active trip ID was preserved during deployment.

After the user's reboot, the onboard soundcard registered normally and the
recovery service correctly skipped its DSP reset. Lineout retained 100% output
volume. The revised UI helper checks minimum RMS and peak bounds so a future
waveform edit cannot silently reintroduce the original low output level.

## Car capabilities, vehicle logs and diagnostics · December 4, 2026

The user confirmed an ELM327 connection and working diagnostic scan in the car.
The retained host SQLite history contains 363 connected snapshots from
08:42:18 to 08:50:40 UTC. Five fields have successful observations: speed
(0 km/h throughout the retained segment), RPM (676–1335), coolant (84–99 °C),
intake air (48–63 °C) and throttle (11.37–11.76%). Fuel level, ECU voltage and
ambient temperature have none. The old service reported five implemented
supported telemetry PIDs but did not retain the full ECU support masks or
diagnostic code values. Absence of a value is not classified as unsupported.
These records do not validate driving-speed or race-timing accuracy.

The new host migrated actual observation evidence without introducing live
values, and persists future support masks, response status and completed scans.
Vehicle now chooses automatic/custom instruments; OBD/CAN sessions have
deduplicated CSV observations, gap rows, retention/time limits and restart
markers. Diagnostics use a pinned, bundled CC0 OBDex database. Reference lookup
for P0300 completed through the real WebUI action and private host socket while
the car was disconnected. The old rebooted scan cannot be recovered; new scans
are persisted. Code-clear tests used a fake ELM only. Nothing was cleared on
the actual vehicle.

The complete board suite ran 129 tests: 128 passed, one optional Cloud SDK
test skipped. New contracts cover capability migration/support changes,
instrument validation and persistence, decoded CSV freshness/limits/recovery,
saved scans, one-use clear confirmation, parked/engine-off checks, malformed
acknowledgements and target-scoped Bluetooth media setup. Local JavaScriptCore
accepted all seven asset scripts. Live WebKit passed 91 checks across all eight
themes after correcting compact Renault instrument spacing; main screens and
paged code descriptions fit, visible touch controls meet the 58 px minimum,
layout edits survive refresh, discard restores saved choices and Return to
LIVI works. The actual five-field dashboard and settings screenshots were
refreshed without fabricated values. The updater preserved settings, recordings
and host history; no MCU firmware, display or audio DSP was reset.

The user also confirmed car Bluetooth pairing but failed media connection.
My_Radiosat advertises A2DP, and both PipeWire/BlueZ audio roles and codecs are
installed. The Bluetooth journal records service discovery I/O failure, AVDTP
connection failure (`Function not implemented`) and a busy A2DP profile. This
does not establish one definitive root cause. The app now keeps its scoped
agent active through reconnect/profile negotiation, retries a busy media
profile once, requires a real output before success, selects that output and
retries a saved offline receiver every 30 seconds. No default phone agent is
replaced. The stereo is not nearby, so successful car media playback and
concurrent projection/OBD/A2DP remain pending. Real Mode 04 clearing also needs
explicit user confirmation in the car; readiness/permanent-code behavior was
not exercised on the vehicle.

## Independent Race instruments and hold-to-edit · December 4, 2026

Vehicle and Race Monitor now save separate automatic/custom display layouts.
Race Monitor selects a main instrument and up to three bars from the same OBD/CAN
capability catalog; timing, shift and logging inputs remain independent. The
large reading-configuration button was removed. Full editors remain in
Settings → Readings, and a three-second hold opens a per-instrument replacement
popup. Existing readings swap positions, removal keeps at least one instrument,
and Cancel/current selection preserve the saved layout.

Eight focused capability/layout/recording tests passed locally. The preceding
complete board run passed 130 tests with one optional Cloud SDK skip. Local
JavaScriptCore accepted all seven asset scripts and Python syntax checks passed.
Actual UNO Q WebKit passed 121 checks across all eight themes, including custom
temperature/voltage/fuel/gear instruments, no main-screen overflow, 58 px touch
minimums, opaque popup backgrounds, cancellation, keyboard access and draft
preservation. A separate real-time integration run passed 11 checks: no popup
at 2.8 seconds, popup after 3 seconds, real API saves/swaps/removal, independent
layouts, stale-popup rejection and restoration of both original auto layouts.

Visual review found and corrected the orange theme's transparent modal surface.
One screenshot teardown emitted `free(): corrupted unsorted chunks` from a
native child despite successful checks and parent exit. A subsequent complete
reading-edit run and 30 live navigation/render cycles both passed with clean
exit; the restored launcher reported its window open and no error. This does
not establish the cause of that one native teardown warning.

Screenshots and both App Lab packages were refreshed with real stationary
Movement data and blank disconnected car readings. The updater preserved
settings, recordings and host history. No MCU firmware was changed.

## Bluetooth release controls and Humdrum audio review · December 4, 2026

Reviewed jimbruges/humdrum at `f767831`, including the measured audio handoff and
the `38a744f`, `1d3bcd3` and `a996e96` fixes. This UNO Q already uses S16LE/48 kHz
playback. Its PipeWire data thread was ordinary TS scheduling; user@1000 had
LimitRTPRIO=0 and the CPU governor was schedutil. Applied Humdrum's real-time
limit approach through a board-only root operation: PipeWire's data loop now
shows FF priority 88, and WirePlumber/Pulse data loops FF 83. Services and wired
sinks are healthy. A short idle pw-top sample had zero errors but does not
validate music playback or prove that the reported glitches are gone.

The base installer now includes the limits. The standalone updater supports
live application without a user-manager restart/reboot. Added headless BlueZ
seat-monitoring override and disabled HFP/HSP backend fallback while keeping
LIVI's two existing A2DP roles. Did not copy Humdrum's custom agent, incoming
audio/DSP graph, receiver-only role, forced quantum or Classic-only controller
settings. Those do not match the projection plus car-audio architecture.

The running kernel is still `7.0.0-g122c2c22d838`; Arduino apt metadata offers
`linux-image-7.0.14-arduino1+` at `7.0.14-gf2e5cd16ede5-1`. Humdrum reports the
GENI RX-DMA fix in that series. No kernel installation or reboot was performed;
Waveshare/device-tree compatibility and a future boot need separate validation.
The current journal had recurring unsupported LE-advertising opcode 0x2039,
but no observed RX-DMA-stall or controller-crash signature in the reviewed boot
window. A separate upstream controller-recovery report remains open.

Settings now supplies Disconnect and confirmed Forget for OBD and A2DP devices.
Disconnect persists the reconnect pause; selected car audio moves to a live
wired sink when possible. Forget clears the pairing and matching saved target,
preserving logs, history, scans and other configuration. Phones/wrong roles are
rejected at UI and host/BlueZ boundaries; media disconnect targets only the
requested A2DP profile. OBD source changes interrupt the one polling owner,
reject stale connection status and clear live samples while keeping a paused
adapter's capability profile.

The complete board suite ran 138 tests: 137 passed, one optional Cloud SDK skip.
New tests cover persisted disconnect/reconnect, forget cleanup, failed removal,
wrong-device rejection, adapter selection, media fallback and disabled output
when no wired sink exists. Live WebKit passed 125 checks, including both device
lists and Forget cancellation. Real API OBD disconnect kept pairing and the
paused state survived a telemetry restart; reconnect restored its enabled
state. That test's first reconnect raced host-socket recovery (503); retry after
readiness succeeded. No real device was forgotten, and the car remains out of
range. Listening confirmation for Android Auto and car A2DP is pending.

## Background recording, phone guidance and startup paint · December 5, 2026

A real stationary Movement calibration and recording were exercised on the
connected UNO Q. Native Return to LIVI closed the window; the same session
`416498cd83454145b54f3ef870eef0a4` grew from 96 to 1,020 samples while closed,
then to 1,339 after reopening. The App Lab container PID/start time were
unchanged. The test session was stopped and retained. The car was absent;
vehicle logging independence was checked with a backend worker test that
records observations and advances trip statistics without any browser or
snapshot requests. Normal motion/vehicle limits remain applicable.

LIVI 10.6.0 at the pinned commit publishes an Android Auto navigation state,
including written turn instructions/distances/ETA and optional raster maneuver
images. The live board’s IPC schema was checked without saving/printing its
secret-bearing welcome. The host now forwards only a bounded navigation
allowlist over its existing App Lab socket. The final app reports LIVI available,
no selected phone session and navigation enabled. The Pixel was unavailable
for a live route test; phone delivery, updating distances while the console is
open, and navigation-app coverage remain unverified. No moving-map video or
GPS coordinates are claimed.

The full board suite ran 144 tests: 143 passed and the optional Cloud SDK test
was skipped. Six new tests cover route/session endings, text/image bounds,
credential exclusion, cache expiry, settings persistence, host loss and
background vehicle recording. Actual WebKit checks passed 129 checks across
all eight themes, including long navigation layout fixtures, large touch
controls, no main-screen scrolling, disabled directions and offline clearing.
Fixtures stayed in the browser and were not stored as vehicle or route data.

The native web view’s loading background was set before its first page load.
A capture of the actual GTK window at that stage was 1280×800 with every RGB
channel zero throughout. Normal page loading and native Return to LIVI then
completed successfully. This checks the native paint, not a video recording
of the physical screen. The user’s earlier white flash has not yet been
separately retested by them.

The Python-only App Lab update preserved existing logs/settings and the MCU
sketch. Subsequent layout fixes changed only assets and the native launcher;
they did not restart the recording backend. Both portable App Lab packages
were rebuilt. JavaScriptCore syntax and whitespace checks passed.

## Diagnostics recordings and full projection view · December 5, 2026

Recordings now lives under Diagnostics, with its Vehicle / OBD, Motion logs and
Race results selectors and paginated CSV lists. Navigation occupies the fourth
bottom button and fits the full selected phone picture beside speed, RPM and
calibrated horizontal G. It is view only; Maps must be selected in LIVI before
opening the app. Browser access and disconnected phones show placeholders.

The supported compositor-binary override launches the stock compositor through
a Python relay. The real board resumed its core/UI/output/compositor processes
and IPC protocol 11. Its LIVI AppImage SHA-256 still matched the pinned release
`f6351eab214cf928fdce4c2403730558359d9ebf0eef7a3ba72667ef465da3ee`.
Both relay control sockets and the native upstream control socket are mode 600.
No LIVI source/binary was changed. The final host/app reports the relay ready,
with no active phone video; the saved 1,339-sample Movement recording was retained.

The complete board suite ran 157 tests: 156 passed and one optional Cloud SDK
skip. New real Unix-socket tests cover forwarding initial notifications and
fragmented commands, independent placement without replacing the stock client,
aspect/rounded geometry, restoring the latest stock visibility/geometry,
lease expiry, reconnection, backpressure and avoiding reconfiguration on renewals.
Native helper tests check stop-on-exit and avoiding repeated LIVI page commands
when placement fails. Actual WebKit passed 133 checks across all eight themes,
including merged tab visibility, old Recordings entry compatibility, pagination,
main-screen fit, touch sizes and native Return to LIVI.

The dedicated native aperture check sent no commands to the real relay and
used no fake vehicle/phone samples. Its WebKit snapshot had alpha zero at all
nine interior test points and alpha 255 at the surrounding sides; the native
WebKit background was transparent and the window used an RGBA visual. The
separate disconnected Navigation screenshot is a real app capture, not a map
preview. The Pixel/car were unavailable: actual phone video rendering in the
aperture, Maps behavior and live route guidance remain acceptance tests.

The final relay was restarted on the board and the normal console launcher
restored. Existing logs/settings and Movement firmware were preserved. Both
portable App Lab ZIPs, setup/recovery documentation and the new UI screenshots
were updated. Python/JavaScript syntax and whitespace checks passed.

## Actual touchscreen holds and restorable readings · December 5, 2026

The earlier PointerEvent checks did not reproduce the physical touchscreen's
input sequence. A stationary Goodix contact passed through libinput and LIVI's
Wayland compositor delivered `touchstart`, then `touchend` and a mouse context
menu, with no initial `pointerdown`. The shared handler now starts directly on
Touch Events, prevents the native context gesture and retains mouse/Pointer
support. Short release, movement, extra touches, cancellation and leaving a
page cancel the hold. A progress line fills for three seconds.

All current numeric panels use one discovered-slot picker and saved override
API: Vehicle, Race instruments, G axes, Performance, Laps, Diagnostics and
Navigation. Future panels with stable IDs and catalog keys inherit discovery
and live rendering. Every built-in metric is in the shared catalog; the first
**Original** option always removes the override and restores the underlying
title, units and graph/summary. Settings includes the same all-screen editor.
Overrides leave base layouts, recordings, mounting and timing inputs intact.

The real Goodix/Wayland/WebKit input check passed all four hold assertions for
26 currently present readouts without changing settings. A final focused
Vehicle check also passed. Native WebKit passed 160 assertions across all eight
themes, including every catalog metric in compact panels, original restoration,
future discovery/live rendering, popup opacity, fixed-screen fit and touch
sizes. A separate 18-assertion integration check used real per-panel API saves,
verified persistence and restored the original overrides; base layouts did not
change. The complete board suite passed 160 tests with one optional Cloud SDK
skip. These input probes do not claim physical finger confirmation by the user.

The picker/settings captures, portable ZIPs and extension instructions were
refreshed. The normal native launcher was restored with existing recordings,
settings and Movement firmware preserved.

## Extended Twingo RS OBD support · December 5, 2026

The shared packaged catalog decodes 97 standard Mode 01 PIDs into 142 named
values. The host, App Lab signal registry, UI precision/units, trip summaries
and vehicle CSV use these same IDs. Tests cover formulas, multiple values per
oxygen reply, unavailable trim bytes, signed EVAP pressure, fuel status,
truncated/conflicting responses, continuation-page discovery, saved-profile
migration, per-component availability, failed-PID backoff, raw evidence bounds,
end-to-end logging and the unchanged stock LIVI telemetry contract.

The full board suite ran **173 tests: 172 passed, one optional Cloud SDK skip**.
Native WebKit passed **165 assertions across all eight themes**, including every
catalog entry in compact Navigation/G/Diagnostics panels, readable status text,
original-panel restoration, Available/All filters, fixed main-screen fit and
touch targets. The native capability-export check passed four assertions: valid
JSON, retained profile, recent raw evidence and schema. The file was downloaded
through the real display window to `~/Downloads/VehicleConsole/obd-capabilities.json`.
A separate **19-assertion** real API save/restore check confirmed persistence,
three-second holds and unchanged base layouts, then restored all original
reading overrides. Vehicle measurements were not injected into the backend.
Thirty live Race Monitor navigation/render cycles and native Return to LIVI
also passed. One API-edit run printed a native allocator message during
shutdown despite returning exit code zero; it did not recur in four subsequent
capture exits or the live navigation check. No interactive crash was reproduced.

Retained car history confirms only speed, RPM, coolant, intake air and throttle.
It has no supported-PID masks. The car was unavailable; the 142 catalog values
are implemented candidates, not a verified sensor list for this Twingo. Warm
engine discovery, actual additional readings and ELM polling rates remain car
acceptance checks. Renault enhanced measurements require the actual ECU's
identity and a verified definition; no guessed Renault probes were added.

The updated native picker/settings captures show the disconnected real board.
Both portable ZIPs include the catalog and current assets, exclude local data,
and preserve the Python-only versus MCU-sketch packaging boundary. See the
[Twingo RS guide](twingo-rs-obd.md) for the next-connection/export procedure.

## Car-test fixes and projection performance · December 5, 2026

The newly saved car evidence establishes **19 data PIDs, 28 supported
components and 27 populated readings**. The support-page marker 0120 is not
a data sensor. Fuel status 2 is advertised but had no value. The ECU supplied
no MAF, oil temperature, fuel-level, voltage or engine-run-time observations.
The [Twingo guide](twingo-rs-obd.md) records the actual mask and limits.
Vehicle now pages through every supported/observed value after the saved
first-page layout. All pages retain the three-second hold picker and Original.

Saved engine-off sessions contain constant 206/244 RPM with zero speed,
100% load and approximately atmospheric MAP; `410C03D0` decodes to 244 RPM.
The raw reading is preserved. Code clearing now permits this pattern only
after explicit physical engine-off confirmation and fresh owner-thread
queries that remain unchanged for five seconds. Moving/running/stale or
changing evidence is rejected. No actual car codes were cleared in testing.

The retained scan contains P0325. Standard diagnostic responses contain no
calendar occurrence date. The app now persists first/last *console*
observations, keeps the previous scan, reads supported Mode 02 frame-zero
freeze data and shows MIL/clear-distance/warm-up counters when supplied.
255 warm-ups and 65,535 km are marked saturated rather than interpreted as
precise ages. Freeze-frame context is associated only when its code matches.

Performance gains 0–30 mph, 0–30/50 km/h, separate 0–60 mph/0–100 km/h
crossings, 100/200/400/1,000 m and exact ⅛/¼-mile milestones. A result is
clamped to its selected finish, excluding targets crossed afterwards.
Trip/run average and top speed are offered through the shared reading catalog.
Defaults are 0–30 mph, 0–60 mph, ¼ mile, trip average/top speed and peak G;
existing readout overrides remain. The previous 400 m default migrates once.
All figures remain estimates from timestamped OBD speed, not GPS verification.

Audio labels distinguish the mono display-speaker Lineout route from the
MIC-IN/HPH stereo jack. Headphones/Bluetooth selection disables the speaker
amplifier and moves existing projection streams. Wired Line Out and the
built-in speakers share a route; selecting another software label cannot
separate that physical connection. Car receiver listening is unavailable in
this bench session.

LIVI's PCM threads previously reported real-time priority denied. Its system
service did not inherit the user manager's audio limits. `LimitRTPRIO=20`
now permits its output threads to run FIFO 10; PipeWire remains FIFO 88.
The user reported that this change alone was still choppy. Short `pw-top`
checks showed zero xruns and S16LE / 48 kHz playback.

The output relay first ran in byte-exact pass-through mode and measured
485–558 ms stereo music arrival gaps before native playback. The 500 ms
comparison later observed gaps up to 886 ms and refill/trim events. It keeps
video/control, microphone, compressed and mono audio immediate, bounds
music queues and resets them on stop/route/disconnect. A 19.9-second wired
sink capture had no digital-silence gaps after its 21 ms startup; that short
result does not establish sustained or car Bluetooth listening quality. A
later 46.8-second capture contained silence gaps up to 1,328 ms.
The relay logs packet counters only. Stock LIVI remains unchanged.

Main projection retains 1280×800, the 1280×720 Android Auto tier and
`v4l2h265dec` hardware decoding with NV12 DMABufs. The native dashboard is
disabled on every output; logs confirm **cluster not advertised**. A 5 GHz
channel-40 request was refused and fell back to channel 6; the working
2.4 GHz settings were restored. Wi-Fi power saving was already off and the
phone's signal was about −48 dBm. GPU clock policy was unchanged; the
subsequent official kernel comparison is recorded below.

The history prune query scanned the whole approximately 170 MB database
on each save. A read-only comparison took 103.5 ms for the old query and
29.1 ms for the rowid-range replacement. Fast race snapshots omit static
capabilities/settings, and HTTP avoids a second recursive serialization.
The supported CPU performance governor is now used while LIVI runs, with
the original policy saved for restoration. Kernel thermal/frequency limits
remain active; sampled temperatures were 44.8–48.6 °C. Eight-second samples
before/after the combined changes reported telemetry/app CPU use of
14.7%/7.2% and 7.2%/4.0% of one core, respectively; these are short runtime
samples, not a controlled animation benchmark.

The final board suite ran **203 tests: 202 passed, one optional Cloud SDK
test skipped**. Native WebKit passed **205 checks** across all eight themes,
including every catalog page, per-panel hold/picker restoration, large
Performance metrics, the engine-off confirmation dialog and fixed layouts.
Vehicle-capability fixtures exercised UI coverage only and never entered
the backend or recordings. Sustained audio and scrolling/animation remain unacceptable according to
the user; car A2DP, real Mode 04 clearing and real timing acceptance require
separate vehicle tests.


## Kernel and isolated projection comparisons · December 5, 2026

Installed the official Arduino `linux-image-7.0.14-arduino1+` package,
version `7.0.14-gf2e5cd16ede5-1`, after verifying its pinned SHA-256. The
previous kernel remained installed, and loader/device-tree backups were kept.
Read-only EFI variables prevented one-shot EFI settings; systemd-boot recognised
the counted entry correctly (one try). The trial boot passed connected DSI,
Goodix touch, soundcard and schema-1 WebUI checks, and the normal app launcher
was restored. The temporary guard explicitly selects/restores the retained
kernel/device trees on failure; it was disabled after the successful boot.
The backup was copied to the reusable helper's standard root-owned path.

The kernel trial still showed 733 ms music arrival gaps and 650–670 ms output
silences in a 46.8-second capture. The user reported improved resting audio,
but glitches while moving Maps and sluggish UI. A hardware `v4l2h264dec`
comparison retained 1280×720 NV12 DMA buffers and 30 fps; its 46.9-second capture
had several 660–680 ms silences, and the user reported it was still poor.
The native codec report was restored. LIVI 10.6.0 remained the deployed baseline; the later temporary release comparison is recorded below.

Temporarily stopped Vehicle Console, telemetry and the launcher, and used
stock LIVI output/compositor without either relay. CPU busy time was 6.9%
over eight seconds, with no observed memory/thermal pressure. The user still
reported sluggish map movement and audio glitches. A 41.9-second native sink
capture had no long digital-silence gaps, which does not contradict subjective
stutter or prove the phone's media content was continuous. The normal services
and relays were restored afterward; settings, recordings and MCU firmware
were preserved.

Direct Wi-Fi ping latency was 2.7–273 ms (112 ms average, 25 packets) in the
native comparison. A subsequent sample reached 298 ms. Repeated TCP quick-ack
requests and priority-marked ping packets did not establish an improvement.
NetworkManager logs showed five failed Bluetooth PAN automatic activations in
a short interval. Failed reconnect attempts are now limited to one per retry
cycle; successful pairing and internet preferences remain. Neither this change
nor the AP U-APSD/DTIM experiments is claimed as a projection fix. No AP
power-saving override was retained. Android Auto's Unrestricted battery setting
helped audio somewhat according to the user; frequent stutter still remained.

The music relay's recovery was corrected: a short underrun resumes incoming
backlog immediately instead of adding another complete prefill delay. Optional
750/1,000 ms reserves and a hardware-only H.264 comparison are available.
At that stage thirteen relay tests passed, including real Unix socket forwarding
and recovery. The subsequent reserve recovery and its tests are recorded below. A 46.8-second capture of the corrected 1,000 ms reserve had
no digital-silence gaps. This is a bounded monitor capture, not proof of sustained
car playback or a fix for animation. The user subsequently reported frequent interruptions with that reserve. The
reusable kernel helper's initial boot-entry and active recording/timer guards
passed two tests; a second full package installation was not performed on this
already-updated board.


## Shared-radio retries and reserve recovery · December 5, 2026

Timing-only capture measured 2,086 music packets over 90.8 seconds, with 89.0
seconds of PCM over a 91.0-second timestamp span. Timestamp steps of roughly
427, 469, 556 and 728 ms clustered around a failed ELM327 connection attempt.
A 1,204 ms delivery pause and direct Wi-Fi ping delays up to 711 ms occurred
in the same interval. Buffering cannot recreate samples missing upstream.

With only the telemetry worker paused, an unchanged phone session delivered
1,753 packets over 75 seconds, with no timestamp steps over 100 ms and a
maximum arrival pause of 568 ms. The worker was restored automatically. An
earlier TCP isolation trial used a socket duplicated before phone reconnect;
that stale-socket sample is invalid and is not used as evidence.

After one failed OBD attempt, automatic retries now wait during active phone
projection. Previously working adapters get one recovery attempt; manual
Reconnect and normal retries outside projection remain. Unavailable saved
audio receivers use the same projection-aware deferral after their initial
attempt. The user's selected devices, pairing and enabled preferences remain.
Twenty-five device-setting contracts passed, including manual retry behavior.

The music reserve now defaults to 1,000 ms. Recovery after an underrun requires
actual queued samples, preserving a full reserve through delivery pauses and
resuming an already-complete backlog immediately. Fifteen relay tests passed.
The reserve adds about one second of music latency; navigation/calls/video
retain immediate forwarding. Timing tracing is disabled in normal operation.

A subsequent 90-second live check contained 18 counter reports and about
85.3 seconds of additional PCM between its first/last reports, with no
underruns, refills, trims or timestamp resets. OBD retry deferral remained true
throughout, with no new failed-connection journal events; Movement remained
roughly 87–90 Hz. All normal display/telemetry/app/launcher services were active.
The user then reported more stable audio, but a painfully slow map. Sustained
car audio and map responsiveness are still acceptance work.

A temporary stock 10.5.0 comparison did not establish a release regression: its
measurement window included reconnect and the first statistics read belonged
to the previous log. Original 10.6.0 binary/helper/config were restored, and its
pinned AppImage digest matched. The user confirmed the briefly rotated screen
returned to normal. No release change is retained. A separate channel-40 trial
was refused after the driver reinstated NO-IR; working channel 6 was restored.

The kernel helper now treats missing driver files as unhealthy and restores the
loader/device trees after failed package hooks. Five contracts passed on the
UNO Q. The host's Python 3.9 cannot run tarfile's data-filter extraction; those
rollback tests are verified with the board's newer Python, without weakening
archive filtering. The kernel installation was not repeated.

The wired controller passed prepare/status on the live board, leaving USB in
device mode and ADB active. Six contracts cover independent SSH, power gating,
timer ordering, repeated preparation and failed recovery retaining its timeout
while requesting both ADB/display restart. No actual host-role switch was made.
Independent SSH, power during cable swap and real wired Android Auto remain
untested; see [projection options](projection-options.md).

The full board suite ran **216 tests: 215 passed, one optional Cloud SDK skip**.
These checks do not establish audible car playback, map responsiveness, Mode 04
code clearing or measured vehicle timing accuracy.


## Map frame timing · December 5, 2026

A temporary native GStreamer latency trace collected **811 display-sink
records over 94.5 seconds**. Median decoder-input-to-sink latency was 9.2 ms,
95th percentile 15.6 ms and maximum 62.7 ms. A focused moving-map window
measured roughly 8–11 frames/second; matching parser, decoder and sink counts
showed no decoded-queue drops in that sample. These are sink-arrival timings,
not physical display-presentation or touch-to-phone response measurements.

Six bounded Goodix swipes were sent without changing touch calibration or
orientation, then released. A second, metadata-only relay trace recorded 74
video packets over 7.8 seconds during the swipes. Receiver inter-arrival gaps
reached 687 ms and sender timestamp steps reached 889 ms. Configuration still
requested full-resolution 30 fps. This points upstream of the observed decoder
work, without distinguishing phone generation, shared-radio transport or
unreported receiver drops. It does not prove that the phone alone is at fault.

The hardware advertises HT40, but a temporary channel-6/40 MHz request remained
at 20 MHz with a 72.2 Mbit/s phone link. No wider-band benefit is claimed. The
20 MHz saved setting was restored. Both video traces had automatic cleanup;
all temporary tracing overrides were removed after measurement. Anonymous
timing evidence stayed outside Git, with no map/media payload saved.

Final checks also cover boot counting selecting the retained kernel before the
new kernel reaches its guard: the original shared device trees are restored,
the guard is disabled and one recovery reboot is requested. This path was tested
with temporary boot files; it was not induced on the working board. A real native
Race Monitor open/Return to LIVI passed after deployment. The two App Lab archives
passed ZIP/content/privacy checks; Python/shell syntax and 104 local documentation
links passed. Existing recordings and MCU firmware were retained.


## Qualcomm acceleration audit · December 6, 2026

Read-only checks of the connected board confirmed kernel
`7.0.14-arduino1+`, the active output pipeline and the compositor renderer.
The hardware decoder is `v4l2h265dec`, whose inspected device is `/dev/video8`;
the device's sysfs name is `qcom-venus-decoder`. Output logs report
1280×720 `DMA_DRM` / NV12 with `memory:DMABuf` and this pipeline:

```text
appsrc → h265parse → queue → v4l2h265dec → queue → waylandsink
```

The decoded queue holds at most two buffers and leaks downstream. The active
pipeline contains no `videoconvert`, CPU RGB conversion or explicit GL upload
stage. These observations establish hardware decoding and DMA-buffer delivery
to Wayland; they do not by themselves establish direct display-plane scanout.
The compositor reports OpenGL ES 3.1, Mesa 26.1.6, vendor `freedreno` and
renderer `FD702`, confirming GPU rendering. Its physical DSI mode is
800×1280 at 60 Hz, rotated to the landscape canvas.

LIVI uses its bundled **GStreamer 1.28.9**, rather than the board's system
**1.26.2**. Inspection using the bundle's library/plugin/scanner paths and a
separate temporary registry found hardware H.264/H.265/VP9 V4L2 decoders,
`waylandsink`, `kmssink`, `glupload` and `glcolorconvert`. No Qualcomm `qti`
or OMX decoder plugins were registered. The pinned LIVI decoder candidates
also do not include those vendor plugins. Installing a system plugin alone
would therefore not make this AppImage select it.

GPU devfreq uses `simple_ondemand`, with supported frequencies from 355.2
to 844.8 MHz. Transition counters show visits to 844.8 MHz, so the GPU is
not permanently held at its lowest frequency. This cumulative observation
is not a moving-map benchmark. No GPU policy was changed, and the earlier
fixed-clock comparison remains unperformed.

The launcher still defaults to `FD_MESA_DEBUG=noubwc,notile`, retaining GPU
rendering while disabling compressed/tiled render buffers for the previously
observed display compatibility failure. Remaining acceleration experiments
are a bounded GPU-clock comparison, verified hardware overlay/scanout usage,
and revalidation of buffer modifiers on the updated kernel. They require
actual presentation/flip timing alongside incoming video timing; the December 5
sink trace alone cannot measure physical display presentation. No runtime
settings, projection services or phone session were changed by this audit.

### External plugins and Qualcomm Codec2

An isolated check confirmed that the running AppImage's GStreamer can load
plugins from an external directory. A temporary directory held an unchanged
copy of its bundled `libgstcoreelements.so`; bundled `gst-inspect-1.0` reported
that external file as the loaded plugin. A separate registry and the temporary
directory were automatically cleaned up. This verifies plugin discovery, not
compatibility of a new Qualcomm plugin or its performance.

GStreamer checks `GST_PLUGIN_PATH_1_0` before `GST_PLUGIN_PATH`. LIVI sets the
unversioned variable to its bundled plugin directory, so a scoped output wrapper
can supply the versioned variable containing both an external plugin directory
and the original bundle directory. The mounted AppImage does not need to be
modified. Additional libraries would also need a validated library search path;
ARM64 plugin ABI and all runtime dependencies must be checked against the bundle.

The official Qualcomm `gst-plugins-imsdk` Codec2 engine links against
`codec2_vndk` and `qtic2module`, and its plugins require Qualcomm GStreamer
utility libraries. Neither corresponding runtime library was found in the
board's loader cache or the checked `/usr/lib`, `/lib` and `/opt` directories.
Its APT cache contains no `qtic2` package. The Debian package called `codec2`
is a separate audio codec and is not this Qualcomm video backend.

The pinned LIVI decoder candidate list excludes `qtic2vdec`; discovering that
plugin would not make LIVI select it. Trying this decoder requires verifying
UNO Q support for the vendor libraries/drivers, staging a compatible plugin
and its dependencies, and modifying decoder selection in a LIVI build or
experimental output backend. No compatible vendor stack or frame-rate gain
has been established. The existing V4L2 decoder already uses Qualcomm Venus.

Primary source files read for this follow-up:

```text
https://github.com/qualcomm/gst-plugins-imsdk/blob/67189ab335bc31cc13a88b08724d54cd4e852a7c/gst-plugin-codec2/CMakeLists.txt
https://github.com/qualcomm/gst-plugins-imsdk/blob/67189ab335bc31cc13a88b08724d54cd4e852a7c/gst-plugin-codec2/c2-engine/CMakeLists.txt
https://github.com/GStreamer/gstreamer/blob/main/subprojects/gstreamer/gst/gstregistry.c
```

### Wired USB trial follow-up

The Mac established SSH through LIVI's `UNO Q Car Computer` hotspot. App Lab's
disabled Wi-Fi control corresponds to NetworkManager's explicit unmanaged
configuration for `wlan0`, which LIVI uses for that hotspot.

With the UNO Q powered through the PD/OTG dongle and the phone connected to
its data port, the read-only probe reported controller role `device`, Type-C
data role `host [device]`, power role `[sink]`, and no enumerated USB devices.
The phone charged but Android Auto stayed closed. A timed activation ran both
role writes, then failed its immediate host-role readback. Automatic rollback
restored device mode, ADB and projection; SSH remained available. There is no
USB accessory negotiation to assess in that attempt.

The controller now waits up to five seconds using monotonic time for both
host activation and device restoration. A timeout reports the last controller
role. All ten focused controller tests pass, including delayed activation,
failed activation with rollback, delayed recovery, and recovery timeout that
preserves the rollback timer and still requests ADB/display restart. The fix
was downloaded to the board with a verified SHA-256 checksum, installed with
`prepare`, and activated through the user's SSH session. After reconnecting
the Mac to the hotspot, the probe again reported device mode, no enumerated
USB devices, and active ADB/display/SSH. The boot identity did not change.
The retry's journal reports `[Errno 110] Connection timed out`, rather than the
new five-second readback error. Its kernel log contains no new xHCI startup;
the first trial did briefly register and remove two xHCI root buses. The live
controller device-tree `dr_mode` is `otg`. These observations establish that
host initialization can occur, but do not establish a usable host connection
through this powered dongle. The user identified the first adapter as XMSJSIY
Amazon ASIN `B0BYMV14NT`, with PD input and a USB-A data port.

The user subsequently fitted the documented GND/VOL_DOWN JCTL jumper and fully
removed/reapplied power while retaining the first PD dongle. The board still
reported device mode. An `evtest --query` of the gpio-keys Volume Down input
returned 10 (pressed), confirming that Linux detects the fitted jumper. No
xHCI startup appeared in that boot, and the inactive wired-trial state did not
invoke a role change at boot. The ADB gadget script contains no explicit write
to the USB role control.

After changing to a different dongle and booting again, the board reports
controller role `host`, Type-C `[host] device`, and power `[sink]`. The phone
enumerates as `18d1:2d00` at 480 Mbit/s. LIVI completes USB accessory negotiation,
TLS and Android Auto protocol 6.2, service discovery and H.265/audio channel setup, then closes
the session on a five-second ping timeout with `video=0 audio=0`. The installed
helper SHA-256 matches the 10.6.0 AppImage helper. USB runtime power is `on` /
`active`, so autosuspend is not enabled for this device.

Temporary LIVI debug logging was enabled through its protocol-11 API with the
original setting saved for restoration. A reconnect reproduces the timeout;
the phone requests the advertised Wi-Fi credentials before its last sensor
subscription messages, but this ordering does not establish a wireless
handover as the cause. There are no reported USB read/write errors in the
inspected session log.

The user subsequently reported projection working after re-enabling the
phone's wireless Android Auto setting. Logs confirm `Android Auto projects
over usb`, the selected H.265 codec, and the first decoded frame. One successful
47-second session received 1,064 video and 910 audio records before a physical
unplug; the subsequent USB session also decoded video. This is an observed
setting dependency for this phone/session, not proof that wired Android Auto
generally requires the wireless toggle. The temporary H.264 comparison never
became active: no override or timer was present, and both successful sessions
used the original hardware H.265 path with 1280×720 NV12 DMA buffers.

Around the user's map-panning exercise, four consecutive five-second feed
reports contained 149, 139, 149 and 141 incoming/pushed video records with zero
reported drops (approximately 28–30 records/s). Other recent intervals were
around 12 records/s. The counter window was not explicitly synchronized to
the user's gestures, and these counts are not physical presentation timing;
they are preliminary evidence of improved video delivery compared with the
earlier 8–11 fps wireless moving-map trace. The audio counters showed no
rebuffers or underruns in the inspected active session; subjective sustained
audio quality still needs assessment.

The original debug-logging setting was restored through LIVI's API. The unused
codec comparison and temporary restricted SSH key/diagnostic helper were
removed. The ordinary authenticated SSH session remains available. The jumper
remained fitted during the successful replacement-dongle test; whether it is
necessary with that dongle is untested.

Upstream Linux DWC3 source supports the timing concern: its role-switch setter
calls `dwc3_set_mode()` and returns, while that function queues `drd_work` and
the getter reads `current_dr_role`. This is evidence for waiting after the
write, not proof that delayed switching caused this board's failure.

```text
https://github.com/torvalds/linux/blob/v7.0/drivers/usb/dwc3/drd.c
https://github.com/torvalds/linux/blob/v7.0/drivers/usb/dwc3/core.c
```

## Vehicle Console touch and speaker follow-up (6 December 2026)

The user reports smoother wired Maps and clean music. Added a persistent
display-speaker switch and route enforcement even for an offline Bluetooth
selection. On-board checks confirmed disabling speakers saves
`speakers_enabled=false` and turns `LO_RDAC` off. Restoring the previous
enabled preference turned it back on for the selected display speaker sink.
Both headphone DACs were previously on alongside the speaker DAC; the UNO Q
UCM LineOut enable sequence explicitly enables `LO_RDAC`.

Added native Navigation touch remapping in the compositor relay. Socket tests
cover split event frames, multi-touch, crop round trips, drag edge clamping,
outside starts, cancellation on lease expiry and recovery from a blocked
core. The app update passed 43 targeted tests on the board and its real
WebKit UI check. The subsequent local regression run passed 88 tests, with
the additional three bounded frame-rate restore tests checked separately.
Physical Navigation taps/pans still require restarting the display service
and checking the projected map; implementation tests alone do not establish
physical touch behaviour.

The five-minute 60 fps trial restarted wired projection successfully. Its
initial report contained 148 incoming/pushed records and three feed drops;
later inspected idle windows contained roughly 45–59 records per five seconds
with no feed drops. These unsynchronized samples do not demonstrate 60 fps
map rendering. Audio telemetry in the inspected session reported no rebuffers
or underruns. Retain the 30 fps baseline until a moving-map comparison shows
an improvement.
The user-service timer subsequently restored `projectionFps=30`; its journal
and a fresh LIVI configuration read both confirmed the rollback.

BlueZ still listed only the OBD adapter as paired during inspection. LIVI's
pairing prompts timed out without a phone-side confirmation. The pinned AA
protocol handler replies `already_paired=true` unconditionally, so its
“already paired” log message is not evidence of a BlueZ bond. Manual pairing
from the phone's Bluetooth settings and matching-code confirmation remain
to be checked; no unmatched pairing request was automatically accepted.

### Physical input correction and Pixel pairing follow-up

The user reported that Navigation touch still failed after restarting the
display. Live compositor logs showed `open-vehicle-console.py` classified as
a **dialog**; stock `ui_transparent_at` deliberately declines to claim dialog
touches. The previous relay-only mapping could not receive these contacts.
Added a WebKit touch/pointer bridge to the native window's existing worker
and private relay socket, preserving frame order and coalescing pending move
frames. Requests are tied to the active placement lease; changed/expired
geometry is rejected, and closing the view cancels held contacts. Added a
bounded Goodix tap check that observes down/up queued through this actual
path. The corrected local regression run passed 46 tests; 21 relay/worker
tests cover native input requests and stale-view rejection.

The user unplugged USB and successfully paired the Pixel. BlueZ subsequently
reported the Pixel 7a paired, bonded, trusted and connected, and LIVI resumed
USB video. The saved projection configuration remained 1280×800 at 30 fps;
the decoded video tier is 1280×720. The current original crop is left=64,
top=0, visible=1152×720; Navigation displays the full 1280×720 picture and
converts input through that original crop.

After loading the corrected relay, the initial physical Goodix tap check
passed for both down and up through WebKit and the native bridge. The user
then confirmed **taps and drags work in Vehicle Console Navigation**. The
relay subsequently counted 209 native frames, with 12 downs, 205 moves and
12 ups. The final lease was inactive, with every observed down matched by
an up. These counters establish input delivery; the user's confirmation
establishes the map reacted. Physical pinch behaviour has not been confirmed.
An additional worker-recovery test passed after adding a retry delay for a
disconnected relay (22 local relay/worker tests). The opt-in physical probe
now also exercises move events; its automated drag run was deferred because
the user had opened the Console for the successful manual test.

### Android Auto exit from the Navigation portal

The user reported that AA's exit action revealed a crop of LIVI's full UI
inside the Navigation aperture. The native helper previously checked only
session video availability, which remains true when AA yields to LIVI.
It now reads the core's main front selection with a bounded IPC timeout and,
after seeing projection, releases the placement lease and closes the native
Console when the front returns to LIVI. This exit preserves LIVI's selected
page instead of issuing another projection command. Resolution and UI zoom
are unchanged. All 24 projection relay/worker tests passed locally and on the
UNO Q, including
initial front-transition timing, exit cleanup and temporary IPC failure.
The updated IPC helper, projection worker and native launcher were deployed
with a backup of their previous versions. The already-open Console predates
the update; a live check of that window reproduced `front.main=livi` and an
active placement lease while `sessions.video=true`. That is direct evidence
of LIVI being revealed through the portal. After reopening the Console, the
user confirmed AA now hands back to LIVI correctly across the full display.

The final pre-push regression run used Homebrew Python 3.11 and completed
235 tests successfully with one skip. The Mac's default Python 3.9 run hit
two existing radio-kernel tests that require `tarfile.extractall(filter=...)`;
those tests passed with Python 3.11. All pending Python files parsed and
`git diff --check` passed. The USB/Wi-Fi comparison is summarized in
[projection options](projection-options.md#usb-versus-wi-fi-observed-performance-6-december-2026),
including the different measurement stages and the retained 30 fps baseline.

## RadioSat Bluetooth audio versus Sony bench test (6 December 2026)

The user reports unreliable/choppy music through the Renault Wind's
My_Radiosat, while a connected Sony CMT-X5CDB sounds acceptable. Live
inspection found Sony selected in LIVI and running **aptX**, S24LE/48 kHz,
with a 1024-frame PipeWire graph quantum. The current board runs
PipeWire 1.4.2, WirePlumber 0.5.8 and kernel `7.0.14-arduino1+`; the data
threads retained FF priorities 88/83. AA was connected and the controller
was in host mode. A fresh core state read identified the active AA device's
`lastTransport=usb`; the capture now records that active-device transport
without its phone ID. USB host role alone is not used as transport evidence.
My_Radiosat remained paired/trusted but disconnected/out of range.
Its cached service UUIDs include A2DP and hands-free; they do not reveal its
negotiated codec. No car codec or radio firmware version was established.

A short normal aptX `pw-top` sample reported zero errors. The inspected
LIVI music-buffer reports retained roughly 981–1024 ms of queued PCM, no
rebuffers/underruns and a historical maximum arrival gap of 711.9 ms. The
gap is cumulative; these counters do not prove uninterrupted radio playback.

The Sony was switched temporarily to the available `a2dp-sink-sbc` profile.
Standard SBC negotiated S16LE/48 kHz and produced **25 running graph samples
with zero errors**, using the same 1024-frame quantum. The original aptX
profile, volume, mute states and stream routing were restored; nine subsequent
running aptX samples also had zero errors. No listening assessment was made
while the user was away. This weakens a general SBC/board scheduling-failure
explanation but cannot exclude a RadioSat-specific codec/transport problem,
different RF conditions or additional Bluetooth connections in the car.

Added the read-only `scripts/bluetooth-audio-diagnostics.py` capture for an
actual car comparison. Eleven parser/privacy/counter/trigger tests passed
locally and on the UNO Q.
It samples only playback metadata and fixed counters; it does not record
audio or raw Bluetooth/journal payloads. No persistent codec or system-wide
Bluetooth setting was changed for this investigation.

The live diagnostic captured 30 Sony playback snapshots over 29.1 seconds.
Both the aptX sink and active LIVI stream had 30 running `pw-top` samples
with zero added/cumulative errors. The captured Bluetooth, PipeWire and
kernel event categories were zero, with no PAN network interface observed.
LIVI's music counters advanced from 13,224 to 13,929 packets and from 564.22
to 594.30 seconds of received PCM, retaining zero underruns/rebuffers. Its
cumulative maximum arrival gap was 730.0 ms; the first/last queued reserve
was 298.7/341.3 ms. The earlier 981–1024 ms queue values were from a different
sample window. These are host-side counters, not an acoustic recording or
proof of gap-free receiver playback.

Installed and enabled a one-time **user** capture service for My_Radiosat.
It waits for selected, unmuted AA playback for two checks five seconds apart,
then records 30 seconds to the private board state directory. Its unit
condition preserves an existing report and prevents another automatic run;
it survives board reboot without requiring the Mac. The service was verified
and observed running while waiting for the absent radio. It does not connect
devices or change codec/volume/routing. No automatic compatibility tweak has
been applied to the untested RadioSat.
The new wait-for-receiver option also triggered successfully against the Sony
and saved five playback snapshots with zero added graph errors. Final checks
confirmed Sony still selected with aptX, 40% volume and unmuted playback;
the RadioSat service was enabled/running and its car report did not yet exist.

The primary configuration reference and exact installed SBC/BlueZ codec
sources were inspected:

```text
https://pipewire.pages.freedesktop.org/wireplumber/daemon/configuration/bluetooth.html
https://github.com/PipeWire/pipewire/blob/1.4.2/spa/plugins/bluez5/a2dp-codec-sbc.c
https://github.com/PipeWire/pipewire/blob/1.4.2/spa/plugins/bluez5/bluez5-dbus.c
```

The configuration reference explicitly notes that SBC-XQ/hardware-volume
support varies by receiver. This is a reason to inspect the actual RadioSat
negotiation before applying a compatibility change, not proof of its cause.

## 6 December 2026 — RadioSat media controls and metadata

The user confirmed the UNO Q was selected as an **audio device** on the
RadioSat. Its cached A2DP Audio Sink and AVRCP remote-control services support
using the music-player path; changing it to a telephone is not required for
the implemented music output. Its precise Bluetooth/AVRCP versions, metadata
display support, part number and firmware remain unidentified.

On the Sony bench setup, BlueZ exposed the Pixel's remote media player with
title, artist, album, position and playback commands. The installed
`mpris-proxy.service` ran without `--export`. Inspection of BlueZ 5.82's
`mpris-proxy.c` established that its default name-owner handler excludes the
remote players it creates. The supported `--export` option registers them
back with BlueZ for receiver-side AVRCP commands and metadata.

The native Console's WebAudio sounds also created a stopped MPRIS player.
BlueZ 5.82's `avrcp.c` assigns the first registered player to a newly connected
receiver. Added the user-service export drop-in and a private D-Bus session
for the native Console, preventing its sounds from competing for car media
commands. Wayland, PipeWire and the app's Unix/HTTP interfaces retain their
existing runtime directory. The base installer includes both changes.
The stock exporter still publishes all connected phone players; this
acceptance trial is for the current single-phone setup.

The update was deployed to the UNO Q and the media proxy was enabled and
running with `--export`. After restarting, the flushed prior proxy journal
confirmed discovery of the phone player with **zero player-registration
failures**. One disconnected-reply error occurred as the old browser window
closed during the first update. A live session-bus check found title/artist
and next/previous capabilities. Calling the phone's MPRIS **Pause** changed
its BlueZ status to paused; **Play** changed it to playing. Original playback
was restored. This exercises proxy-to-phone forwarding. A direct call to the
proxy's receiver-facing system-bus object was rejected by D-Bus policy for
the unprivileged test client; no receiver-originated command was simulated.

Eighteen launcher tests passed on the UNO Q; two feedback tests and shell/
Python syntax checks passed locally. The focused `renault-lcd` native UI
check passed every reported check, including Navigation, settings and Return
to LIVI, exiting successfully. The full multi-theme stress run was cancelled
after prolonged renderer CPU use; it is not reported as passing. No renderer
from that cancelled run remained afterward.

A separate temporary native probe rendered a soft button sound, found the
browser's MPRIS player on the private bus, and confirmed it was absent from
the host bus, which contained only the phone player. It returned to LIVI and
exited successfully. The probe disabled the user-gesture requirement only in
its temporary window and warmed the WebAudio context before its checked
preview: the first cold preview had been dropped by the existing 200 ms
timing guard. No production sound setting or application preference was
changed. This is a rendering/isolation check, not a listening assessment.

Actual steering-column play/pause/next/previous and title/artist on the
RadioSat's factory display remain pending in-car tests. Standard metadata is
available through the additional BlueZ export player. The subsequent physical
Sony test below established that Sony controls LIVI's earlier player, whose
metadata is empty; export alone does not select that additional player.
No proprietary Renault display or CAN protocol has been implemented. No claim
is made that this change fixes the RadioSat's reported choppiness.

Primary sources inspected:

```text
https://github.com/bluez/bluez/blob/5.82/tools/mpris-proxy.c
https://github.com/bluez/bluez/blob/5.82/doc/org.bluez.Media.rst
https://github.com/bluez/bluez/blob/5.82/profiles/audio/avrcp.c
https://github.com/WebKit/WebKit/blob/webkitgtk-2.48.3/Source/WebCore/platform/audio/glib/MediaSessionManagerGLib.cpp
```

## 6 December 2026 — Sony resume and LIVI playback-status synchronization

The user confirmed Sony pause/next/previous worked, but pressing its button to
resume left music paused. LIVI logged repeated `remote input Pause`. At the
same time the Pixel's BlueZ MediaPlayer1 status was paused while LIVI's native
receiver-facing player still advertised Playing. The phone's exported MPRIS
player could resume playback when called directly, but that earlier proxy
check did not exercise the player selected by the physical receiver.

Inspection of the exact LIVI source pinned by this repository established:

- `start_media_player` initializes the helper player to Playing and registers
  it before the phone export. Its metadata getter returns an empty map.
- The helper accepts `playback-status playing|paused|stopped` through
  `/tmp/livi-shared.sock`, updating its MPRIS property and emitting its change.
- The pinned core has no caller of that status command. Its remote Play and
  Pause events already map to the corresponding Android Auto media commands.

After confirming the Pixel was paused, sending only the supported
`playback-status paused` command caused LIVI to advertise Paused. The next
physical Sony press produced `remote input Play`, and the user confirmed
**Music resumes**. This isolates stale receiver-facing status as the resume
fault on this bench setup.

Added `scripts/bluetooth-playback-status.py` and a persistent user service,
installed by `configure-bluetooth-media.sh` and the base installer. It selects
only the single active Android Auto phone from LIVI's device/session state,
and reads that session's now-playing status. A first version used only
BlueZ MediaPlayer1.Status, and the user's repeated physical Sony test still
failed to resume. Live AA media-action tests showed AA playing toggling
true/false correctly while the Pixel's Bluetooth status stayed playing;
Bluetooth-only Pause calls also left that status unchanged. The final
service therefore uses known AA playback status first, with the connected
phone's addressed BlueZ player only as a fallback when AA status is absent.
BlueZ signals cannot override known AA state. A quarter-second poll refreshes
AA status and selection and retries after backend/helper restarts; fallback
BlueZ status signals update the helper immediately. A lost selected
source is cleared to stopped; old-phone signals cannot update the helper.
The service sends fixed status commands only and leaves media commands,
pairings, audio routing, codecs and volume to the existing components.

Eighteen tests passed on the UNO Q, covering active-phone selection, known AA
status overriding stale AVRCP status, missing AA status with BlueZ fallback,
addressed players, another connected phone, disconnect
and signal isolation, retry after failed disconnect publication, Unix IPC
acknowledgment/rejection, duplicate suppression and helper socket replacement.
The service was installed, enabled and observed running without retry errors.
A live read selected the Pixel's active AA session with transport USB.
Supported AA Play/Pause actions verified both phone state and helper log
transitions. The first one-second polling check observed Playing in 0.95 s
and Paused in 1.05 s; polling was reduced to a quarter second to leave room
between repeated receiver button presses. A subsequent check observed Playing
in 0.28 s and Paused in 0.55 s, restoring the initial paused state afterward.
The board's clock was behind local
time, so the early live entries carry
5 December timestamps despite this local 6 December validation date.

The Sony remained selected on aptX at 40% volume, unmuted. The RadioSat capture
service remained enabled and waiting. Both Bluetooth suites passed on the
board: 29 tests in total. A 35.9-second steady-state sample measured the status
service at approximately 1.0% of one CPU core; this measures the synchronizer
process only, not the core's IPC overhead or projection frame rate.
Repeated physical pause/resume after
automatic service deployment is the final bench acceptance check. In-car
RadioSat controls, displayed track metadata and audio choppiness remain
unverified; the status synchronizer does not add metadata to LIVI's player.

Pinned primary sources inspected:

```text
https://github.com/f-io/LIVI/blob/60e2d6572e775d81e6529cbef2a08e85c17b4ce3/native/crates/livi-helper-stack/src/bt.rs
https://github.com/f-io/LIVI/blob/60e2d6572e775d81e6529cbef2a08e85c17b4ce3/native/crates/livi-helper/src/bluez.rs
https://github.com/f-io/LIVI/blob/60e2d6572e775d81e6529cbef2a08e85c17b4ce3/native/crates/livi-helper-stack/src/shared_sock.rs
https://github.com/f-io/LIVI/blob/60e2d6572e775d81e6529cbef2a08e85c17b4ce3/native/crates/livi-core/src/projection.rs
```

## 6 December 2026 — Sony timeout and receiver reconnect recovery

The user reported a Sony Bluetooth timeout followed by failed reconnects.
BlueZ still reported the Sony paired, trusted and connected, but PipeWire
offered only its audio-gateway profile and exposed a Sony input stream.
There was no Sony playback sink. Earlier WirePlumber logs recorded a playback
transport failure; later BlueZ reconnect attempts failed with
`br-connection-busy` / Device or resource busy. The precise cause of the
initial transport failure was not established.

Disconnecting only the Sony device link, then connecting its remote A2DP Sink
profile through the target-scoped agent recovered the aptX playback sink.
The pairing remained intact. The prior saved output suffix no longer matched
the new playback sink; selecting the live sink restored the LIVI route.

Updated the app connection recovery to make at most three profile attempts
for a media receiver: the existing media-profile reset first, then a reset of
only that receiver's link if busy/unavailable/timeout errors persist. Phone
and serial-adapter links are excluded from the full-link fallback. Unreachable
receivers are not reset/repeatedly retried, and no pairing is removed.

The first live route-selection action also produced an error after applying
the correct saved output. LIVI can replace its streams during that update,
invalidating the stream list used to move existing app audio. The app now
rechecks a failed stream move: a vanished stream or one already at the target
is accepted, while a still-live, unmoved stream remains an error.

Thirty-two device-settings tests passed locally and on the board, including
new coverage for bounded stale-receiver recovery, timeout recovery, exclusion
of phones/serial devices, unreachable devices, and replaced/already-routed
versus live-unmoved audio streams. The settings backend was restarted to load
the fix; LIVI and the active phone session were retained.

Two controlled Sony device-link disconnects were followed by the actual
Vehicle Console `device_pair` / Connect & use action. Both completed and
selected a live Sony playback output, in 4.07 s and 3.27 s respectively.
Final routing retained Sony aptX at 40% volume, unmuted. A listening assessment
and repeated physical resume test are separate from these reconnect checks.

A 15-snapshot read-only capture after reconnection found the Sony output and
active LIVI stream running in all 15 samples, with zero PipeWire errors and
zero counted Bluetooth/PipeWire/kernel transport or controller errors. This
short observation confirms the restored host-side path, not long-term timeout
behavior or audible receiver playback.

The subsequent physical Sony test still reported an approximately ten-second
pause delay and failed button resume. After the board reboot, a later trace
did record native LIVI Pause followed by Play, with advertised status changing
in 0.97 s and 0.33 s respectively. A supported AA command comparison likewise
changed AA state in approximately one second; the reported native PCM queue
was approximately 0.27–0.81 s during that comparison. These later observations
do not reproduce or resolve the earlier audible delay/resume failure. No
additional control-routing or buffer change was deployed from this trace.
The user left for an in-car test with USB AA playing and the persistent
RadioSat capture service verified enabled/running; its car report was still
absent. Sony physical button resume remains an open issue.
