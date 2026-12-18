# Motor shroud and bracket (printed, PETG)

A printed shroud that covers each N20 motor and also mounts it, replacing the stock U-strap clamp. It keeps dust,
hair and carpet fibres out of the gear train and motor, and sheds light splashes. It is **not** waterproof (see
[Protection level](#protection-level)).

Model: [`cad/wave_rover_cad/shroud.py`](../../../cad/wave_rover_cad/shroud.py), parameters in the `Shroud` group of
[`cad/wave_rover_cad/params.py`](../../../cad/wave_rover_cad/params.py). Build, check and export:
[`cad/shroud.py`](../../../cad/shroud.py). Print-ready files: [`cad/print/motor_shroud/`](../../../cad/print/motor_shroud/).

⚠️ **Designed from the CAD model, not yet test-printed.** Every fit below is computed against the parametric model
(vendor STL + N20 drawing). Print one hood and one clip, check the fit on the robot, then print the other three.

![installed](../../../cad/docs/shroud_installed.png)

| Hood + clip, inboard end: louvre vents | Cutaway with the motor |
|---|---|
| ![vents](../../../cad/docs/shroud_vents.png) | ![cutaway](../../../cad/docs/shroud_cutaway.png) |

## Why the gear train needs it

The stock GF12-N20 gearbox is an **open frame**: two plates with the gears exposed in a 5.1 mm gap between them.
The gearbox passes through the side-wall motor window, so that gap sits **outboard of the wall, between the wall and
the wheel** (|y| 37.5–42.6 mm, wall outside face at 38.0, wheel rim at 44.65). It is right next to the tyre, so this
is where the dust and hair that the tyre picks up get in. Inside the tub, the can's vent slots and the brush end cap
are the second entry point.

The third is **underneath**. The bottom plate has a 22.15 × 2.28 mm slot under each side wall for the wall's two
tabs (calipers, 2026-12-18), right below the gearbox. The tabs fill only its ends (|dx| 7.0–10.9 mm ⚠️: inner edge
taken from the measured window, outer edge from the STL), so its middle ≈14.0 mm is open from the floor to the gearbox's rear plate and the start of the gear gap. In the owner's photo
of the underside, gear teeth show through it. The hood and clip do not reach it, so the **slot plug** closes it.

## Parts (per motor; 4 sets for the rover)

| Part | What it does | Size (mm) | PETG mass |
|---|---|---|---|
| **Hood** | Bracket and cover. Flange screwed to the bottom plate; covers end cap, can and gearbox; thin sleeve through the wall window | 24.6 × 34.5 × 11.7 | ≈ 4.0 g |
| **Belly clip** | C channel that slides onto the sleeve outboard of the wall and closes the underside of the gear train where the bottom-plate ear ends (|y| 40.8) | 15.9 × 5.3 × 13.2 | ≈ 0.2 g |
| **Slot plug** | Closes the open middle of the wall-tab slot under the gearbox. Pressed in from below: a stem between the tabs, two crush ribs on each long face, a 0.6 mm lip under the plate. No screws; also fits with the stock clamp | 24.2 × 4.3 × 2.5 | ≈ 0.14 g |
| Screws | 4 × **M2 × 8** pan head, self-tapping for plastic (or M2 machine screws; they cut their own thread in PETG), from **below** through the existing plate holes | | |

All three parts are symmetric, so the same files fit all four corners. Encoder motors (DCGM-N20-12V-EN) need the
encoder variant of the hood (taller rear box, cable notch at the top); the clip is the same.

## How it works

```
 inboard                                                    wall          wheel
   |end wall| terminals | end cap | can            | gearbox  ||  gear gap  |front plate|
   [========== HOOD: roof 1.6, walls 1.6 ===========][= SLEEVE 0.6/0.8 through window =]
   [notch]               [== flange 24.6 wide, 4 x M2 from below ==]    [CLIP floor ]
  |y| 9.1                12.7  15.7  18.5        33.5  35.8   36-38      41.0      43.6 44.6
```

- **Mounting.** Four blind Ø1.7 pilot holes over the plate holes at x ±9.3 mm, |y| 20.1 and 28.9 (two of the three
  stock rows, `chassis.plate_holes`). Screws come up through the plate, so the roof has no holes. The flange has the
  same 24.6 mm footprint as the stock clamp and ends 0.2 mm short of the side wall.
- **Clamping.** Two 0.3 mm crush ribs on the ceiling over the can. With 0.1 mm top clearance they pinch the can
  by 0.2 mm when the screws pull the flange onto the plate. The stock clamp also holds the motor by friction.
- **Axial stop.** The channel over the can is rounded like the can (Ø12 with 10 mm flats). The gearbox plates are
  square 12 × 10, so their corners butt against it and the motor cannot slide inboard. The rounded lower corners
  also capture the can, so the motor slides into the hood from the sleeve end; it cannot be dropped in from below.
- **Sleeve.** 13.6 × 10.9 outside (0.6 mm side walls, 0.8 mm roof), through the wall's motor window. Measured on
  the rover (2026-12-18), the window leaves about 1.0 mm each side of the 12 mm gearbox and 1.5 mm above it, so the
  window is ≈14.0 × 11.5 (the vendor STL has 14.6 × 11.82). The sleeve leaves 0.2 mm per side and 0.6 mm above. It
  stops 1.0 mm short of the gearbox face: the wheel rim is only 0.05 mm beyond the face, so there is no room for an
  end plate. The sleeve overlaps half of the solid front plate, so the gear gap is fully covered.
- **Belly clip.** Lips over the sleeve roof, legs down its sides, and a 1.0 mm floor under the gearbox from
  |y| 41.0 to 43.6. Over the plate ear (|y| 38.3–41.0) it has only legs, kept 0.2 mm above the plate. It slides on
  from the outboard end, and the refitted wheel (1.05 mm away) stops it from coming off.
- **Air vents (inside the tub only).** Louvre slots in the rear chamber behind the motor, where the brushes,
  terminals and (on encoder motors) the encoder board are. Stock hood: 3 slots in each side wall and 3 each side of
  the wire notch in the end wall; the encoder hood is taller and gets more. Each slot is 1.0 mm wide and slants
  45° so its **outside opening is 1.5 mm lower than its inside opening**, and the two do not overlap. Drips and
  falling dust cannot run in, fibres are too thick to follow the bend, and there is no straight line of sight to the
  motor. They let warm air and brush dust out and stop condensation from being trapped. The roof and the sleeve
  have no vents. Settings: `shroud.vents`, `vent_h`, `vent_angle`, `vent_pitch`.
- **Slot plug.** Stem 13.7 × 2.08 × 1.9 mm, in the ≈14.0 mm gap between the wall tabs (0.15 mm per end) and the
  2.28 mm slot (0.1 per side). Two 0.15 mm crush ribs on each long face give 0.05 mm interference per side, which is
  what holds it. The stem stops 0.1 mm under the plate top, so it never lifts the motor, the hood or the stock clamp.
  The lip (24.2 × 4.3 × 0.6, 1 mm beyond the slot all round) also covers the slot ends beside the tabs, which stop
  0.42 mm short of the plate's underside. It costs 0.6 mm of ground clearance. Settings: `shroud.plug_*`;
  `shroud.plug=true` shows the plugs with the stock clamp in the full model.
- **Wires.** 5 × 3.5 mm notch at the bottom of the inboard end wall, with 2 mm behind the terminals for the solder
  joints. Encoder variant: an 11 × 3 mm notch at the top of the end wall, open at the top so the ZH1.5 cable drops in.

## Fit (computed, `cad/out/shroud/fit_check.json`)

| Against | Hood | Clip |
|---|---|---|
| Motor gear plates (top flat) | 0.1 | 0.15 |
| Gears (modelled tips) | 0.14 | 1.2 |
| Can | crush ribs only: 0.2 mm interference, by design | n/a |
| Side wall (window) | 0.2 (also 0.2 at the window sides) | 0.3 |
| Bottom plate | sits on it | 0.2 |
| Wheel rim web | 1.05 | 1.05 |
| Tyre | 15.8 | 16.1 |
| UPS module | ⚠️ overlaps (≈ 200 mm³) | n/a |

Slot plug: 0.22 mm³ overlap with the bottom plate (the four crush ribs, by design), 0.15 mm to the wall tabs,
0.1 mm to the gear plates above it, 0.1 mm to the hood, 0.58 mm to the clip.

The UPS overlap is a modelling problem, not a new one: the UPS position in the model is an estimate, and it
already overlaps the stock clamp in the same place ([`cad/docs/validation.md`](../../../cad/docs/validation.md)).
The hood uses the stock clamp's x footprint but reaches further inboard (to |y| 9.1 against 24.7). **Check the
space between the motor end caps and the UPS/cells on your robot before printing.**

## Printing (PETG)

| Setting | Value | Why |
|---|---|---|
| Orientation | **Hood: flange down, as installed. Clip: standing on its outboard face. Plug: lip down, stem up** (as exported) | No supports: the ceilings are 12.4 mm bridges, the 45° vent louvres are self-supporting, and the clip's legs build on top of the full C |
| Nozzle / layer | 0.4 mm / 0.2 mm | The sleeve's 0.6 mm side walls need Arachne (default in PrusaSlicer 2.6+, OrcaSlicer, Cura): check in the preview that each is one solid line, with no gap. Its 0.8 mm roof is 4 layers |
| Perimeters | 3 (the sleeve side walls get 1–2 thin lines) | Solid walls around the screw pilots |
| Infill | 40 % gyrid or more | Flange stiffness |
| Temperature | Filament maker's values (PETG typically 230–245 °C nozzle, 75–85 °C bed) | |
| Elephant-foot compensation | 0.15–0.2 mm | The sleeve has only 0.2 mm per side in the window. The model also chamfers the bottom edges by 0.4 mm |
| Supports | None | |
| Dry filament | Yes | Wet PETG strings and gives weak, porous walls |

Print one set first and check: motor slides in with light friction, the sleeve passes the window, the clip slides
on without force. If the fit is tight or loose, change `shroud.clr`, `shroud.top_clr`, `shroud.crush_rib` or
`shroud.clip_clr` and rebuild (below).

## Installing

1. Remove the wheel and the stock clamp, and take the motor out. ⚠️ The stock clamp screw size and direction are
   not documented; the plate holes are Ø2.29 (M2 clearance).
2. Solder the motor wires first if they are not already attached.
3. Slide the motor into the hood **from the sleeve end, terminals first**, until the gearbox's rear plate stops
   against the rounded channel. Lead the wires out through the bottom opening and the notch in the end wall.
4. From inside the tub, push the sleeve out through the wall's motor window and set the flange flat on the
   bottom plate, pilots over the plate holes.
5. Fit 4 × M2 × 8 from below. Tighten until snug and stop: PETG threads strip if overtightened.
6. Slide the belly clip onto the sleeve from the outboard end until it meets the wall.
7. Press a slot plug into the wall-tab slot under the gearbox, from below, until the lip sits flat on the plate.
   It needs no screws and can go in at any time, wheel on or off, with the stock clamp too. If it falls out, add a
   drop of glue under the lip; if it will not go in, sand the ribs.
8. Refit the wheel (thread-locker on the hub nut, see [known issues](../../known-issues.md)). Spin it by hand:
   nothing should rub.
9. For moisture, seal the wire notch (stock: bottom of the end wall; encoder: top) with a dab of **neutral-cure** silicone or hot glue. Acetoxy ("vinegar smell")
   silicone gives off acetic acid, which corrodes copper and motor brushes.

## Protection level

| Threat | Covered? |
|---|---|
| Dust, sand, hair and carpet fibres reaching the gear train | Yes: sleeve on top and sides, clip underneath, wall and plate behind, slot plug in the plate below the gearbox |
| Fibres wrapping round the output shaft | Partly: the 1 mm gap between sleeve and rim remains, and the shaft enters the hub there. Clean it occasionally |
| Dust reaching the can vents and brushes | Yes: hood on top, sides and end; the plate underneath. The air vents are slanted louvres inside the tub, with no straight path in. For a very dusty site, glue a strip of fine nylon mesh over them on the inside, or build with `--set shroud.vents=false` |
| Drips, splashes, damp floors | Yes, light. The roof and sleeve shed water; seal the wire notch |
| Driving through puddles, rain, hosing down | **No.** The shaft bushing and the clearance gaps are open. The rest of the rover (driver board, UPS) is not sealed either |

The front-plate shaft bushing is the one opening left. A small amount of light grease on the bushing face keeps
dust from working into it.

## Rebuilding or changing it

```powershell
python cad/shroud.py --render
```

```powershell
python cad/shroud.py --render --set drivetrain.encoder=true --out cad/out/shroud_encoder
```

```powershell
python cad/build.py --set shroud.enabled=true --render
```

`cad/shroud.py` writes the print-ready STLs and STEP to `cad/out/shroud/`, plus `fit_check.json` (overlap and
minimum gap against every nearby part) and renders. `--set` takes any parameter, e.g. `--set shroud.clr=0.25`.
The last command shows the shroud in the full rover model instead of the stock clamps.
