# Evidence recorded December 2, 2026

Sources were read directly from the vendors and cloned official repositories. Assertions below distinguish documentation from observations and untested designs.

| Item | Evidence | Consequence |
| --- | --- | --- |
| LIVI version | GitHub releases API: v10.6.0, published November 30, 2026. Source commit `60e2d6572e775d81e6529cbef2a08e85c17b4ce3`. ARM64 release SHA-256 verified against its published digest. | Fixed release and matching installer, not a moving branch. |
| Native wireless | LIVI release README, “Native Connectivity” / “Wireless”; actual Pixel 7a pairing, TLS session, first video frame and H.265 hardware decoding logged on December 2. User confirms connection. | Wireless Android Auto works with this phone on the board's current 2.4 GHz AP. Sustained use and reconnect testing remain. |
| CarPlay authentication | LIVI release README, “MFi Authentication”: onboard I²C coprocessor or networked LIVI Link. | No-hardware CarPlay cannot be delivered by this basis. |
| HFP | LIVI `scripts/install/packages.txt`: PipeWire BlueZ plugin required for wireless Android Auto HFP. | A2DP-only Bluetooth configuration would omit a required phone profile. |
| Telemetry | LIVI `native/crates/livi-core-proto/src/telemetry.rs`, HTTP POST to `/telemetry`, `speedKph`, `rpm`, `coolantC`, `batteryV`, `fuelPct`, `gps.lat`, `gps.lng`. | Bridge uses the existing dashboard contract without forking LIVI. |
| Native theme colours | Pinned LIVI `livi-ui-model/src/settings/schemas/appearance.rs`, `livi-ui-model/src/shell.rs` and `livi-ui/ui/theme.slint`; live protocol-11 preset accepted and persisted on the board, other config unchanged. | Amber native colours are configurable without recompilation. Font/layout changes require a native build; projected Android Auto styling is separate. |
| Telemetry exposure | LIVI `native/crates/livi-core/src/vehicle/telemetry.rs`: listens on `[::]:4000`, fallback `0.0.0.0:4000`. | This upstream endpoint is exposed to the local network; it is not a localhost-only service simply because our bridge posts to localhost. |
| Location direction | LIVI README GPS section and telemetry receiver adapters: receiver/vehicle GPS forwarded to phone. | No evidence of a generic phone-location export. |
| Display | Waveshare product page: 800×1280, 60 Hz, I²C capacitive multitouch, JMEDIA/JMISC. | No USB touchscreen required; LIVI's direct DRM compositor can rotate panel/touch to landscape. |
| Display setup | Waveshare Getting Started: `arduino-linux-config carrier enable media-carrier camera0=none camera1=none display=10-dsi-touch-a`. Observed current and next config match. | No need to rewrite carrier setup on this board. |
| Audio jacks and speakers | Waveshare product page specifies two built-in speakers. Getting Started lists Line Out as a four-pin speaker interface, mono; Headphones stereo + microphone; Earphones mono. | Select Lineout playback for display speakers or Headphones playback for stereo auxiliary output. Display-speaker music is confirmed; jacks and microphone remain untested. |
| Audio on this board | Before reboot: no soundcards and deferred LPASS/codec probes. After completed installation/reboot: ALSA `Arduino-Imola-HPH-LOUT`; PipeWire headphone/lineout sinks and headset microphone source. | Device enumeration now works. Microphone capture remains untested. |
| Playback format | Controlled ALSA S16_LE tone through PCM 0 was audible. PipeWire S24_LE playback through that same PCM produced clicks but no tone. A scoped WirePlumber S16LE/48 kHz override made headphone and LineOut PCM tones audible. User then confirmed Android Auto music through the display speakers and a LineOut tone after a fresh WirePlumber restart without codec resets. | Include the user-level format override in the installer. Experimental codec-reset service removed. Exact kernel/DSP cause remains undiagnosed; revalidate after stack updates. |
| Touch calibration | Read-only EVIOCGABS reports 0–4095 for Goodix X/Y and MT_X/MT_Y. Waveshare documents X11 calibration `5.2 0 0 0 3.2 0 0 0 1`, with a separate rotation matrix. User confirmed aligned touch after the graphics fix. | Installer applies these scale factors through libinput before LIVI rotates input/display. |
| Network | `nmcli device show wlan0`: `ath10k_snoc`, AP yes, 5 GHz yes. Home Wi-Fi currently has a route. LIVI `system/wifi_ap.rs` starts the AP when wireless is enabled, including with a non-dedicated interface. | Starting LIVI can replace station Wi-Fi. AP/STA concurrency and phone tethering during projection remain untested. |
| Bluetooth | BlueZ controller `hci0`; RFCOMM kernel layer initialized; PipeWire and BlueZ SPA packages present. | Protocol support exists; no ELM327/car pairing or simultaneous roles verified. |
| Cloud SDK | Official `arduino/arduino-iot-cloud-py`, commit `a908265df93898ea6087334711071a2af747737a`, README and `examples/example.py`; Location uses `lat` and `lon`, tasks `on_run(client,args)`. | Uses the real SDK rather than a guessed MQTT topic/REST endpoint. Live delivery needs provisioning and network. |
| Administrative access | ADB UID 1000 `arduino`; sudo password required. `adb root` closed and subsequent UID remained 1000. | User must authenticate for package/system configuration. |
| Helper authorization | Upstream's installer grants `SETENV` execution of a user-writable helper; automatic review rejected running it. Our installer instead copies the verified helper root-owned and uses a `NOSETENV` rule, exact allowed arguments and a wireless-variable whitelist. | No upstream privileged installer is executed. A compatibility shim removes `-E` only for the exact root-owned helper call so real sudo enforces its normal environment policy. |
| Display session | LIVI `livi-compositor/src/drm.rs` selects DRM when no Wayland display is present; its host backend uses Wayland. The board's LightDM/Xfce desktop is X11. | Use a direct DSI kiosk under seatd/PAM rather than launch the released compositor into the X11 greeter session. |
| Graphics compatibility | First kiosk boot: scrambled display reported by user; kernel rejects framebuffer modifier `0x0500000000000003` for AR24/XR24. Compositor uses Freedreno FD702 on Mesa 26.1.6 and logs legacy framebuffer fallback. Mesa defines `noubwc`/`notile`. After restart with these flags, user confirms a working display and kernel errors do not recur during projection. | Default launcher to `FD_MESA_DEBUG=noubwc,notile`. GPU rendering stays enabled. |
| Actual AP channel | `iw dev`: AP on 2437 MHz/channel 6. Driver regulatory domain 99 marks 5 GHz passive; hostapd rejects configured channel 36 despite global GB domain. Pixel 7a completes wireless projection on channel 6. | The requested 5 GHz AP remains unavailable. This phone works over the fallback 2.4 GHz AP. |

Primary source URLs:

```text
https://github.com/f-io/LIVI/tree/v10.6.0
https://api.github.com/repos/f-io/LIVI/releases/latest
https://docs.waveshare.com/UNO-Q-DSI-TOUCH-10.1A
https://docs.waveshare.com/UNO-Q-DSI-TOUCH-10.1A/Getting-Started
https://docs.waveshare.com/UNO-Q-DSI-TOUCH-10.1A/Screen-Rotation
https://github.com/arduino/arduino-iot-cloud-py/tree/a908265df93898ea6087334711071a2af747737a
https://gitlab.freedesktop.org/mesa/mesa/-/blob/main/src/gallium/drivers/freedreno/freedreno_screen.c
```

Internet via Bluetooth PAN, combined A2DP/HFP/SPP operation, microphone/calls and a future CAN decoder are design candidates pending physical validation. No certification, access to manufacturer CAN mappings, or CarPlay authentication bypass is asserted.
