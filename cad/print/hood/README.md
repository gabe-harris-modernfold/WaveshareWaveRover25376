# Sensor hood: print-ready files

The sealed two-piece hood over the deck, for the current build: driver plate on the deck standoffs, no expansion
plate, no DFR0969, no LiDAR. It carries the six I²C boards: in the front piece the SEN0628 ToF, AMG8833, AS7341,
C4001 radar and JD eyes; in the rear piece the OLED. Exported 2026-12-20 by `python cad/tools/hood_print.py`
(config `cad/config/hood_driver_plate.yaml`; sizes, volumes and fixings in `report.json`), re-exported 2026-12-21 after
the first print, and again the same day with every roof screw going in from below, the LiDAR opening closed, and the
rear piece sliding in under the front piece's rim with no screws of its own (all below). Design notes:
[cad/README.md](../../README.md) ("Hood sensors") and `cad/wave_rover_cad/hood_sensors.py`, `stack.py`.

⚠️ Printed once (2026-12-21, the earlier files): it warped, needed support at the bottom, and the seam lap snapped off
while the supports came out. These files fix all three (next section) but are not yet reprinted. Fit-checked in CAD
against the driver plate, driver board, I²C board and Pi Zero (room kept for the host, now an Orange Pi Zero 2W with the same outline; not fitted yet, recheck its part heights ⚠️).

| File | Print | What it is |
|---|---|---|
| `hood_front.stl` | 1 | Front piece: the five front sensor mounts and windows, the eye bump, the two roof-screw bosses, the lap flanges that slide inside the rear piece, the rim running 12 mm back past the seam over the rear piece's |
| `hood_rear.stl` | 1 | Rear piece: the OLED window and standoffs, no screws: its rim is set in for 12 mm behind the seam and slides under the front piece's |
| `roof_spacers.stl` | 1 (2 rings) | 6 × 1.5 mm spacer rings, Ø3.4 hole: one in the gasket's hole under each roof-screw boss |
| `*.step` | | Solids, for editing in other CAD tools |
| `preview.png` | | Both pieces, the rear one pulled back 25 mm to show the seam and the set-in rim |
| `eye_shades.png` | | The sun hoods round the eyes: from the front corner, ahead and the side |
| `bezels.png` | | The frames round the windows and the speaker grille: front, right side, rear (drawn before the eye sun hoods) |
| `fix_2026-12-21.png` | | Before / after the first-print fixes: the seam under the lid, the nose's bottom on the bed |

Both are in rover coordinates as they sit on it, gasket face at z = 0, nothing below it: x forward, y to the rover's left.

| Piece | Size (x × y × z) | Volume (solid PETG) |
|---|---|---|
| Front | 80.4 × 136.0 × 89.1 mm (x −12.0 to 68.4) | 49.8 cm³, about 63 g |
| Rear | 69.2 × 136.0 × 72.5 mm (the OLED frame stands 0.6 behind the wall) | 34.7 cm³, about 44 g |

## Printing

PETG, 0.4 mm nozzle, 0.2 mm layers. The whole shell is one 1.2 mm skin (3 lines of 0.4), so set 3 perimeters
and let the walls print solid.

- **Orientation: as exported, gasket face on the bed**, both pieces. The whole bottom is one flat face now: the
  6 mm gasket land and the rim's lip lie on the bed (first layer about 2,420 mm² front, 2,160 rear). That keeps the
  sealing face flat and the outside clean. The lid prints over supports: use **supports from the build plate only** (tree
  supports work well). Inside, they reach the lid, the lid lap and the sensor bosses higher up, through the open bottom.
  Nothing in the bottom 5 mm needs support. Lid-down does not work for the front piece, because the eye bump and
  its sun hoods stand 16.6 mm above the lid.
- PETG warps on a thin first layer: if the corners still lift, add a 5 mm brim (outer only) and print the first layer slower.
- Pull the supports away from under the lid lap toward the seam, not down: that bends the lap along its root, not off it.
- The sensor windows are flared to each sensor's field of view. The ToF and AMG8833 windows lean 15° up (see below):
  check the slicer has not bridged over them.
- The front piece's lap flanges (6 mm wide, 2.0 thick, just behind the seam) must slide inside the rear piece's walls
  with 0.2 mm to spare ⚠️. If the joint is tight, sand the flanges, not the rear walls.

## Sun hoods round the eyes, pit grid gone (2026-12-23)

The owner asked for the 3 × 3 pit grid behind the eyes to go, and for a hood round each LED matrix, shaped like a
monitor's sun hood, so the eyes look brighter (`sensors.eye_pocket`, `eye_shade`; `eye_shades()` in
`hood_sensors.py`; [eye_shades.png](eye_shades.png)). Not printed yet ⚠️.

