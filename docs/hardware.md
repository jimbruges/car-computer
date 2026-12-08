# Hardware

[Overview](../README.md) · [Install](setup.md) · [Case and mounts](../cad/README.md)

## Required

| Part | Notes |
| --- | --- |
| Arduino UNO Q | Tested on the 4 GB model running Debian 13.2. |
| Waveshare UNO-Q-DSI-TOUCH-10.1A | 10.1-inch DSI touchscreen with its media carrier and two built-in speakers. Set it up with the [vendor guide](https://docs.waveshare.com/UNO-Q-DSI-TOUCH-10.1A/Getting-Started); the head unit runs it landscape at 1280×800. |
| USB PD 12 V car charger | Powers the board from the car's 12 V socket. Plug its USB-C lead (or a right-angle USB-PD trigger dongle) into the UNO Q's own (upper) USB-C port; the printed cover has room for a right-angle dongle there. |
| Android phone with Android Auto | Tested with a Pixel 7a over wireless Android Auto. |
| Bluetooth ELM327 OBD2 adapter | Must be Bluetooth Classic (SPP/RFCOMM). BLE-only adapters are not supported. It plugs into the car's OBD2 port; the pairing PIN is usually `1234` or `0000`. |

## Optional

| Part | For |
| --- | --- |
| Arduino Modulino Movement + Qwiic cable | G forces, the G plot and motion logs in Race Monitor. Connects to the UNO Q's Qwiic connector. |
| Powered USB-C PD/OTG hub + phone data cable | Wired Android Auto, which feels smoother on Maps than wireless. The hub takes the car charger on its PD input, powers the board and lets it act as the USB host for the phone. The one that worked is the [Fiorky USB-C adapter](https://www.amazon.co.uk/dp/B0CX576V3G) (Amazon UK `B0CX576V3G`). The first one tried (XMSJSIY, Amazon `B0BYMV14NT`) never reached host mode. The tests had a GND/VOL_DOWN jumper on the JCTL header; whether it is needed is not yet known ([details](projection-options.md)). |
| Bluetooth A2DP receiver, or an aux cable | Music through the car stereo instead of the display speakers. |

## Case and mounts

The print files and SolidCraft source are in [`cad/`](../cad/README.md). Every part prints without supports except the dash mount.

| Printed part | Material |
| --- | --- |
| `tray.3mf`: back plate that screws onto the display | ASA or PETG (PLA softens in a hot parked car) |
| `unoq-cover.3mf`: cover over the UNO Q, with openings for the ports, Qwiic and JCTL | ASA or PETG |
| `prong-block.3mf` *or* `ball-socket-block.3mf`: mount block for an action-camera 3-prong mount or a phone holder's 17 mm ball joint | ASA or PETG (ball socket: PETG, 4+ perimeters, 100 % infill) |
| `modulino-plate.3mf`: holds the Modulino Movement | ASA or PETG |
| `bumper-tpu.3mf`: soft edge and ledge along the bottom of the screen | TPU 95A or softer; needs a bed at least 250 mm long |
| `dash-mount-renault-wind.3mf` (optional): pedestal for a Renault Wind dash | ASA or PETG; light supports; 3M VHB tape |

Screws:

| Qty | Screw | Where |
| --- | --- | --- |
| 4 | M2.5 × 4 button head | Tray to the display's standoffs (no washers) |
| 4 | M3 × 14 countersunk self-tapping | Cover to tray |
| 4 | M3 × 6 countersunk self-tapping | Mount block (2) and Modulino plate (2) to the cover |
| 4 | M3 × 6 self-tapping | Modulino Movement to its plate |

## For setup

A Mac or Linux computer with Python 3, Git and ADB, and a USB-C data cable to the UNO Q.
