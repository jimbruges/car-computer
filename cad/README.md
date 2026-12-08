# Rear case and mounts

SolidCraft source: `unoq-display-case.sc`. `unoq-display-case.step` holds all bodies in assembled position. The `.3mf` files are print-ready, already laid on their print faces, and need no supports.

Coordinates: viewed from the back of the screen, X right, Y up, Z rearward. The front glass face is at Z = 0.

## Source dimensions

These come from Waveshare's UNO-Q-DSI-TOUCH-10.1A dimension drawing and from measurements of the real unit. Positions marked "scaled" were read off the drawing (±1 mm).

| Item | Value |
|---|---|
| Glass | 239 × 147 mm, R4 corners |
| Back plate | 8.5 mm behind the glass face (measured) |
| Ribs on the plate | 2 mm proud (measured) |
| Speakers | 5 mm proud (measured); outline about 36 × 22 mm (scaled) |
| Screen standoffs | 4 × M2.5, 4.2 mm tall (measured). Centre spacing 218.4 mm left-right (222.5 mm measured across the outer edges) and 132.9 mm top-bottom (136.86 mm left, 137.1 mm right across the outer edges, averaged). Right-hand centres 13.23 mm from the right glass edge (rear view), top centres 7.1 mm from the top edge, bottom centres 7.0 mm from the bottom edge (all measured) |
| Carrier board | 68.5 × 54 mm, at X −34.2…34.3, Y −23…31 |
| UNO Q header tops | 22 mm above the plate (measured) |
| USB-C and 3.5 mm jack centres | at most 5 mm above the plate (measured) |
| Both USB-C ports | +X edge of the stack |
| Jacks | −Y edge |
| CAMERA0/1 connectors | +Y edge |
| Qwiic | −X edge of the UNO Q, near the analog header. Position taken from Waveshare's photos |

## Parts

**tray.3mf**: prints back-down.
- 244 × 152 mm, with a completely flat back 13.5 mm from the glass face.
- The floor rests directly on the 2 mm ribs and is 3 mm thick (`floor_t` = `tip_z` − `z_floor` + `lid_t`).
- Each 4.1 mm standoff sits in a blind Ø5.1 pocket (`standoff_d` + 2 × `standoff_clr`, 0.5 mm a side) hidden inside the floor. The pocket stops at the standoff tip, leaving a 0.8 mm skin (`lid_t`) with a Ø3.2 hole for the screw. An M2.5 × 4 button-head screw clamps that skin straight onto the standoff, so no washer is needed. Everything prints back-down without supports; the skin is the first four layers.
- The glass pocket locates the tray, so the standoff pockets only need to clear the standoffs. Together with the Ø3.2 screw holes they absorb about ±0.5 mm of standoff position error.
- The glass pocket is 239.6 × 147.6 mm (0.3 mm clearance a side). Its corners are R2.3, from the measured glass radius `glass_r` = 2 mm plus clearance; the outer corners are R4.5. Waveshare's drawing says R4, but the real glass measures about R2.
- Standoff positions are set from the glass edges by `so_right` (13.23 mm), `so_top` (7.1 mm), `so_w` (218.4 mm) and `so_h` (132.9 mm), all from measurements of the real screen. The holes form a rectangle square to the glass. The real left column is about 0.24 mm shorter than the right, so the left holes are about 0.12 mm off at each end, well inside the 0.5 mm pocket clearance.
- Open speaker windows, 40 × 26 mm. The speakers end flush with the back.
- Cut-outs in the floor let the plugs sit directly over the metal plate, since the port centres are below the tray's back face. Their corners are rounded:
  - USB-C: 30 × 16 mm
  - audio: 28 × 30 mm
  - camera ribbons: 42 × 10 mm
- The speaker windows have R4 corners.
- Four M3 countersunk holes from the inside hold the UNO Q cover.

