# Parametric CAD model (CadQuery)

A parametric model of the WAVE ROVER, rebuilt from the vendor files in [`geometry/`](../geometry/README.md):
the vendor STL (sectioned to get every sheet-metal plane), the chassis and expansion-plate DXFs, the vendor
dimension drawing and the N20 motor drawing. Every number lives in
[`wave_rover_cad/params.py`](wave_rover_cad/params.py), with its source next to it; estimates are marked ⚠️.

![iso](docs/render_iso.png)

## Quick start

Needs Python 3.10+, `cadquery` (2.4+), `trimesh`, `numpy`, `scipy`, `Pillow`, `pyyaml`. `validate.py` also needs `rtree`.

```powershell
python cad/build.py --render
```

```powershell
python cad/build.py --set payload.expansion_plate=true --set payload.pi_zero=true --glb --urdf
```

```powershell
python cad/validate.py
```

```powershell
python cad/tools/measure_vendor.py
```

```powershell
python cad/explode.py
```

`explode.py` moves each part along its assembly direction: the shell lifts, the walls and wheels move out and the
bottom plate drops. It writes `out/render_exploded_iso.png` and an interactive viewer, `out/viewer/` (three.js,
with an explode slider, view buttons, group toggles and part names on hover). `--factor` sets how far the still
render is exploded. Serve the viewer folder, then open http://localhost:8765:

```powershell
python -m http.server 8765 --directory cad/out/viewer
```

`measure_vendor.py` prints every hole, slot and notch of the vendor STL's aluminium panels (section at
mid-thickness, circle fit). With `--outlines` it regenerates [`outlines.py`](wave_rover_cad/outlines.py).

Outputs go to `cad/out/` (git-ignored):

| File | Content |
|---|---|
| `wave_rover.step` | Coloured STEP assembly, one named body per part. Opens in FreeCAD, Fusion 360, Onshape |
| `stl/<part>.stl` | One STL per part |
| `wave_rover.glb` | (`--glb`) coloured mesh for web viewers (metres, Y up) |
| `urdf/chassis.stl`, `urdf/wheel.stl` | (`--urdf`) meshes for `wave_rover_description`, in `base_link` / wheel frame, mm (use `scale="0.001 0.001 0.001"`) |
| `summary.json` | All parameters, derived datums, mass estimate, whether the vendor STEP boards were used |
| `render_<view>.png` | (`--render`) previews: `iso`, `iso_rear`, `front`, `side`, `top` |

## Frame

`base_footprint`, REP-103: **x forward, y left, z up**, origin on the ground under the chassis centre, millimetres.
The antenna end is the **rear**. `base_link` is the same frame at axle height (`wheels.axle_height` = 40.7 mm).
The vendor STL maps in as `x = -y_stl`, `y = x_stl`, `z = z_stl + 35.8`.

## Changing parameters

Edit the defaults in `params.py`, or override at build time with `--set group.name=value` (repeatable), or with a
YAML file (`--config file.yaml`):

```yaml
wheels:
  track: 125.0          # firmware TRACK_WIDTH instead of the vendor-STL 129.9 (the motors move with the wheels)
payload:
  expansion_plate: true
  ep_standoff: 25.0
drivetrain:
  encoder: true         # DCGM-N20-12V-EN-200RPM Hall-encoder motors
```

Main groups:

| Group | Drives |
|---|---|
| `wheels` | tyre OD/width/tread/lug count, rim, beadlock bolts, spokes, **wheelbase**, **track** |
| `chassis` | sheet thickness, deck height/size, end-cap cut-outs, nose legs, side skirts, ground clearance, tub, side-wall profile, windows and slots, tub web, bottom plate and flanges, every hole (deck, web, rear panel, legs, flanges, bottom plate) |
| `drivetrain` | N20 motor (gear plates, posts, gear spindles, can, end cap, D-shaft, optional encoder), motor clamps |
| `shroud` | printed PETG motor shroud / bracket (hood + belly clip); `shroud.enabled=true` shows it instead of the stock clamps |
| `electronics` | driver board / UPS (vendor STEP or simple boxes), header, rear panel, antenna |
| `payload` | expansion plate (on/off, standoff height), Raspberry Pi Zero 2 W (on/off) |

Parts are positioned from the parameters, so they follow when the parameters change. For example, a new
`deck_height` moves the shell, skirts, wall tops, web, board standoffs, header, Pi and plate. A new `wheelbase`
moves the wheels, motors, clamps, wall tabs and motor windows, bottom-plate slots, holes and ears. Up to about
103 mm fits: beyond that the clamps reach the bottom-plate flange bends. The nose follows the bottom plate
(`bottom_flat_length`) and the deck: the flanges are screwed flat onto the nose legs, so body length (183.08) is
derived.

## What is modelled