- **One smooth 0.6 mm skin per eye**, with one open 20 × 20 mm chamber behind it. The LEDs of an eye now blend into
  each other ⚠️; a solid wall still keeps the two eyes' light apart.
- **A hood round each eye**: flat top, two cheeks that cut back towards the bottom, open below. 12 mm deep (first drawn at
  18, the owner wanted them shallower), 1.6 mm walls, the two top corners rounded to a 5 mm radius,
  21 mm wide inside. Part of the front piece, so only that piece needs reprinting.
- **It stands square to the face**, which looks 41.7° up. Checked in CAD: light from straight above reaches about a
  third of the eye (none at 18 mm deep), light 60° up from ahead about 85 %. Seen from straight ahead, the hood hides nothing from a
  viewer less than 41.7° above the eyes. From 45° to the side a cheek hides a little under half of an eye.
- **Printing:** the underside of the top rises at 41.7° from the bed, a little flatter than 45°. Set the slicer's
  support threshold to 40° so it leaves the hoods alone ⚠️ untested.
- `eye_shade: [0, 5, 10.5, 1.6, 5]` (depth 0) in the config takes them off.

## Wider rim foot on the bed (2026-12-21)

The reprint's side rims stood on too little PETG: the 45° skirt and its lip put only a 1.7 mm strip on the bed, so they
lifted. The owner asked for 2.5 times as much (`stack.rim_foot`, `rim()` in `stack.py`).

- **A flat foot, 4.9 mm wide and 1.2 thick, under the rim's outer edge** all round, inside the skirt. It is hidden
  under the skirt on the rover and stands 1.5 mm over the roof, clear of everything on it.
- Bed contact of the side rims, measured on the solids: front 161 → 401 mm² (2.5×), rear 142 → 381 mm² (2.7×). The
  whole first layer: front 1,916 → 2,431 mm², rear 1,668 → 2,157 mm².
- At the slide joint the foot belongs to the rear piece's set-in rim. The front piece's rim over it has no foot,
  or it would block the slide. Clash check: no contact between the pieces at any point of the 14 mm slide, nor with
  any other part.
- `rim_foot: [0, 0]` in the config takes it off.

## Frames round the openings (2026-12-21)

The owner asked for a slight rim round the holes, for a more finished look (`sensors.win_bezel`, `bezels()` in
`hood_sensors.py`; [bezels.png](bezels.png)).

- **A raised frame round every opening**: the ToF, AMG8833 and AS7341 windows on the front, the OLED window on the
  back, and one ring round the whole speaker grille (a 1 mm land outside its holes). Each frame is 1.6 mm wide on the
  wall and stands 0.6 mm proud. Its outer edge is chamfered 45°, and its inner edge carries on the window's flare.
- The AMG8833 and AS7341 windows reach the front corners: their frames follow the wall round the curve.
- Printed gasket face down, the walls are vertical and each frame is a 0.6 mm step with a 45° underside: no supports.
- `win_bezel: [0, 0]` in the config takes them off.

## Rear piece slides in, no rear screws (2026-12-21)

The owner asked for the rear piece's screw bosses to go and for it to slide into the front piece at the bottom,
using the rim's 45° shape as a press fit (`stack.rear_fix: slide`, `stack.rear_slide`).

- **The front piece's rim runs on 12 mm behind the seam**, along both sides, over the rear piece's rim. For those
  12 mm the rear piece's rim is set in by the rim's thickness (1.2 mm, normal to the 45° skirt), so its skirt lies
  under the front's. The outside is flush; the step sits at x −12.
- **To fit it**, set the rear piece on the roof 12 mm behind its place and push it forward. Its walls go over the lap
  flanges, its lid over the lid lap, and its set-in rim slides under the front's until the seams meet. The front's
  45° skirt then holds it down and in. To take it off, pull it straight back.
- **The fit is line to line** (`rear_slide` gap 0). FDM prints come out slightly fat, so that should be a press fit ⚠️
  untested. If it will not go, set the gap to 0.1 and reprint the rear piece, or sand the set-in skirt. If it is loose, use −0.05.
- **The rear roof-screw bosses and their ribs are gone**, and so are the two rear screws and spacer rings. The tub web's rear
  corner holes stay as they are, and the stock screws can go back in them.
- The front piece's overhang stands 0.2 mm off the rear wall, so only the skirts bear. It prints on the bed by its lip
  and rises at 45° like the rest of the rim, joined to the front piece at the seam.