**unoq-cover.3mf**: prints roof-down.
- A rounded-rectangle shell, 86 × 76.6 mm. R4.5 corners, R2 top edge, 2.4 mm walls.
- It stands on the tray back at 13.5 mm; the back of the roof is 34.5 mm from the glass face. The 3 mm roof sits 1 mm over the header tops.
- The screw bosses (Ø7, with Ø2.5 × 12 mm pilots for M3 self-tappers) are inside the corners, so nothing sticks out.
- Port openings, sized for plug overmolds:
  - USB-C: the whole +X side is one opening, 58.6 mm long (Y −26.3 to 32.3), running from the bottom edge up to 1 mm under the roof, with R1.5 top corners. It stops 1 mm short of the screw bosses. The old per-port openings (`USBLow`, `USBHigh`, `USBRounds`) are suppressed in the timeline, not deleted.
  - It is sized for a right-angle USB-PD trigger dongle in the UNO Q's USB-C port. The dongle body runs along Y, 5 mm out from the board edge, for the full 53.34 mm width of the UNO Q.
  - A test block that size (X 39.3 outwards, Y −22.67 to 30.67, Z 13.6 to 30.4) clears the cover, its bosses and the tray with zero overlap. That leaves 4.6 mm and 2.6 mm to the bosses at the two ends.
  - The free space is 58.6 mm along Y and 17 mm in Z (13.5 to 30.5), which is 10.5 mm below and 6.5 mm above the UNO Q port's centre. Outward in X it is open past the cover wall, over the flat tray back.
  - Use the UNO Q's own (upper) port. The carrier's lower port is centred below the tray's back face, so a full-width dongle there would hit the tray.
  - Audio: two 11 mm U-notches with R3 corners, at X −7 and +9.4.
  - Camera: only a 40 mm × 1.5 mm relief at the bottom edge. The ribbons leave the carrier below the cover's lower edge and pass under it through the tray cut-out.
  - Qwiic: a 12 × 6 mm round-ended slot.
  - JCTL: a 16 × 22.3 mm opening in the roof, with R1.5 corners, over the UNO Q's 2 × 5 JCTL header (boot, reset, 1.8 V console UART). The header is centred at X 15.9, Y −14.1 (`jctl_x`, `jctl_y`), scaled from the mechanical drawing in Arduino's UNO Q datasheet (±1 mm). The opening runs from 4.5 mm above the header centre down towards the headphone-jack (−Y) edge, so you can get fingers and Dupont plugs in from that side. It stops 3.4 mm short of the outer edge, so the roof edge stays whole. It clears the prong block and ball-socket block bases by about 1 mm.
  - Vents: 3 round-ended 3 × 12 mm slots.
- Two M3 countersunk holes from the inside of the roof for the prong block. The heads sit flush, still 1 mm above the headers.

The port positions are scaled from Waveshare's drawing (±1–2 mm). Check them against the boards before printing; each opening is a single box feature that is easy to move.

**prong-block.3mf**: prints base-down.
- A 34 × 24 × 5 mm base carrying a standard action-camera 2-prong: 3 mm fingers, 3.3 mm gap, Ø5.3 pivot, tilt axis horizontal.
- Two Ø2.5 × 4 mm pilots for M3 × 6 self-tappers.
- Any 3-prong fork (the suction mount or the dash mount) attaches here.

