# Projection options and USB performance

[Overview](../README.md) · [Troubleshooting](use-and-troubleshooting.md) ·
[Validation](validation.md)

The current setup retains stock LIVI 10.6.0. Wireless Android Auto showed
sluggish map movement and music stutter through both wired and Bluetooth audio
outputs. The successful USB session now feels smoother and keeps music clean,
according to the user's bench test. Repeated automatic attempts to reach
absent OBD/audio devices remain deferred while projection is active because
earlier traces implicated shared-radio activity.

| Option | What it changes | What is still required |
| --- | --- | --- |
| Wired Android Auto | Uses LIVI's existing USB accessory receiver instead of the Wi-Fi media transport. Keeps the app, display and decoder. | Working powered data dongle and host mode. Bench Maps/music verified; sustained in-car assessment remains pending. |
| Targeted LIVI fork | Can instrument/repair transport, media queues and decode pacing directly. Keeps the existing receiver protocol. | ARM64 build/release pipeline, regression tests, upstream licence/NOTICE and versioned deployment. |
| Independent native receiver | Lets Vehicle Console own projection and its navigation layout. | Android Auto negotiation/TLS, USB and wireless bring-up, codec/audio pipelines, input/focus/microphone and reconnect handling. A new UI alone does not replace these. |

USB is the preferred connection for this tested setup based on the user's
Maps/music assessment and the video-delivery samples below. It retains the
same receiver and hardware decoder. The stock 10.5.0 comparison did not
establish a regression, and its temporary rotation was restored.

The 5 December wireless native frame trace measured roughly 9 ms median from
decoder input to the display sink, with 15.6 ms at the 95th percentile. Controlled
map swipes still delivered roughly 8–11 frames/second. Packet timestamps also
contained gaps during those swipes, so further work should distinguish phone
generation, transport and upstream receiver drops. Sink arrival is not a
physical screen-presentation measurement. A 2.4 GHz/40 MHz request fell back
to 20 MHz; the original channel-6 settings and disabled tracing were restored.

## USB versus Wi-Fi: observed performance (6 December 2026)

Both transports used the Pixel 7a and hardware H.265 decoding. The retained
configuration requests a 1280×800 projection canvas at 30 fps; the actual
decoded AA video is 1280×720. Navigation fits the full video into its portal.

| AA transport | Observed moving-map video delivery | Maps and music assessment |
| --- | --- | --- |
| Wi-Fi, 2.4 GHz | The 5 December controlled-swipe trace measured about 8–11 display-sink records/s. A separate receiver trace showed arrival gaps up to 687 ms. | Earlier map panning/scrolling felt sluggish; music stutter was reported through wired and Bluetooth audio outputs. |
| USB, replacement powered dongle | Four five-second feed reports near the panning exercise counted 149, 139, 149 and 141 incoming/pushed video records: about 28–30 records/s, with no reported feed drops in those windows. | The user reported Maps felt “way smoother” and music stayed clean. Inspected audio telemetry reported no rebuffers or underruns. |

These samples were taken at different times and at different pipeline stages;
the USB counter windows were not synchronized precisely to the gestures.
They support the observed improvement but are not a controlled speedup
benchmark or a measurement of physical display FPS. Other USB intervals
were around 12 records/s. LIVI explicitly logged projection over USB, so the
successful session was not inferred merely from the cable connection.

