# Sensor hood: print-ready files

The sealed two-piece hood over the deck, for the current build: driver plate on the deck standoffs, no expansion
plate, no DFR0969, no LiDAR. It carries the six I²C boards: in the front piece the SEN0628 ToF, AMG8833, AS7341,
C4001 radar and JD eyes; in the rear piece the OLED. Exported 2026-12-20 by `python cad/tools/hood_print.py`
(config `cad/config/hood_driver_plate.yaml`; sizes, volumes and fixings in `report.json`). Design notes:
[cad/README.md](../../README.md) ("Hood sensors") and `cad/wave_rover_cad/hood_sensors.py`, `stack.py`.

⚠️ Not yet test-printed. Fit-checked in CAD only, against the driver plate, driver board, I²C board and Pi Zero.

| File | Print | What it is |
|---|---|---|
| `hood_front.stl` | 1 | Front piece: the five front sensor mounts and windows, the eye bump, the two front roof-screw bosses, the lap flanges that slide inside the rear piece |
| `hood_rear.stl` | 1 | Rear piece: the OLED window and standoffs, the two bosses under the lid onto the rear standoffs |
| `lid_plug.stl` | 1 | Plug for the lid's LiDAR opening, holding the OLED flat, display up (below) |
| `*.step` | | Solids, for editing in other CAD tools |
| `preview.png` | | Both pieces, the rear one pulled back 25 mm to show the seam |
| `lid_plug_preview.png` | | The plug with the OLED on it, from above and from inside the hood |

Both are in rover coordinates as they sit on it, gasket face at z = 0 (the boss spigots and the rim reach 1.5 and
1.2 below it, down to the roof): x forward, y to the rover's left.

| Piece | Size (x × y × z) | Volume (solid PETG) |
|---|---|---|
| Front | 74.4 × 136.0 × 86.7 mm | 40.9 cm³, about 52 g |
| Rear | 68.6 × 136.0 × 73.7 mm | 33.5 cm³, about 43 g |
| Lid plug | 63.4 × 67.1 × 11.4 mm | 6.1 cm³, about 8 g |

## Printing

PETG, 0.4 mm nozzle, 0.2 mm layers. The whole shell is one 1.2 mm skin (3 lines of 0.4), so set 3 perimeters
and let the walls print solid.

- **Orientation: as exported, gasket face on the bed**, both pieces. That keeps the sealing face flat and the outside
  clean. The lid prints over supports: use **supports from the build plate only** (tree supports work well). Inside, they
  reach the lid, the lap flanges and the sensor bosses through the open bottom. Lid-down does not work for the front
  piece, because the eye bump stands 12.7 mm above the lid.
- The sensor windows are flared to each sensor's field of view. The ToF and AMG8833 windows lean 15° up (see below):
  check the slicer has not bridged over them.
- The front piece's lap flanges (6 mm wide, just behind the seam) must slide inside the rear piece's walls with
  0.2 mm to spare ⚠️. If the joint is tight, sand the flanges, not the rear walls.

## What changed from the earlier hood (2026-12-20)

- **ToF and AMG8833 lean back 15°** so they look 15° up. Level, the lower half of each 60° view was floor. Once this
  hood is on, set `"tof_pitch_deg": 15` in the Deck's `deck.json`.
- **Rear piece reworked for the driver plate.** The rear wall moved back 2.1 mm (outer face x −68.6, 0.4 mm behind
  the plate's rear end). The roof's flat ends at about −68.4, so the wall's outer 0.2 mm and the gasket's back edge
  overhang it ⚠️. The two rear roof screws are gone: the rear piece is screwed down onto two standoffs on the plate's
  rear ears (below). The OLED moved up 6.5 mm to clear the Pi.
- **The LiDAR opening in the lid is kept** (owner's choice), open, with no LiDAR mount fitted. It is large: about
  61 × 61 mm, centred on the seam (x −30.4..30.4, y ±30.5), so half of it is in each piece and the inside of the hood is
  open to the top. `lid_plug.stl` fills it and carries the OLED (next section).
- The lap flanges were loose in the model (0.2 mm off everything); they now grow out of the front piece.

## Lid plug with the OLED

`cad/wave_rover_cad/lid_plug.py`, settings `LidPlug` in `params.py`. Fills the lid's opening flush, with a 3 mm × 1.2 mm
lip on the lid's top round it, and holds the stock 0.91" OLED under it: display up, the long side across the rover,
board centre at x 2 (`lid_plug.oled_xy`), on two M2.5 standoffs, its pixels in a flared window (the same window as on
the rear wall). The lip's front edge stops 0.5 mm behind the eye bump's sloped back face.

- **Held by four snap hooks**, one at the middle of each of the opening's four long edges: 8 wide, 1.2 thick, 9 long
  below the lid, with a barb that catches 0.5–0.6 mm under the lid ⚠️ (two catch under each piece). Push it down into
  the opening from the top: the barbs have a lead-in. To take it out, squeeze the hooks in from inside the hood.
- **Print it top face down** (as exported): the lip and top face lie on the bed, and the hooks and standoffs stand up from
  it. No supports needed: the barbs' undersides are 2:1 lead-ins.
- **OLED:** 2 × M2.5 × 6 up through the board into the standoffs. The board passes through the opening, so fit it to
  the plug first, then push the plug in. Its socket, plug and wires hang 19 mm below the board, ahead of the Pi Zero
  (fit check: clear of everything). The OLED's cable has to reach the plug, near the middle of the hood, not the rear wall.
- The rear wall's OLED window and standoffs are still there (owner's choice): with the OLED in the plug, that window is
  an open slot.
- ⚠️ Not test-printed. If the hooks don't catch, raise `lid_plug.hook` barb (1.0 now). If the plug is loose in the
  opening, lower `stack.mount_clearance` (0.4, but that also resizes the opening in the lid).

## Hardware

Front piece:

- 2 × M3 × 10 screws through the front bosses into the roof's front corner holes, captive in the Ø2.7 bosses ⚠️ (length
  from 6 boss + 2 deck + 2 tub web)
- Closed-cell foam gasket tape on the roof under the wall and foot: 6 mm land, 3.0 free, 1.5 compressed ⚠️. The model's
  gasket outline follows the new rear wall
- Sensor screws, pan heads self-tapping into printed pilots: ToF 4 × M3 × 6, AMG8833 2 × M2.5 × 8, AS7341 1 × M2.5 × 6,
  C4001 radar 1 × M3 × 8, JD eyes 2 × M3 × 8 (upper) + 2 × M3 × 5 (lower)

Rear piece:

- 2 brass standoffs, **50 mm** each from the plate top to the boss (stack them, for example 25 + 25 or 40 + 10, M3
  male-female). Each one replaces the M3 × 6 in one of the plate's **rear ears** (x −51.6, y ±43): its male thread goes
  through the 3 mm ear into the deck standoff, which clamps the plate as the screw did. ⚠️ The deck standoffs' top thread
  may be M2.5, not M3 (`docs/subsystems/controller/driver-plate.md`): match whatever the ear screws thread into
- 2 × M3 × 12 pan-head screws down through the lid and boss (Ø3.4) into the standoff tops, about 4 mm of thread
- OLED: 2 × M2.5 × 6 into its standoffs. Unplug it before lifting the rear piece off

Fitting order: board screws first, with the shell upside down on the bench. Then fit the plate's rear standoffs and the
gasket, put the front piece on, then the rear piece (its walls over the front piece's lap flanges), and drive the four screws.
