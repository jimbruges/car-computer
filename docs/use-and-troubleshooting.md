# Using the display and troubleshooting

[Project overview](../README.md) · [Installation](setup.md)

## Display and projection

To apply a launcher update without reinstalling packages, run on the board:

```sh
bash ~/unoq-car-computer/scripts/restart-display.sh
```

The linear-buffer setting addresses observed Mesa 26.1.6/kernel compatibility errors. It can increase memory bandwidth use. Revalidate it after graphics stack updates; an explicit `FD_MESA_DEBUG` environment setting overrides the default.

Android Auto animation remains jerky in the user's testing. Full-resolution 60 fps was worse; a lower-resolution 30 fps stream gave similar lag and a softer image. The current baseline remains 30 fps at the original resolution. To run a reversible comparison through LIVI's local settings API, use the board terminal:

```sh
python3 ~/unoq-car-computer/scripts/set-projection-fps.py 60 --apply
# Restore the original canvas and frame rate:
python3 ~/unoq-car-computer/scripts/set-projection-fps.py 30 --resolution full --apply
```

`--apply` briefly reconnects the phone. `--resolution low` selects an 800×500 canvas and the 800×480 Android Auto tier; the physical display and touch calibration are unchanged. These choices are saved locally. Installer reruns restore the original projection baseline.

LIVI also advertises an Android Auto instrument-cluster stream when its dashboard is enabled on the main screen. The initial auxiliary settings were 1280×720 at 60 fps. A trial reduced that auxiliary stream while keeping the main image sharp; a smoother result has not yet been confirmed. To reproduce it, or restore the original auxiliary settings:

```sh
python3 ~/unoq-car-computer/scripts/set-projection-fps.py 30 --resolution full --cluster light --apply
python3 ~/unoq-car-computer/scripts/set-projection-fps.py 30 --resolution full --cluster original --apply
```

This keeps LIVI's dashboard available for OBD data; it changes the phone's auxiliary video configuration rather than disabling the dashboard.

## Audio

The Waveshare display has two built-in speakers. Its Line Out speaker connection is mono; MIC-IN/HPH is stereo headphone output with microphone input, and the separate Earphones Out is mono. After installation/reboot this board exposes the headphone and lineout sinks in the HiFi profile.

In **Vehicle Console → Settings → Audio output** (or **LIVI Settings → Audio → Audio Output**), choose:

- **Built-in Audio Lineout playback** for the display speakers.
- **Built-in Audio Headphones playback** for the stereo MIC-IN/HPH jack.
- The car's Bluetooth output after it has been paired and connected for A2DP.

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

This updates the user manager's live limits and restarts PipeWire/Pulse/
WirePlumber, briefly interrupting audio. Reconnect projection if needed. Verify
PipeWire's data-loop thread has `FF` scheduling and a real-time priority with
`ps -eLo pid,tid,comm,cls,rtprio,ni`; `pw-top -b -n 10` shows current node errors.
The default graph quantum and buffers are kept; Humdrum specifically found
forcing smaller live quanta could cause severe Bluetooth errors. Its Python DSP,
jitter-buffer and UI/GIL fixes do not apply to LIVI's separate audio process.

The Bluetooth override disables seat gating for this headless user and avoids
HFP/HSP fallback, retaining both A2DP directions. Humdrum's receiver-only role,
custom pairing agent and Classic-only controller setting are not appropriate
to copy here: LIVI owns the phone connection, and this setup also sends audio
to the car. Android Auto projection audio is a LIVI/Pulse stream over the
projection connection, rather than Humdrum's incoming Bluetooth music stream.

Humdrum also found a Bluetooth UART RX-DMA defect on the older `7.0.0` kernel,
fixed by Arduino's `7.0.14-arduino1+` package. This board was still running
`7.0.0-g122c2c22d838` on December 4, 2026. A kernel update needs the Waveshare
display/device-tree setup checked and a reboot; the audio update above does
neither. Subsequent upstream reports describe a separate remaining controller
failure, so a kernel update is not proof that every Bluetooth fault is solved.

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
| Scrolling feels jerky | Keep the original 30 fps baseline. The tested 60 fps and lower main resolution did not improve it. |

See [maintenance and rollback](maintenance.md) for service commands and desktop recovery.
