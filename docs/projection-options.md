# Projection alternatives and the wired trial

[Overview](../README.md) · [Troubleshooting](use-and-troubleshooting.md) ·
[Validation](validation.md)

The current setup retains stock LIVI 10.6.0. Wired and Bluetooth music have
both stuttered, and map movement remains sluggish. Output scheduling, hardware
codec, kernel and isolated-stock trials have not established a complete fix.
Missing PCM timestamps and delayed arrivals now also implicate shared-radio
activity, so repeated automatic attempts to reach absent OBD/audio devices are
deferred while projection is active.

| Option | What it changes | What is still required |
| --- | --- | --- |
| Wired Android Auto | Uses LIVI's existing USB accessory receiver instead of the Wi-Fi media transport. Keeps the app, display and decoder. | Phone cable swap, independent board power, verified SSH management, real USB audio/animation test. |
| Targeted LIVI fork | Can instrument/repair transport, media queues and decode pacing directly. Keeps the existing receiver protocol. | ARM64 build/release pipeline, regression tests, upstream licence/NOTICE and versioned deployment. |
| Independent native receiver | Lets Vehicle Console own projection and its navigation layout. | Android Auto negotiation/TLS, USB and wireless bring-up, codec/audio pipelines, input/focus/microphone and reconnect handling. A new UI alone does not replace these. |

The most useful next comparison is wired playback: it isolates Wi-Fi without
rewriting the receiver. It may improve transport latency, but it does not prove
that decoder/compositor performance is adequate. The stock 10.5.0 comparison
did not establish a regression, and its temporary rotation was restored.

The December 5 native frame trace measured roughly 9 ms median from decoder
input to the display sink, with about 17–21 ms at the 95th percentile. Controlled
map swipes still delivered roughly 8–11 frames/second. Packet timestamps also
contained gaps during those swipes, so further work should distinguish phone
generation, transport and upstream receiver drops. Sink arrival is not a
physical screen-presentation measurement. A 2.4 GHz/40 MHz request fell back
to 20 MHz; the original channel-6 settings and disabled tracing were restored.

## Wired Android Auto and internet

The pinned LIVI source implements Android Open Accessory USB negotiation and
bulk-stream Android Auto. The UNO Q currently uses the same USB-C controller
in **device** mode for ADB; wired projection needs **host** mode and a phone
data cable. ADB over that cable cannot remain connected at the same time.

USB Android Auto does not provide a general internet interface to the UNO Q.
The phone can use its own mobile data for Maps without sharing that route.
Bluetooth tethering is a separate function and remains an optional Cloud route.
Do not assume USB tethering can coexist with the phone's accessory mode.

The trial keeps LIVI's existing Wi-Fi AP enabled for SSH management. It does
not require the phone to run a hotspot for USB projection. A computer can join
the board AP independently and use SSH at `10.10.0.1`. That separate connection
must be verified before the Mac cable is removed.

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
kept. Connect the Pixel using a data cable; if needed, select the USB phone
session in LIVI. Do not treat a wireless session as a successful USB test.

Useful SSH checks:

```sh
lsusb
grep -E 'aa-usb|accessory up|aa-session' ~/.config/LIVI/log/LIVI.log | tail -n 20
tail -n 20 ~/.config/LIVI/log/output.log
```

Verify music, map scrolling, touch and the app before retaining any wired mode.
The first trial always rolls back; permanent USB operation is not installed.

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

The live board has passed **prepare/status**, and the activation guards and
timer ordering have tests. **Host-role switching, power during cable swap, the
independent SSH login and actual wired phone playback remain untested.** ADB
stays active until the physical trial can be performed.

## Fork and independent-app boundaries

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