| Part | Model | Source |
|---|---|---|
| Upper shell | Deck with 4 × Ø3.2, 4 × Ø2.05, the opening for the top window (measured outline) and edge relief notches. 45° end caps with the measured cut-out outline, nose bend r = 2, nose legs with chamfers and 2 × Ø2.39, rear-panel holes (Ø7.98 switch, Ø11.98 DC jack, three D-holes 6.6/5.88) | STL sections, DXF |
| Top window | Tinted acrylic, 2 mm, flush in the deck opening, 0.1 mm clearance (⚠️). 6 × Ø2.6 countersunk 90° to Ø4.6 (driver-board screws), 40-pin header slot 51.41 × 5.44 | Photos, DWG top view, STL |
| Side skirts | 45° fold with r = 2 bends, ends cut on the two measured planes, relief notches | STL sections |
| Side walls | Chin and nose edge, tabs either side of each motor window (through the bottom-plate slots), driver-board window with r 1.6 corners, two dog-bone slots, two filleted 45° nose slots, relief notch, r = 2 top corner | STL sections |
| Tub web | Top web joining the walls under the deck (front and rear piece, measured outline), 4 × Ø2.4, 6 × Ø2.6 | STL section z 85.5 |
| Bottom plate | Flat plate with ears under the gearboxes (81.6 overall), 24 × Ø2.29, 4 wall-tab slots 22.2 × 2.4, 45° end flanges with chamfers, tab and 2 slots 8.4 × 3.2 | STL, DWG 81.60 |
| Wheels | Tyre with staggered lugs, beadlock rim (10 × Ø3.3 on PCD 45), 5 spokes, hex coupler | STL, DXF hub |
| Motors | N20 per wheel: front/rear gear plates with 2 × M1.6, two posts, three-spindle gear train, Ø4 × 0.8 boss, Ø3 D-shaft (2.5 across the flat), can with crimp groove and vents, end cap, solder tabs; optional Hall encoder (Ø9.2 magnet, 18.5 mm PCB, ZH1.5 connector) | STL, N20 drawing |
| Motor clamps | U strap over each motor, lip into the wall's motor window, screws on the bottom-plate holes | STL |
| Motor shroud (optional) | Printed hood (bracket + cover, sleeve through the wall window) and belly clip. Print with `python cad/shroud.py`; see [motor-shroud.md](../docs/subsystems/drivetrain/motor-shroud.md) | design |
| Driver board | Vendor STEP turned components-down on 10 mm standoffs (fallback: simple board) | `geometry/driver-board/*.step`, STL |
| UPS Module 3S | Vendor STEP, cells down on an insulating sheet. ⚠️ **position estimated**: the vendor STL has no UPS | `geometry/ups-module/*.step` |
| Rear panel | Antenna (axis fitted to the STL), power switch, DC jack, two LEDs | STL |
| Expansion plate | Full outline, holes, slots, arc slots and flange from the EP DXF, on hex standoffs. ⚠️ standoff height | EP DXF |
| Pi Zero 2 W | Upside down on the 40-pin header. ⚠️ header gap | `docs/guides/raspberry-pi-setup.md` |

## Accuracy

`validate.py` does four checks. Results are in [`docs/validation.md`](docs/validation.md).
1. **Surface distance in both directions** between the vendor STL and the model. Sheet metal and window: p90 0.02 mm, p99 0.18 mm.
2. **Every hole and cut-out** in each aluminium panel, compared at mid-thickness. 78 features match, worst position
   0.026 mm, worst size 0.010 mm. Missing and extra features fail the check.
3. **Envelope** against the vendor drawing.
4. **All-pairs interference.** Nothing overlaps except the estimated UPS (⚠️).

How the sheet metal is modelled:
- 2 mm sheet with sharp inside corners and an outside bend radius of t, as in the vendor STL. The 90° bends are rounded;
  the 45° bends are left sharp (0.17 mm error).
- Edges on the 45° panels are cut square to the panel, not vertical.

Simplifications: the tread is blocks, not the vendor pattern, and the open gear train is plausible but not
tooth-accurate.

## Findings from building it

- **33.70 mm is ground clearance, not chassis height.** The vendor dimension drawing puts 33.70 between the
  ground and the bottom of the tub. The STL agrees (33.8). The deck is 88.5 mm above the ground.
- **Wheel track in the vendor STL is 129.9 mm,** not the firmware's `TRACK_WIDTH` = 125 mm. Overall width over the
  tyres is 172.4 (STL and RaspRover drawing), and 172.4 − 42.5 = 129.9. The product page's 168 mm does not
  match either. Parameter `wheels.track`.
- **Stock gearbox is 11.1 mm long** (2 + 5.1 + 4 mm plates and gap) in the vendor STL, against 9.03 mm on the
  encoder motor's drawing. The output shaft is Ø3 D-cut on both.
- **The top window is fused into the deck in the vendor STL.** The tinted acrylic window over the driver board
  (product photos, DWG top view) is the same body as the aluminium. Only a ring of internal faces marks its edge,
  so the deck looks continuous. The model makes it a separate part. The driver-board screws go through the acrylic,
  in Ø2.6 holes countersunk to Ø4.6 (the DXF's concentric 2.5 / 2.6 / 4.6 circles).
- **The bottom plate is flat, with ears to ±40.8 under the gearboxes.** The 81.6 mm "tub width" in the drawing is
  across these ears; there are no bent-up motor tabs. A top web joins the side walls under the deck.
- **The vendor STL clashes with itself.** The motors are 0.2 mm into the bottom plate, and the wall corners reach
  into the end-cap bends. The model sets clearance 33.7 (drawing), deck 88.44 and tyre OD 81.4 so that the motor
  sits on the plate.