**ball-socket-block.3mf**: prints base-down. An alternative to the prong block for the car's phone-holder ball joint.
- Same 34 × 24 × 5 mm base and the same two Ø2.5 × 4 mm pilots at X ±12, so it swaps with the prong block on the same cover screws.
- A plain, solid Ø22.5 neck (`neck_d`), 10 mm tall (`ball_neck`), lifts the socket so the holder and its nut clear the screen and cover. It is wider than the thread, so it is also the nut's end stop. It has a R0.6 root round; the base is only 24 mm wide, so a bigger round won't fit.
- Above the neck, a Ø21.5 boss with a modelled M21.5 × 1.5 thread (measured on the phone holder's own boss) for the holder's clamp nut. The thread is about 13 mm long (nearly 9 turns) and stops 1.5 mm above the ball centre (`thread_top`).
- Above the thread, a plain Ø19.5 lip (`lip_d`, below the nut's thread root so the nut passes over it) curves over the top of the ball, with a R1.2 rounded outer edge. It holds the ball lightly before the nut goes on, as the original adapter does.
- A spherical socket for the 17 mm ball (`ball_d`), with 0.05 mm radial clearance (`ball_clr`). The ball sits on 8 mm of plastic (`ball_floor`) above the neck.
- The lip's mouth is Ø15.6 (`ball_mouth`), 1.4 mm smaller than the ball, with a 0.8 mm chamfer. Each finger bends out 0.7 mm to let the ball through. The first version used Ø14.5, which needed 1.25 mm and snapped the PETG fingers. The nut does the real clamping, so the snap only needs to hold the ball loosely.
- Four 1.6 mm clamp slots (`slot_w`) run from the top down to 7 mm below the ball centre (`slot_bottom`), so the nut squeezes the fingers onto the ball. They used to stop 4.6 mm below it. The fingers are now about 10.5 mm long, which, together with the smaller snap, cuts the bending strain at the finger roots to about 40 % of what it was.
- Each slot ends in a Ø2.6 round hole (`SlotReliefX`, `SlotReliefY`), so the crack-starting square slot corners are gone. The holes are horizontal and small enough to bridge without supports.
- The lip top is 30.05 mm above the cover roof and the ball centre 26.55 mm above it, both 9 to 10 mm higher than before.
- No supports: the threads run vertically, and the socket's upper overhang is under 30° from vertical.
- The wall between the thread root and the socket is about 1.2 mm at its thinnest, at the ball's equator. These are the parts that flex.
- The fingers bend across the layer lines, the weakest direction in a base-down print. Print it with at least 4 perimeters and 100 % infill, at the hot end of PETG's range (about 245 to 250 °C), with the part-cooling fan low. Push the ball in straight, and don't lever it out sideways: loosen the nut fully and pull straight up.

**modulino-plate.3mf**: prints base-down.
- A 23 × 43 × 4 mm plate that sits on the cover roof at the Qwiic (−X) end, beside the prong block.
- Four Ø6 × 3 mm bosses on a 32 × 16 mm pattern, with Ø2.5 × 6 mm pilots for M3 × 6 self-tappers through the Modulino's Ø3.2 holes.
- The pattern comes from Arduino's Modulino Thermo (ABX00103) STEP model: a 41 × 25.36 mm board, holes 4.5 mm in from the short edges and 4.68 mm in from the long edges.
- The board has nothing on its underside, so the 3 mm standoffs are enough. The Modulino's PCB sits 7 mm above the roof, facing rearward, so Buttons, Knob, Pixels and Distance nodes are usable.
- Two Ø2.5 × 3.5 mm pilots underneath. Two M3 × 6 countersunk self-tappers go through the roof from inside the cover; the cover has matching countersunk holes.
- The Qwiic cable runs from the cover's Qwiic slot over the roof edge.
- `mod_hx` (32 mm), `mod_hy` (16 mm), `mod_x`, `mod_y` and `mod_standoff` (3 mm) set the pattern, position and height. I only checked the Thermo; other nodes are assumed to share its outline.

**bumper-tpu.3mf**: print in TPU (95A or softer), lying on its underside. No supports.
- A press-fit U-channel that slides over the whole bottom edge of the screen and tray, so the hard edges never touch the dash.
- 247.2 mm long, so it needs a bed at least 250 mm long (an MK4 just fits it lengthways).
- The channel is 0.15 mm a side (`bump_fit`) tighter than the tray in depth and width, and its ends follow the tray's R4.5 corners, so it grips by stretching. There's nothing to glue.
- 3 mm of TPU (`bump_base`) under the edge, and 1.6 mm lips and end walls (`bump_t`).
- The lips reach 5.5 mm up from the bottom edge (`bump_lip`):
  - At the front, that covers about 3 mm of the glass's bottom border. Check this stays in the black bezel, not the picture.
  - At the back, it stops 1.6 mm below the bottom standoff screw heads.
- A 6 mm thick ledge (`ledge_h`) runs the full width and sticks out 15 mm behind the back lip (`ledge_l`). The screen can lean back on it against the dash.
- The ledge end and the front bottom edge are rounded (R2.5 and R1.5) so nothing hard or sharp meets the dash.

**dash-mount-renault-wind.3mf**: an 80 × 60 mm pedestal with a 3-prong pivot 74 mm above the dash, leaning 15°.
- The underside is concave (`dash_R` = 300 mm) for 3M VHB foam tape. There are 2 optional M4 countersunk screw holes.
- It needs light supports under the 1.5 mm concave underside, or set `dash_R` very large for a flat base.

## Assembly

1. Screw the prong block (or the ball-socket block) and the Modulino plate to the cover: 2 × M3 × 6 countersunk self-tappers each, from inside. Then fit the Modulino on its bosses: 4 × M3 × 6 self-tappers.
2. Screw the cover to the tray: 4 × M3 × 14 countersunk self-tappers, from the inside of the tray.
3. Fit the tray over the screen: 4 × M2.5 × 4 button-head screws into the standoffs, no washers.
4. Push the TPU bumper onto the bottom edge, ledge to the back.

To get at the UNO Q, take off the four screen screws and lift the whole case off.

## Parameters

`plate_z`, `rib_h`, `rib_clr`, `standoff_h`, `stack_top`, `pod_clr`, `floor_t` and `ceil_t` drive the heights.

Before printing, check these unverified items:
- the speaker outline
- the Qwiic position
- the Renault Wind dash curvature, and where on the dash the mount goes

Print in ASA or PETG, not PLA: a parked car's cabin gets hot enough to soften PLA.
