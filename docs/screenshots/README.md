# Screenshot sources

[Project overview](../../README.md)

`aa.png`, `settings.png` and `telemetry.png` are UI examples from **LIVI 10.6.0**, commit `60e2d6572e775d81e6529cbef2a08e85c17b4ce3`. They are not screenshots of the connected UNO Q. The dashboard contains upstream sample values, including gear/navigation features that this project's generic OBD bridge does not supply.

`vehicle-console-*.png` are **actual Vehicle Console WebKit captures from the connected UNO Q on December 3, 2026**. The settings captures show the real pairing/output/sensor controls, with OBD and car Bluetooth audio pairing still pending. The motion pages show real Modulino readings at rest after calibration; the vehicle/diagnostics pages show unavailable car data because the ELM327 was not connected. They capture this independent app's web view, not LIVI's full compositor. No simulated car data, phone notifications, credentials or location are included.

`vehicle-console-vehicle.png` and `vehicle-console-settings-vehicle.png` were
refreshed on **December 4, 2026**. They show the five actual fields recovered
from the retained car log, their capability status and automatic/custom layout
controls. The car was disconnected during capture, so live values are blank.
These are real app captures; no historical reading is presented as live data.

`vehicle-console-vehicle.png` and `vehicle-console-race-performance.png` were
refreshed again on **December 5, 2026** for supported-value paging and expanded
performance readings. The saved Twingo profile has 19 data PIDs, 28 advertised
components and 27 previously populated readings; the car is disconnected, so
current vehicle/timing values are blank. The Performance capture preserves the
user's Forward G override, alongside 0–60 mph, ¼ mile, trip average/top speed and
peak G. G figures are real stationary/mounted sensor readings, labelled raw when
calibration is absent. Earlier settings captures reflect their capture-time
capability catalog.

`vehicle-console-rs-monitor.png`, `vehicle-console-race-motion.png`,
`vehicle-console-race-performance.png` and `vehicle-console-race-laps.png`
show the current fixed-screen navigation and original orange-on-black theme.
G values come from the real calibrated Modulino; performance speed/times are
unavailable without car data. The refreshed Appearance capture includes all
eight presets.

The Vehicle, Instruments and G-forces captures were refreshed for the shared
trip summaries and header Reset trip control. G averages/peaks reflect actual
stationary Modulino samples; vehicle trip summaries remain unavailable until
car data is present. The running elapsed time is a session clock, not driving
time or ignition status.

`vehicle-console-settings-sounds.png` shows the three sound choices, Off,
volume and preview controls on the actual UNO Q after the audio DSP recovery
restored Lineout/Headphones.

The seven `vehicle-console-theme-*.png` files show the earlier navigation at
1280×800. `vehicle-console-themes.png` combines scaled copies of those captures
with captions; the app content is unchanged. The Appearance screenshot shows
the same picker available from the header’s Theme button. Temporary capture
themes do not replace the board’s saved preference.

`vehicle-console-recordings.png` and `vehicle-console-navigation.png` are actual
native WebKit captures from **December 5, 2026**, showing Recordings under
Diagnostics and the replacement Navigation bottom tab. The phone and car were
absent: the Navigation image shows the disconnected placeholder and blank
readings, rather than a fabricated map. The transparent aperture validation
capture is kept separately as a test artifact, not presented as a phone picture.
Earlier screenshots retain their capture-time navigation layout.

`vehicle-console-reading-picker.png` and `vehicle-console-settings-vehicle.png`
were refreshed on **December 5, 2026** for the expanded standard OBD catalog.
The picker includes Available/All readings and a permanent Original choice;
Settings shows the five retained successful car readings and the native
capability export. The car is disconnected and the other candidates are marked
not observed. No fabricated ECU readings are shown.

The separate [orange LCD concept images](../themes.md#earlier-design-study) are original generated designs, not upstream screenshots or captures of the installed UI.

| Local image | Original upstream image |
| --- | --- |
| [aa.png](aa.png) | [docs/media/aa.png](https://github.com/f-io/LIVI/blob/60e2d6572e775d81e6529cbef2a08e85c17b4ce3/docs/media/aa.png) |
| [settings.png](settings.png) | [docs/media/settings.png](https://github.com/f-io/LIVI/blob/60e2d6572e775d81e6529cbef2a08e85c17b4ce3/docs/media/settings.png) |
| [telemetry.png](telemetry.png) | [docs/media/telemetry.png](https://github.com/f-io/LIVI/blob/60e2d6572e775d81e6529cbef2a08e85c17b4ce3/docs/media/telemetry.png) |

Images were resized proportionally to 1280×768 and saved as optimized PNGs for the README. Their UI content is unchanged.

**Based on LIVI by Lasse Heitgres (https://github.com/f-io/LIVI).** Copyright © 2025–2026 Lasse Heitgres. The upstream [LICENSE](LICENSE) and [NOTICE](NOTICE) are retained alongside the images.

## Capturing this board

On December 2, 2026 the pinned LIVI compositor had no standard screenshot-capture protocol exposed in its source. The readable `/dev/fb0` buffer contained a single colour and did not represent the active DRM kiosk. No blank framebuffer image is presented as a hardware screenshot.

Future hardware photos or captures should identify the board/version and distinguish live vehicle data from demonstrations. Review images for phone notifications, location, credentials and other personal details before committing them.

In `vehicle-console-settings-obd.png` and `vehicle-console-settings-audio.png` the
real Bluetooth addresses of the adapter and receiver were replaced with the
placeholder `AA:BB:CC:DD:EE:FF` before publishing.