The five-minute USB 60 fps trial did not establish a further improvement;
the timer restored the saved 30 fps limit and a fresh configuration read
confirmed it. Keep the full-resolution 30 fps baseline for this setup.
The detailed traces and their limits are recorded in
[validation](validation.md#map-frame-timing--december-5-2026) and the wired
USB follow-up later in that log.

## Wired Android Auto and internet

The pinned LIVI source implements Android Open Accessory USB negotiation and
bulk-stream Android Auto. The normal ADB setup uses the UNO Q USB-C controller
in **device** mode; wired projection needs **host** mode and a phone
data cable. ADB over that cable cannot remain connected at the same time.

USB Android Auto does not provide a general internet interface to the UNO Q.
The phone can use its own mobile data for Maps without sharing that route.
Bluetooth tethering is a separate function and remains an optional Cloud route.
Do not assume USB tethering can coexist with the phone's accessory mode.

The trial keeps LIVI's existing Wi-Fi AP enabled for SSH management. It does
not require the phone to run a hotspot for USB projection. A computer can join
the board AP independently and use SSH at `10.10.0.1`. That separate connection
must be verified before the Mac cable is removed.

If App Lab reports that Wi-Fi is disabled while LIVI is running, check whether
LIVI owns the interface rather than treating it as a radio failure. On the
tested board, `wlan0` is an AP at `10.10.0.1/24`, and LIVI installs
`unmanaged-devices=interface-name:wlan0` in NetworkManager. Disabling wireless
Android Auto on the phone does not stop this board access point or return the
interface to NetworkManager. Join **UNO Q Car Computer** from the computer's
Wi-Fi menu using the board's saved LIVI Wi-Fi password, then use the SSH command
above. A “No Internet” indication does not prevent local management. The Wi-Fi
password and the `arduino` account's SSH password are separate credentials.

For a PD pass-through OTG adapter, connect its upstream plug to the UNO Q,
the supply to its PD input and the phone's data cable to a downstream data
port. The board can receive power while acting as a USB data host. Check both
the controller role and device enumeration from SSH:

```sh
cat /sys/class/usb_role/4e00000.usb-role-switch/role
cat /sys/class/typec/port0/data_role
cat /sys/class/typec/port0/power_role
lsusb -t
grep -aE '\[aa-usb\]' ~/.config/LIVI/log/LIVI.log | tail -n 20
```

Phone charging alone does not establish a data connection. The desired USB
data role is `host`; a power role of `sink` is compatible with PD pass-through.
LIVI's “watching for phones” message establishes only that its watcher is
running; phone-candidate/accessory/session messages are needed to show further
progress. An adapter may negotiate data-host mode automatically. If the
controller already reports `host`, inspect enumeration and LIVI logs before
using the forced-role trial, whose activation currently requires `device`.
If changing from Mac power to dongle power reboots the board, establish SSH
again after that boot before starting a timed trial.

After deploying the updated scripts, a read-only report is also available:

```sh
python3 ~/unoq-car-computer/scripts/probe-wired-projection.py
```

It reports boot identity/uptime, controller/data/power roles, USB port/class/
VID/PID/speed, service states and fixed categories of LIVI accessory progress
from the current log tail. It omits phone serials and media content. A changed
boot identity between reports distinguishes a reboot from a role change;
zero log-tail counters do not prove that no earlier negotiation occurred.

The board currently reports a USB power **sink** role. Confirm that the board
and display remain stably powered during the phone cable swap. The script does
not reconfigure USB power roles or assume the Pixel can supply enough power.

## Prepared trial controller

`scripts/wired-projection-trial.py` is installed on the tested UNO Q. Preparation
checks board/role controls and SSH, stages a root-owned controller and enables
a boot rollback guard. **Preparation does not switch USB roles.**

On another installed UNO Q, prepare from a board terminal:

```sh
sudo python3 ~/unoq-car-computer/scripts/wired-projection-trial.py prepare
sudo python3 /usr/local/lib/unoq-car-computer/wired-projection-trial.py status
```

Join the board's existing Wi-Fi AP from the computer using its saved LIVI Wi-Fi
credentials, then establish a real network login:

```sh
ssh arduino@10.10.0.1
```

From **that SSH terminal**, after confirming independent power:

```sh
sudo env SSH_CONNECTION="$SSH_CONNECTION" \
  python3 /usr/local/lib/unoq-car-computer/wired-projection-trial.py activate --power-ready
```

Activation verifies the live IPv4 SSH connection and refuses active recordings
or race timers. It schedules a ten-minute rollback **before** starting a separate
systemd worker to stop ADB, restart projection with music buffering disabled,
and request USB host data mode. Display orientation, pairing and settings are
kept. The worker polls the controller role for up to five seconds after the
write, because a role request can return before the controller changes mode.
Rollback uses the same bounded wait for the original role. Connect the Pixel
using a data cable; if needed, select the USB phone
session in LIVI. Do not treat a wireless session as a successful USB test.

Useful SSH checks:

```sh
lsusb
grep -E 'aa-usb|accessory up|aa-session' ~/.config/LIVI/log/LIVI.log | tail -n 20
tail -n 20 ~/.config/LIVI/log/output.log
```

Verify music, map scrolling, touch and the app before retaining any wired mode.
The trial controller schedules rollback; it does not install a permanent
forced-host override. The successful dongle test used the user's JCTL jumper.

To finish early from SSH:

```sh
sudo python3 /usr/local/lib/unoq-car-computer/wired-projection-trial.py rollback
```

Rollback removes only the trial's audio override, requests the original USB
device role, and starts ADB/projection. A reboot also invokes recovery when an
active trial is recorded. Replugging the Mac cable may be needed for USB-C role
negotiation. State is kept for retry if the controller rejects role restoration.
Incomplete recovery also keeps the timeout and attempts both ADB and display
restart, even if an earlier recovery command failed.

The live board has passed **prepare/status** and the independent Wi-Fi SSH
login. With a powered PD/OTG dongle and phone attached, the first timed
activation reported `USB host role was not accepted` and restored the wireless
baseline. That controller checked the role immediately after writing; the
updated controller waits before declaring failure. Delayed transitions,
timeouts, recovery, activation guards and timer ordering have local tests.
After installing that update, the second trial failed with
`[Errno 110] Connection timed out`, rather than the bounded readback timeout,
and restored device mode again. The device tree reports `otg`; the first
trial's kernel log shows xHCI starting briefly and then being removed.
After changing to another dongle, the board reached **host mode** while drawing
USB power as a sink, and the phone enumerated in Android Open Accessory mode.
LIVI completed the wired handshake and channel setup, but closed each session
on a ping timeout with no received video/audio frames while wireless Android
Auto was disabled on the phone. The user re-enabled that phone setting and
projection then worked. LIVI logs explicitly confirm **projection over USB**
with hardware H.265 decoding, rather than a wireless video session. Retain
that phone setting for this tested setup; it does not prove a universal
requirement for wired Android Auto. The H.264 comparison was not active.

Recent busy intervals delivered approximately 28–30 video records per second
with no reported feed drops. These are incoming/output-feed counters, not
physical display presentation measurements. The two dongles were tested with
the JCTL jumper fitted by the user; success with the replacement alone does
not establish whether the jumper is necessary.

## Fork and independent-app boundaries

Vehicle Console's native window receives physical touches in WebKit because
the stock compositor classifies it as a dialog. The native message bridge
sends those contacts to the private relay socket, where they map to the
displayed video plane. Taps, drags and multi-touch retain
the original Android Auto crop mapping. Contacts starting outside the picture
are ignored; closing, resizing or expiring the view cancels held contacts.
Load changes to `scripts/livi-compositor-relay.py` by restarting
`unoq-car-display.service`. This supports the native UNO Q window; a remote
browser does not receive a live video plane or native touch injection.
Verify the physical path with `python3 scripts/open-vehicle-console.py
--check-projection-touch` while Android Auto is connected and the normal
Console window is closed. It injects one bounded Goodix drag and checks that
the relay queued down, move and up events to LIVI; it does not measure the
phone's reaction. Pair the Pixel before connecting USB if USB setup causes
repeated pairing timeouts; this phone completed its bond after unplugging USB.

Settings → Audio includes a saved **Display speakers: enabled/disabled**
switch. Enabled permits speaker output when the display speaker sink is
selected. Aux/headphones and Bluetooth silence the speaker DAC regardless of
that preference, including when the selected receiver is offline. Disabled
also silences the display speaker sink. The host checks the real DAC switch
every two seconds because ALSA UCM can re-enable it when a stream starts.

For a bounded USB comparison, run `python3 scripts/usb-fps-trial.py activate`
on the board. It changes only the saved frame-rate limit from 30 to 60 and
arms a user-service restore after five minutes. Reconnect the phone and pan
Maps during the comparison. `restore` returns to the saved baseline; `keep`
retains 60 and cancels the timer. A transient timer does not survive a board
reboot: run `restore` after an interrupted trial. Feed counters measure video
delivery, not physical display presentation.

An upstream code path worth instrumenting is `livi-session-io/src/feed.rs`:
`FeedWriter` uses a 512-record queue and `try_send`; the current AA sink does
not report an enqueue failure. That is a candidate for measuring drops, not
proof that this queue caused the observed gaps. A focused fork should add
per-channel drop/queue counters before changing queue sizes or timing policy.
Another useful measurement is decoded-frame presentation timing under map
movement, separate from static-screen frame arrival.

Vehicle Console already has a native projection aperture through the supported
compositor wrapper. It can become the main shell while reusing a receiver
service. Removing LIVI entirely also removes its protocol engine; a standalone
receiver would need to supply that engine and preserve audio, input and phone
reconnect behaviour. No fork or replacement receiver is deployed by this trial.

Primary references: the pinned [LIVI README](https://github.com/f-io/LIVI/blob/60e2d6572e775d81e6529cbef2a08e85c17b4ce3/README.md),
[USB receiver](https://github.com/f-io/LIVI/blob/60e2d6572e775d81e6529cbef2a08e85c17b4ce3/native/crates/livi-aa/src/usb.rs),
and [feed writer](https://github.com/f-io/LIVI/blob/60e2d6572e775d81e6529cbef2a08e85c17b4ce3/native/crates/livi-session-io/src/feed.rs).