- ⚠️ **Gasket under the rear piece:** nothing clamps it now. On 3 mm foam the rear piece would ride up at its back end
  while the front rim holds its front end down. Under the rear piece, use foam about 1.5 mm thick, or a thinner
  gasket that the rear piece's own weight closes.
- Fit check: the slide path (the rear piece pulled back 0 to 14 mm) is clear of everything.

## Eye bump's back face thickened (2026-12-21)

The slicer dropped the wall at the back of the eye bump, where it comes down to the lid, and showed the bosses and
light pockets through the gap (owner's slicer screenshot).

- **Why:** the board's pocket ends square to the nose slope, which is steeper than the 45° back face. The two closed on
  each other towards the lid, down to about 0.1 mm at the lid and 0.3 to 0.6 mm above it.
- **Fix:** the back face moves out until the wall over the whole pocket end is the bump's 1.2 mm
  (`_eye_top_cut` in `hood_sensors.py`). The bump's top edge now has a 1 mm flat, and the piece is 0.1 mm taller.
- The 0.6 mm skins over the eye LEDs are meant to be thin, so the light shows through. In the slicer they may show as a
  single wall.

## Slide-in holders trimmed (2026-12-21)

- **AMG8833 (front wall, rover's left, low): card rails removed.** Its two M2.5 × 8 screws into the posts hold it on
  their own (`sensors.amg_rails`, true brings the rails back). [Render](../../docs/render_amg_mount_no_rails.png)
- **C4001 radar (left wall, behind the slope): the L channel's bottom ledge removed.** The side-wall channel stays, and
  its closed bottom end carries the board's outer corner; the M3 above the top edge still clamps it
  (`sensors.radar_ledge`). [Render](../../docs/render_radar_channel_no_ledge.png)

## LiDAR opening closed (2026-12-21)

The owner asked to close the lid's LiDAR opening until the LiDAR is bought (`stack.lidar_hole: false` in the config).

- **The lid is whole**, 1.2 mm like the rest. The front piece's lap under the lid now runs the full width of the seam,
  where it used to stop at the opening. The cross-section just behind the seam grows from 335 to 470 mm².
- **The eye bump's back face is closed too.** It was cut back to clear the opening's front edge, which would have left a
  hole over the lid.
- **No lid plug.** The OLED goes back on the rear wall's standoffs, behind the window there.
- **To bring the opening back** when the LiDAR arrives, set `stack.lidar_hole: true` and run `hood_print.py`. The
  opening, the LiDAR mount and the lid plug all return as before. The files with the opening are also in git, in the
  commits before this change.

## Roof screws from below, no rear standoffs (2026-12-21)

The owner asked for no screws from above and for the rear standoffs to go.

- **All four roof screws go up from inside the shell**, through the tub web and the roof into a blind Ø2.5 pilot,
  9 mm deep, in each boss (`stack.screws_from` "below"). The lid has no screwdriver holes now, so the hood has four
  fewer openings to seal. The eye bump has lost the sleeves that kept the front pair's driver paths open.
- **The rear piece takes the two rear roof screws again** (dropped later the same day: it slides in, above), in place of the 50 mm standoffs on the plate's rear ears.
  Those screws sit under the driver plate, so the rear bosses stop 0.5 mm short of its underside (12.7 mm above the
  roof, not 14). A vertical rib ties each one to the rear wall, in place of the 45° corbel that would have risen into
  the plate. The rear wall stays back at x −68.6, and the OLED stays at its raised height.
- **The plate's rear ears get their M3 × 6 back.** No standoffs are needed.
- Fit check: clear of everything, both pieces. The only new overhang is the top of each blind pilot (Ø2.5).

## What changed after the first print (2026-12-21)

- **Flat bottom.** The boss spigots stood 1.5 mm below the gasket face and the rim's drip lip 1.2 mm, so the front piece
  touched the bed on just the two spigots (45 mm²), the rest of the rim warped, and the gasket land printed in the air
  on supports. Now nothing is below the gasket face: the spigots are gone (the spacer rings do their job, setting the foam's
  compression) and the drip lip ends level with the face, 1.5 mm above the roof.
- **No supports at the bottom.** The AMG8833 rails ended 0.5 mm above the bed, the AS7341 shelf 1.8 mm and the ToF's
  lower screw posts 4.9 mm: each now stands on a block down to the bed.
- **Stronger seam.** The flange under the lid stood 0.2 mm behind its root, so along its length it was not joined to
  the front piece at all: it hung on the two wall flanges at its ends. Now it is one piece with its root. The lap flanges are 2.0 mm thick (were 1.2) and fused into the front piece 6 mm along the walls and
  10 mm under the lid (were 3 mm; the lid one tapers 45° into the lid). The wall flanges' lower ends rise 45°, so they need
  no support. Cross-section just behind the seam: 335 mm², was 205.

## What changed from the earlier hood (2026-12-20)

- **ToF and AMG8833 lean back 15°** so they look 15° up. Level, the lower half of each 60° view was floor. Once this
  hood is on, set `"tof_pitch_deg": 15` in the Deck's `deck.json`.
- **Rear piece reworked for the driver plate.** The rear wall moved back 2.1 mm (outer face x −68.6, 0.4 mm behind
  the plate's rear end). The roof's flat ends at about −68.4, so the wall's outer 0.2 mm and the gasket's back edge
  overhang it ⚠️. The two rear roof screws were dropped for two standoffs on the plate's rear ears. Those standoffs
  were dropped again on 2026-12-21 (above). The OLED moved up 6.5 mm to clear the Pi.
- **The LiDAR opening in the lid was kept** (owner's choice then), open, with no LiDAR mount fitted. It was about
  61 × 61 mm, centred on the seam (x −30.4..30.4, y ±30.5). `lid_plug.stl` filled it and carried the OLED. Closed on
  2026-12-21 (above).
- The lap flanges were loose in the model (0.2 mm off everything); they now grow out of the front piece.

## Lid plug: not used while the lid is closed

The lid plug filled the LiDAR opening and held the OLED flat, display up. With the opening closed there is nothing
for it to fill, so it is no longer exported. Its design is still in `cad/wave_rover_cad/lid_plug.py` (settings
`LidPlug` in `params.py`). `hood_print.py` writes `lid_plug.stl` again as soon as `stack.lidar_hole` is true, and the
last exported files are in git. For now the OLED goes on the rear wall's standoffs, behind its window.

## Hardware

Roof screws, front piece only (x 61.725, y ±28; the rear piece slides in under the front's rim):

- 2 × M3 × 12 pan-head screws, **up from under the roof**: through the tub web, the roof's Ø3.2 corner hole and the
  spacer ring, self-tapping about 6.5 mm into the boss's blind Ø2.5 pilot ⚠️ (length from 2 tub web + 2 deck + 1.5
  spacer). Up to M3 × 14 still stops short of the pilot's 9 mm depth.
- **Drill the tub web's two front corner holes out to Ø3.4 first.** They are Ø2.39 (`geometry/dimensions.md`), made for the
  stock screws to thread into from above. If a screw threads into the web and the boss both, it clamps nothing: the
  head has to pull the web, roof and spacer up against the boss. These screws also take over from the stock ones in
  holding the deck to the tub web.
- Closed-cell foam gasket tape on the roof under the wall and foot: 6 mm land, 3.0 free, 1.5 compressed ⚠️. The model's
  gasket outline follows the rear wall. Under the rear piece use thinner foam (above). Cut a Ø6.4 hole in it at each of the two screws and drop a spacer ring
  (`roof_spacers.stl`) into it: the screw goes through the ring, which stops the foam crushing past 1.5 mm

Front piece:

- Sensor screws, pan heads self-tapping into printed pilots: ToF 4 × M3 × 6, AMG8833 2 × M2.5 × 8, AS7341 1 × M2.5 × 6,
  C4001 radar 1 × M3 × 8, JD eyes 2 × M3 × 8 (upper) + 2 × M3 × 5 (lower)
- DFR0760 speech module, right side wall over the I²C board's input plug: 4 × M3 × 6 from inside into the 6.24 mm
  bosses, speaker face to the wall (the grille), Gravity socket to the rear. Set its I2C/UART switch to I2C first: it
  faces the wall once fitted. Its cable runs back past the seam, so unplug it before lifting the front piece off
  ([outside](../../docs/render_speech_mount_outside.png), [inside](../../docs/render_speech_mount_inside.png)).
  The socket's rear 3 mm stands in the seam root strip, so a 0.3 mm relief is cut there; the root keeps full depth
  from the seam to x 2.8. The plug clears the seam lap by only 0.14 mm ⚠️: if it rubs, dress the cable inward

Rear piece:

- OLED: 2 × M2.5 × 6 into its standoffs. Unplug it before lifting the rear piece off
- No screws: it slides forward under the front piece's rim (above).
- The driver plate's rear ears keep their M3 × 6. No standoffs are needed.

Fitting order: you need to reach under the roof, so do this with the shell off the tub. First fit the board screws,
the sensors in both pieces, the gasket and the two spacer rings. Put the front piece on, hold it down, turn the shell
over and drive the two screws up from below. Then set the rear piece on the roof 12 mm behind its place and push it
forward until the seams meet: its walls go over the front piece's lap flanges and its rim under the front's.
