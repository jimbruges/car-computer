# Using the display and troubleshooting

[Project overview](../README.md) · [Installation](setup.md)

## Display and projection

To apply a launcher update without reinstalling packages, run on the board:

```sh
bash ~/unoq-car-computer/scripts/restart-display.sh
```

The linear-buffer setting addresses observed Mesa 26.1.6/kernel compatibility errors. It can increase memory bandwidth use. Revalidate it after graphics stack updates; an explicit `FD_MESA_DEBUG` environment setting overrides the default.

The current baseline is 1280×800 at 30 fps with hardware decoding. Earlier
60 fps testing was worse; a lower-resolution 30 fps stream gave similar lag
and a softer image. The latest update removes the auxiliary phone feed,
reduces backend work and enables the supported CPU performance governor
while LIVI runs. These changes and a stock-compositor/output trial did not
resolve the earlier Wi-Fi scrolling/map lag. Hardware H.264 did not resolve
it; the HEVC baseline was restored. USB AA now feels smoother and keeps music
clean in the user's bench assessment. Busy USB feed samples reached about
28–30 records/s, compared with about 8–11 sink records/s in the earlier
Wi-Fi moving-map trace; these different samples do not measure physical
display FPS. See the [USB/Wi-Fi comparison](projection-options.md#usb-versus-wi-fi-observed-performance-6-december-2026).

To change the frame rate through LIVI's local settings API, use the board terminal:

```sh
python3 ~/unoq-car-computer/scripts/set-projection-fps.py 60 --apply
# Restore the original canvas and frame rate:
python3 ~/unoq-car-computer/scripts/set-projection-fps.py 30 --resolution full --apply
```

`--apply` briefly reconnects the phone. `--resolution low` selects an 800×500 canvas and the 800×480 Android Auto tier; the physical display and touch calibration are unchanged. These choices are saved locally. Installer reruns restore the original projection baseline.

LIVI advertises an Android Auto instrument-cluster feed when its native
dashboard is enabled, even on this single-display setup. The installer now
disables that dashboard; new session logs confirm **cluster not advertised**.
Vehicle Console's OBD pages and its Navigation picture use the independent
backend and existing main video, so they remain available.

For an existing board, the projection CPU policy can be installed/applied
without a reboot or display restart:

```sh
sudo python3 ~/unoq-car-computer/scripts/projection-performance.py install --apply
```

It avoids CPU governor ramp-up during short bursts. The kernel retains its
frequency and thermal limits; the former governor is restored when LIVI
stops. Disable/restore with
`sudo systemctl disable --now unoq-projection-performance.service`.
The backend update also avoids repeatedly scanning the full history database
and sending static capability data at the race polling rate. Recording and
timing keep their existing inputs and lifetime.

## Audio

The Waveshare display has two built-in speakers. Its Line Out speaker connection is mono; MIC-IN/HPH is stereo headphone output with microphone input, and the separate Earphones Out is mono. After installation/reboot this board exposes the headphone and lineout sinks in the HiFi profile.

In **Vehicle Console → Settings → Audio output** (or **LIVI Settings → Audio → Audio Output**), choose:

- **Display speakers · Lineout (mono)** for the display speakers.
- **Aux / headphones · stereo jack** for the stereo MIC-IN/HPH jack.
- The car's Bluetooth output after it has been paired and connected for A2DP.

LIVI's own labels remain **Built-in Audio Lineout / Headphones playback**.
The mono Line Out speaker connection feeds the display speakers too. Use
the MIC-IN/HPH stereo jack for aux without the built-in speakers; Console's
Headphones/Bluetooth selection switches the speaker amplifier off and moves
existing projection audio streams to the selected output.
The app's saved **Display speakers: enabled/disabled** switch silences the
display speaker DAC when disabled. Enabled permits speaker playback only for
the display speaker output. Mono LineOut and the display speakers share this
route; disabling it silences both. Use the stereo jack for external aux audio.

Keep **Disable Audio** off. Start with **Head Unit** volume around 20%, then adjust. The output choice is optional and can be changed in the same menu. Android Auto music through the display speakers was confirmed by the user on December 2, 2026. Jack playback and calls still need separate listening tests.

On this board, the default PipeWire `S24_LE` hardware format was silent even with an active stream and unmuted controls. A controlled tone through ALSA `S16_LE` was audible; setting PipeWire to `S16LE` at 48 kHz made both built-in playback routes audible through the speakers. The installer copies [the scoped WirePlumber rule](../config/wireplumber/51-unoq-pcm-format.conf) into `~/.config/wireplumber/wireplumber.conf.d/`. It changes only the UNO Q's two built-in playback nodes and preserves output selection and volume settings. This is an observed compatibility workaround, not a diagnosis of the underlying driver defect. Revalidate after kernel or audio-stack updates.

To apply this audio update to an existing installation without reinstalling packages, deploy the updated files and run as the board's normal user:

```sh
bash ~/unoq-car-computer/scripts/configure-audio.sh --restart
```

This restarts WirePlumber and briefly interrupts audio. The setting survives service restarts and is loaded at boot. Playback after a fresh WirePlumber restart was confirmed without any codec-reset service. To roll back the format setting, remove `~/.config/wireplumber/wireplumber.conf.d/51-unoq-pcm-format.conf` and restart WirePlumber.

### Audio glitches and Humdrum findings

The [Humdrum audio handoff](https://github.com/jimbruges/humdrum/blob/f767831/docs/handoff-audio-quality.md)
contains measurements on the same UNO Q audio hardware. Relevant fixes here
are the existing S16LE PCM rule and allowing PipeWire's data threads to obtain
real-time scheduling in a lingering user session. The installer now configures
the real-time limits. To update an existing board, run **on the UNO Q**:

```sh
sudo python3 ~/unoq-car-computer/scripts/configure-audio-realtime.py --apply
```

This updates the user manager's live limits, grants the separate display
service `LimitRTPRIO=20`, and restarts PipeWire/Pulse/WirePlumber and active
LIVI, briefly interrupting audio/projection. Reconnect if needed. Verify
PipeWire's data-loop thread has `FF` scheduling and a real-time priority with
`ps -eLo pid,tid,comm,cls,rtprio,ni`; `pw-top -b -n 10` shows current node errors.
LIVI's PCM output threads should also show `FF` priority 10. The default
PipeWire graph quantum is kept; Humdrum specifically found
forcing smaller live quanta could cause severe Bluetooth errors. Its Python DSP
and UI/GIL fixes are not copied into LIVI's separate audio process. Console's
HTTP/state work is reduced independently.

The Bluetooth override disables seat gating for this headless user and avoids
HFP/HSP fallback, retaining both A2DP directions. Humdrum's receiver-only role,
custom pairing agent and Classic-only controller setting are not appropriate
to copy here: LIVI owns the phone connection, and this setup also sends audio
to the car. Android Auto projection audio is a LIVI/Pulse stream over the
projection connection, rather than Humdrum's incoming Bluetooth music stream.

Humdrum also found a Bluetooth UART RX-DMA defect on the older `7.0.0` kernel,
fixed by Arduino's `7.0.14-arduino1+` package. This board booted that official
package on December 5, 2026; display, touch, soundcard and WebUI passed its
trial checks. The old kernel/device trees remain available. The user still
reports projection stutter. [Package pin and rollback](maintenance.md#radio-kernel-update).
The audio updater above does not update the kernel.

Direct Wi-Fi pings to the Pixel ranged from 2.7 to 273 ms in a stock-LIVI
comparison with the diagnostics app stopped. Strong signal and spare board CPU
capacity do not establish a low-latency link. Immediate TCP acknowledgements,
priority-marked packets and live AP power-saving trials did not establish a
usable improvement. The user found Android Auto's **Unrestricted** battery
setting helped audio somewhat; frequent interruptions and UI lag remained.

### Projection audio buffering

The December 5 comparison found stereo PCM arrival pauses of 485–886 ms
before GStreamer playback. PipeWire's short monitor runs had no xruns;
granting LIVI real-time priority alone did not remove the user's choppiness.
These measurements locate delivery stalls, but do not establish whether
their cause is the phone, radio or upstream processing.

The launcher now uses `scripts/livi-output-relay.py` through LIVI's supported
`LIVI_OUTPUT_BIN`. It buffers/paces **fed stereo S16 PCM music at 44.1/48 kHz**
with a 1,000 ms prefill. Video/control, microphone, compressed audio and mono
navigation/call audio pass through. Pause, route change and disconnect clear
pending music; queues are bounded and a long interruption triggers refill.
After an underrun the relay rebuilds its reserve from actual queued samples.
A full backlog resumes immediately; sparse arrivals wait for enough samples
to cover the next burst. A delivery gap preserves music still in the queue.
The stock output binary is still used. Music gains roughly one second of
delay in addition to native output buffers.

A 19.9-second wired sink capture had no digital-silence gaps after its 21 ms
startup. The longer 46.8-second capture contained gaps up to 1,328 ms; the
kernel and H.264 trials also had gaps around 650–680 ms. The earlier buffer
recovery contributed extra silence after an underrun and has been corrected.
These findings and user listening reports mean sustained audio quality remains
unresolved. Car Bluetooth listening cannot be verified in the bench session.

After deploying this repository, restart the board display once to load the
relay; an App Lab update alone does not restart it:

```sh
sudo systemctl restart unoq-car-display.service
```

For a pass-through comparison, run `sudo systemctl edit unoq-car-display.service`
on the UNO Q and add:

```ini
[Service]
Environment=UNOQ_AUDIO_BUFFER_MS=0
```

Restart the display after saving. Values 80, 120, 160, 200, 320, 500, 750 and 1000 are
also supported. Remove the override to restore the 1,000 ms default. To bypass
the relay entirely, use `Environment=UNOQ_AUDIO_RELAY=0` instead, then restart.
An independently configured `LIVI_OUTPUT_BIN` takes precedence.

`~/.config/LIVI/log/output.log` contains `[unoq-audio]` packet counts, maximum
arrival gaps, queued duration, refill/trim counts and separate underrun, long-gap
and backward-timestamp reset counts. The relay logs no media
payload or connection secrets. Compare those counters and `pw-top` errors
over a continuous music session before attributing a fault to the output device.
Video arrival gaps include intentionally static screens; they are not by
themselves a measurement of dropped frames or map animation rate.

For a short timing-only video trace, set `Environment=UNOQ_VIDEO_TRACE_TIMING=1`
in a temporary display override. It records arrival times, sender timestamps,
local stream numbers and byte counts, without encoded video contents. Remove
the override and restart after measuring; normal operation leaves tracing off.
Compare sender cadence with arrival cadence during known map movement rather
than treating idle-map updates as a frame-rate benchmark.

For a repeatable codec comparison, set `Environment=UNOQ_VIDEO_CODEC=h264`
in the same display-service override and restart the display. The relay limits
only the stock capability report and requires a native hardware H.264 decoder;
it does not substitute a software decoder. `auto` restores the original report.
The December 5 H.264 trial remained poor, so `auto` is the baseline.

A 5 GHz/channel 40 trial was refused and fell back to 2.4 GHz/channel 6.
The working 2.4 GHz request was restored. This board's Wi-Fi power saving
was already off; changing it was not a fix.

Repeated attempts to reach an absent Bluetooth device can interrupt the shared
radio. In a timing-only trace, missing audio timestamps and a 1,204 ms arrival
gap coincided with the unavailable ELM327's retry. A subsequent 75-second sample
with only OBD retries stopped had no large timestamp jumps and a maximum
568 ms arrival gap. These samples support the retry change; they are not a
car listening or animation acceptance test.

One initial OBD connection attempt is allowed. After failure, automatic retries
wait while LIVI reports active phone video. A previously connected adapter gets
one recovery attempt after loss. **Settings → OBD adapter → Reconnect** always
allows a new attempt, and ordinary retries resume after projection disconnects.
An absent saved Bluetooth receiver is also tried once before its automatic
retries wait for projection to end; **Connect & use** remains available. Pairing,
the selected devices and logs are retained. Explicit device searches/pairing can
still interrupt the radio while they run.

For the observed USB performance, powered-dongle setup or a replacement
receiver, see [projection options](projection-options.md). The timed wired
trial controller prepares a rollback guard before switching from ADB device
mode to USB host mode.

Use **Settings → OBD adapter / Audio output → Disconnect** to pause an adapter
without losing pairing. **Forget…** removes pairing after confirmation; logs
and scans remain. These controls never target LIVI's projection phone.

If only System default/Dummy Output appears, check `cat /proc/asound/cards`.
On one boot the DSP was running but its audio services never registered,
leaving the sound card and LPASS clocks deferred. Restarting only that DSP
restored Lineout/Headphones without rebooting Linux or the MCU. The installer
now installs `unoq-audio-recovery.service`: it waits up to 60 seconds for
normal probing, then retries the audio DSP once only if no soundcard exists.
A registered soundcard is left running. This is recovery for the observed
boot failure; its underlying cause remains unconfirmed.

For an existing board, deploy the new files and use its terminal:

```sh
sudo python3 ~/unoq-car-computer/scripts/recover-audio.py
```

Then select **Settings → Audio output → Lineout playback** and play the tone.
The script requires root on the UNO Q and validates its onboard device tree.
The app excludes Dummy Output from usable outputs and reports missing audio
rather than claiming a test reached speakers. To disable automatic recovery,
run `sudo systemctl disable unoq-audio-recovery.service` on the board.

For car Bluetooth audio, pair/trust the car, connect its A2DP audio sink, and select that output in LIVI or PipeWire. The UNO Q is the A2DP **source**, and the car is the **sink**. Android Auto also needs the phone-facing HFP role. Keep LIVI's own Bluetooth role management: its helper handles the phone connection while PipeWire handles playback. Simultaneous phone HFP, car A2DP and OBD RFCOMM must be tested on the shared adapter. Car microphone/call routing and latency are unverified. If the car only supports phone calls rather than A2DP media, this output path is unavailable.

Useful diagnostics:

```sh
bash ~/unoq-car-computer/scripts/probe.sh
bluetoothctl info CAR_MAC
pactl list short sinks
wpctl status
```

## Quick diagnosis

| Symptom | Check or action |
| --- | --- |
| Corrupted or scrambled picture | Apply `scripts/restart-display.sh`; the launcher requests compatible linear GPU buffers. |
| Speakers click but music is silent | Apply `scripts/configure-audio.sh --restart`; verify the built-in sink reports `s16le` in `pactl list short sinks`. |
| Only System default / Dummy Output | Check `/proc/asound/cards`; use board `sudo python3 scripts/recover-audio.py` if no soundcard registered. |
| OBD dashboard has no readings | Power the adapter in the car, turn ignition on, pair/select it in Console Settings → OBD adapter and inspect connection status. |
| Console endpoint unavailable | Use native Return to LIVI; check the App Lab backend/user-service logs. |
| No phone directions in Console | Start an Android Auto route and enable Settings → Appearance → Phone navigation. Fields depend on the phone app; a full map/GPS feed is not provided. |
| Motion recording stopped while in LIVI | Window closure does not stop it. Check the two-minute / 15,000-sample limit and sensor/calibration freshness. App Lab restart also ends active sessions. |
| White flash when opening Console | Update `scripts/open-vehicle-console.py`; its native loading background is now black. |
| Cannot change a mounting axis | Use the in-page touch picker, then Save mounting; stop recording first. |
| Cloud stays offline | Verify the board itself has DNS and an internet route; phone projection alone is insufficient. |
| Scrolling feels jerky | Keep the full-resolution 30 fps baseline; 60 fps and reduced resolution did not establish an improvement. USB AA felt smoother than Wi-Fi in the bench test; see the performance comparison. |

See [maintenance and rollback](maintenance.md) for service commands and desktop recovery.
