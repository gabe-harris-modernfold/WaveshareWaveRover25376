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

The DFRobot DFR0969 2-way 18650 holder goes on the roof with its own switch. All its dimensions are in the `holder` group
of `params.py` (`BatteryHolder`) and the placement is in `payload.dfr0969_*`:

```powershell
python cad/build.py --set payload.dfr0969=true --set payload.pi_zero=true --render
python cad/explode.py --set payload.dfr0969=true --set payload.pi_zero=true
```

| Parameter | Default | Meaning |
|---|---|---|
| `payload.dfr0969_x`, `_y` | 0, 0 | Board centre on the roof (base_footprint, mm) |
| `payload.dfr0969_yaw` | 90 | 0 = long side along x (the four holes then fall in the top-window opening, over acrylic, with nothing to screw into). 90 = cells across the rover, holes at y = ±47.75 on the aluminium strips either side of the window. USB-A end faces left, charge ports face the rear |
| `payload.dfr0969_standoff` | 15 ⚠️ | Deck top to the underside of the acrylic base. The Pi Zero top is 11.5 mm above the deck, so keep at least 13 |
| `payload.dfr0969_cells` | true | Draw the two 18650 cells |

`battery_holder.roof_check(p)` reports whether each hole is over aluminium. With the defaults the module's top is 46.9 mm above
the deck (135.3 mm above the ground) and the part weighs about 163 g with cells (⚠️ density estimate). 
With the expansion plate fitted as well (`payload.expansion_plate=true`, and `payload.dfr0969_on_plate`, on by default), the holder
moves off the roof onto the plate: long side along x (the 48 mm board fits only that way inside the plate's 60.4 mm body),
centred on the plate's flat body. By default it stands on the printed **carrier** (`stack.carrier`, blue): a 3 mm PETG frame
bolted through the plate's existing Ø3.2 pair and front slots, with four 8 mm printed posts and M3 heat-set inserts in
place of the brass posts and acrylic base. That leaves 4.7 mm under the USB-C socket and puts the cells' top 33 mm above
the plate (153.4 mm above the ground). None of the plate's holes match the holder's 95.5 × 33 pattern, which is why the
carrier exists. Without it (`stack.carrier=false`) the PCB stands on posts straight off the plate
(`payload.dfr0969_plate_post_h`, 12 mm ⚠️), and you have to drill four Ø3.2 holes. Two of those land on the edges of the
plate's rear cut-outs.

**Driver plate** (the owner's current build, 2026-12-19; `driver_plate` group, `DriverPlate`): a printed PETG plate on the
four 13.21 mm brass standoffs in the deck's expansion-plate holes, in place of the expansion plate. It carries the General
Driver components down (headers up, Pi Zero on the host header as stock) and the I²C expansion board right in front of it,
1.1 mm ahead of the board's front-edge USB-C ports, slid right to keep the ESP32 USB-C (beside the TF slot) free. `python cad/driver_plate.py --config cad/config/driver_plate.yaml
--render` exports the print-ready plate and checks the fit. See
[driver-plate.md](../docs/subsystems/controller/driver-plate.md).

**Payload stack** (the earlier layout, with the DFR0969 and the LiDAR): expansion plate, the DFR0969 on a printed carrier that bolts through the plate's
existing holes (no drilling), and the D500 on top, over the rotation centre. All of it sits under a sealed printed hood
whose ceiling is the LiDAR deck. The hood is in two pieces split at x 0; the LiDAR stays with the front piece, so the
rear lifts off on its own. Each piece stands on a foam gasket on the roof and is held by two captive M3s in the roof's
corner holes, with solid walls (wall windows optional, `stack.wrap_windows`). Everything is in the `stack` group (`Stack`), and
`cad/config/payload_stack.yaml` turns it all on. `cad/lidar.py` exports the printed parts and reports the cell-to-lid gap,
interference, scan shadows, centre of mass and tip angles. `cad/tools/stack_drawing.py` draws the plan and two sections.

**Hood sensors** (box hood only, `sensors` group, `HoodSensors`; `wave_rover_cad/hood_sensors.py`). Five of the six I²C boards
mount in the hood's front piece, around the expansion plate's front flange as it is mounted; the OLED is in the rear piece.
Every window and the speaker grille has a raised frame on the outside, 1.6 wide and 0.6 proud with a 45° outer edge
(`sensors.win_bezel`, owner 2026-12-21):

- **SEN0628 ToF:** at the centre of the front wall, upside down, on four M3 bosses, behind a flared probe window. Its plug and
  cable go back through the flange's camera opening. Flip its zones in software. **Leaned back 15°** (`sensors.tof_tilt`,
  2026-12-20): level, its four lower rows all read floor. It turns about the bottom hole row, so the chip stays 96.3 up
  and the lower bosses are unchanged; the upper bosses grow to reach the wall and the window follows the tilted view.
  With the driver plate (the current build) nothing clashes; on the old expansion plate the tilted board's top and its
  upper screw heads run into the plate flange, so set `sensors.tof_tilt=0` for that build. Tell Rover Deck with
  `"tof_pitch_deg": 15` in `deck.json` once this hood is on.
- **AMG8833:** on the rover's left, behind a flared round window over the lens. Two M2.5 screws go through its Ø3
  holes into posts from the wall and hold it on their own: the card rails it slid into are gone (owner 2026-12-21,
  `sensors.amg_rails`; true brings them back with their head counterbores). **Leaned back 15°**
  (`sensors.amg_tilt`, 2026-12-20, same reason as the ToF). It turns about its bottom edge, which stays 0.28 off the
  hood's front leg as before (turned about the lens, the bottom edge came forward into the leg); the lens goes 3.3
  back, the posts grow to reach the wall, and the window is longer to match.
- **AS7341:** on the rover's right, on one M2.5 standoff with a shelf under its edge, 5.0 behind the wall, behind a
  flared stadium window over the chip and its LEDs. Its hole is only 6.4 under the chip, so the window's lower side
  leans out at about 20° instead of 35°, to clear the standoff.
- **C4001 radar:** on the left, in a channel on the side wall, tilted up 20°, with no hole (it sees through the PETG).
  The channel holds only the board's outer edge; its closed bottom end carries the outer corner. The ledge under the
  bottom edge that made it an L is gone (owner 2026-12-21, `sensors.radar_ledge`).
  Its bottom edge is at z 115.7, 9 lower than first placed (owner, 2026-12-20). That is for the driver-plate build: it
  clears the I²C board's input plug by 2.6, but would clip the old expansion plate and the DFR0969 carrier, which are
  no longer fitted. One M3 just above its top edge clamps that edge between its head and a boss off the side wall: the
  SEN0610's own mounting holes are not known ⚠️.

- **JD eyes:** under the shell, inside a hollow bump on the nose slope. The bump is part of the hood and its sides taper
  at 45° (`eye_taper`) down into the slope and lid. The board goes in from inside, held by four M3 screws into bosses
  under the face. The LEDs glow through 0.6 mm of PETG, with no holes (`eye_skin`).
  Behind each eye's skin is one open 20 mm chamber (`eye_pocket`), closed off from the other eye. It replaced a light
  tunnel per LED (owner, 2026-12-23), so neighbouring LEDs now blend. A sun hood stands round each eye (`eye_shade`):
  flat top, two cheeks, open below ([picture](print/hood/eye_shades.png)).
- **OLED (stock 0.91"):** at the centre of the rear wall at z 145, landscape, facing back, its pixels in a flared window, on two
  M2.5 standoffs. The front wall has no room left for it. Unplug it before lifting the rear piece off. With the driver
  plate it is at z 151.5 (`sensors.oled_z_posts`): at 145 it stands in the Pi Zero.

**Hood on the driver plate** (`cad/config/hood_driver_plate.yaml`; print files from `python cad/tools/hood_print.py`
in `cad/print/hood/`). The plate runs back to x −67.0, the driver board to −66.0 and the Pi to −65.7, through the old
rear wall (−66.5). So with the driver plate on, the rear wall's outer face moves back to −68.6 (`stack.rear_wall_x0`;
the roof's flat ends near −68.4 ⚠️).

**Roof screws from below** (`stack.screws_from` "below", owner 2026-12-21: no screws from above). All four roof
screws go up from inside the shell: through the tub web (drill its Ø2.39 holes out to Ø3.4), the roof and the spacer
ring, into a blind Ø2.5 × 9 pilot in each boss (`stack.below_pilot`). The lid then has no screwdriver holes and the
sensors need no driver paths. The rear pair sits under the plate, so those bosses stop `stack.boss_plate_clr` (0.5)
short of its underside (12.7 above the roof), and a rib to the rear wall replaces their 45° corbel. With "below",
`stack.rear_fix` "auto" means screws.

**Rear piece slides in** (`stack.rear_fix` "slide", the current build's config, owner 2026-12-21). The rear pair of
screws and bosses goes. The front piece's 45° rim runs on `stack.rear_slide[0]` (12 mm) behind the seam over the rear
piece's rim, which is set in under it there by the rim's thickness plus the fit gap (`rear_slide[1]`, 0 = line to line,
a press fit ⚠️ untested). The rear piece goes on 12 mm back and slides forward onto the laps. The front's skirt then
holds it down and in (`split_hood` in `stack.py`). Nothing clamps the gasket under the rear piece, so it needs thinner
foam there ⚠️.

The earlier fixing is still there as `stack.rear_fix` "posts" (with `screws_from` "above"): two bosses under the
rear lid sit on 50 mm brass standoffs (`stack.rear_post_len`) on the plate's rear ears, with an M3 × 12 down
through each.

The front piece's seam lap flanges grow out of roots ahead of the seam. Before, kept 0.2 clear of everything, they
were loose solids. Fit check (sensor boards, both pieces and the lid plug against every part): clear, except the
unfitted LiDAR mount.

**Printing flat (first print, 2026-12-21).** The pieces print gasket face down, but the boss spigots stood 1.5 below that
face and the rim's drip lip 1.2: the front piece met the bed on 45 mm², the gasket land floated on supports, and the rim
warped. Now nothing is below the face (`stack.flat_bottom`): no spigots (a printed 6 × 1.5 spacer ring in each gasket
hole sets the compression instead), drip lip flush with the face. The side rims still lifted on their 1.7 mm strip, so a flat foot (`stack.rim_foot`,
4.9 × 1.2) runs under the rim's outer edge, hidden under the skirt; the front piece's rim over the slide joint has
none. First layer: front 2,420 mm², rear 2,160. Mounts that
stopped just above the bed, the AMG8833 rails (0.5), the AS7341 shelf (1.8) and the ToF's lower posts (4.9), are filled
down to it (`sensors.bed_fill` 5). The seam lap also snapped off as the supports came out: the lid lap stood 0.2 behind its root (`buffer(-clr)` took the
clearance off the seam side too), so it hung on the wall laps at its ends alone. It now joins its root, is 2.0 thick (was 1.2),
fused 6 mm along the walls and 10 mm under the lid ahead of the seam (`stack.seam_root`, was 3; the lid root tapers 45°),
and the wall laps' bottom ends rise 45° so they need no support. Cross-section behind the seam 205 → 335 mm². Fit check
clear.

**LiDAR opening closed** (`stack.lidar_hole`, owner 2026-12-21: closed until the LiDAR is bought). False leaves the
lid whole: no mount hole or flange pocket, no `stack_lidar_mount`, no lid plug. The front piece's lid lap runs the
full width (seam cross-section 335 → 470 mm²). The eye bump also stops clearing the mount, so its back face stays
closed. The OLED sits on the rear wall. Setting it true brings back the opening, the mount and the plug unchanged.

**Lid plug** (`lid_plug.py`, `LidPlug`, exported as `cad/print/hood/lid_plug.stl` when the centre LiDAR mount's
opening exists, `stack.lidar_hole`). With no LiDAR the owner kept the opening and asked for a plug that holds the OLED (2026-12-20). The
body is the LiDAR pad outline (0.4 inside the hole, flush with the lid), plus a 3 mm lip on the lid's top, trimmed 0.5
behind the eye bump's back face. Four snap hooks sit one at the middle of each long edge (`hook_min_edge` 24); the 19.2 edges are
left out, as hooks there would flex into the board. The OLED is display up at `oled_xy` (2, 0), on two M2.5 standoffs, in the
flared rear-wall window. Fit check (plug, OLED, socket, plug and wires against both pieces and every part): clear.

Every board is held only by screws and slots. `hood_sensors.screws()` models each screw (ISO 7045 pan heads), so the fit
check covers the heads against each board's back-side parts. The screws are self-tapping into printed pilots
(`sensors.screw_len`), each pilot running 0.3 past the tip and leaving 0.6 of wall (`screw_skin`). A board on wall bosses
sits screw length − 1.9 behind the wall, which is where the `*_gap` values come from:

| Mount | Screws | Thread in the PETG | What limits it |
|---|---|---|---|
| ToF | 4 × M3 × 6 | 4.4 | × 8 puts the upper heads into the plate flange behind |
| AMG8833 | 2 × M2.5 × 8 | 6.4 | Ø6 posts, cut flat 0.3 off the Grid-EYE can |
| AS7341 | 1 × M2.5 × 6 | 4.4 | Ø5 standoff, 5 deep (owner's choice), under the window |
| C4001 | 1 × M3 × 8 | 6.4 | the board sits 3.5 further back so the boss stays inside the slope |
| JD eyes, upper | 2 × M3 × 9 | 7.4 | the bump's face moved out to 9.9 from the board's back (M3 × 8 also fits: 6.4) |
| JD eyes, lower | 2 × M3 × 5 | 3.4 | the front roof-screw driver paths: the board sits 22 up the slope (`eye_s`) to clear them |
| OLED | 2 × M2.5 × 6 | 4.4 | × 8 puts the board 6.1 back and its 45° window then reaches the pilots |

M3 × 8 and M2.5 × 8 give over 2 × the diameter of thread. The AMG8833 sits boxed in at y 41: its inboard edge is 0.28
off the hood's front leg, and its outer post keeps 0.4 of wall where the front corner rounds off.

Each window is cut to its sensor's field of view and no bigger (`Frame.flare`): it starts just round the part that looks
out (the ToF's VL53L7CX, the Grid-EYE lens, the AS7341 chip and its LEDs, the OLED's pixels) and its sides lean out at
the view's half-angle through the wall, so it reads as a bevelled frame. `sensors.win_margin` (0.5) is the edge past the
view, for the part positions on the boards, which are ⚠️ from photos and drawings; grow it if a reading shows the shell.

| Window | Shape | Inner face | Outer face | Half-angle |
|---|---|---|---|---|
| ToF | rounded rectangle | 10.7 × 7.3 | 12.4 × 9.0 | 35° (`tof_fov`, 90° diagonal) |
| AMG8833 | round | Ø7.0 | Ø8.4 | 30° (`amg_fov`, 60° × 60°) |
| AS7341 | stadium, flat-bottomed | 13.3 × 8.4 | 14.9 × 9.6 | 35° (`as_fov`) sideways and up, about 20° down |
| OLED | rounded rectangle | 28.6 × 11.8 | 31.0 × 14.2 | 45° (`oled_view`), round the active area |

The roof-screw driver paths stay clear. The measured AS7341, AMG8833 and OLED models below are placed in the assembly.
`cad/tools/sensor_drawing.py` draws sections through each sensor and front and rear views of the windows
(`cad/out/drawings/sensor_sections.png`).
The hood is the straight-walled box (`stack.style: box`, the chosen prototype). An alternative shell, `stack.style: pod`, is traced from the owner's concept render (`cad/concept/pod_concept.webp`):
`cad/tools/trace_concept.py` writes the outlines to `cad/concept/pod_trace.json`, `wave_rover_cad/pod_trace.py` lofts
the hood from them, and `cad/tools/concept_compare.py` overlays the model on the concept, with IoU and edge gaps in mm.
`cad/tools/pod_drawing.py` draws the elevations.
`stack.seal`, `stack.split` and `stack.wrap` step back to simpler versions.

```powershell
python cad/lidar.py --config cad/config/payload_stack.yaml --render
python cad/explode.py --config cad/config/payload_stack.yaml
```

![payload stack, exploded](docs/render_stack_exploded_iso.png)

The D500 LiDAR (LDROBOT STL-19P) can also go alone on a printed PETG adapter, on the deck front (`roof`) or on the
expansion plate (`plate`); `payload.d500_mount=auto` picks `stack` when the plate and the holder are both fitted, `plate`
with the plate alone, and `roof` otherwise. Its dimensions are in the `lidar` group
(`Lidar`), the placement in `payload.d500_*`. `cad/lidar.py` builds the rover with it, exports the print-ready adapter to
`out/lidar/<mount>/d500_adapter.stl` and writes `report.json`: scan-plane height, URDF `laser` origin, bolt clearances,
interference and the bearings that other parts shadow in the scan plane. See
[d500-lidar.md](../docs/subsystems/sensors/d500-lidar.md).

```powershell
python cad/lidar.py --render
python cad/lidar.py --set payload.expansion_plate=true --render
```

| Parameter | Default | Meaning |
|---|---|---|
| `payload.d500_x`, `_y` | 45.5, 0 | Roof: rotation axis (base_footprint, mm), just ahead of the Pi Zero. Adapter bolts through the front Ø3.2 deck holes (x 61.725, y ±28) |
| `payload.d500_plate_x` | 26 | Plate: rotation axis x. Adapter bolts through the plate's Ø3.2 pair at x 49.8, y ±18.06 |
| `payload.d500_yaw`, `d500_plate_yaw` | 90, −90 | Yaw of the sensor's connector face. Roof 90: connector left, sensor 0° backward (the only fit ahead of the Pi). Plate −90: sensor 0° forward. URDF yaw = yaw + `lidar.zero_deg` |
| `lidar.adapter_t`, `lidar.riser_h` | 6, 0 | Adapter base thickness and an optional solid riser; both raise the scan plane (27.2 above the sensor's ears) |

![D500 on the roof](docs/render_d500_iso.png)

Full exploded view (expansion plate, Pi Zero 2 W, the DFR0969 on the plate and the printed motor shrouds):

```powershell
python cad/explode.py --set payload.expansion_plate=true --set payload.pi_zero=true --set payload.dfr0969=true --set shroud.enabled=true
```

![full exploded view](docs/render_full_exploded_iso.png)

![DFR0969 on the roof](docs/render_dfr0969_iso.png)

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

For the robot as it is built now (driver plate, sealed hood, no LiDAR, no Pi Zero, no top window), explode that
config:

```powershell
python cad/explode.py --config cad/config/hood_driver_plate.yaml
```

With the driver plate on, the plate and everything on it lift with the shell. The two hood pieces part at the
seam, each carrying the sensors mounted in it. With `stack.lidar_hole` on, the lid plug and its OLED lift out
between them. The roof spacer rings show under each piece's bosses. The LiDAR and the Pi Zero 2 W are left out:
neither is fitted yet. The config still builds them, so the hood's fit check keeps room for them. The shell's smoked
top window is no longer used either, so it is left out too. The base model keeps it, because `validate.py` checks
the chassis against the vendor STL. The viewer groups these parts as `plate`, `hood` and `sensors`. It frames the
camera on the exploded model and always loads fresh files, so a rebuild shows on a plain reload.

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
The antenna end is the **rear**. `base_link` is the same frame at axle height (`wheels.axle_height` = 40.0 mm).
The vendor STL maps in as `x = -y_stl`, `y = x_stl`, `z = z_stl + 35.8`.

## Changing parameters

Edit the defaults in `params.py`, or override at build time with `--set group.name=value` (repeatable), or with a
YAML file (`--config file.yaml`):

```yaml
wheels:
  track: 125.0          # firmware TRACK_WIDTH instead of the measured 126.68 (the motors move with the wheels)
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
| `payload` | expansion plate (on/off, standoff height), Raspberry Pi Zero 2 W (on/off), DFR0969 holder (on/off, roof or plate placement), D500 LiDAR (on/off, roof or plate) |
| `lidar` | STL-19P body, head, ears and window; printed adapter (thickness, inserts, bolts, riser) |
| `stack` | payload stack: sealed hood (box, foot, gasket, roof screws and bosses, lid, split seam and lap, optional TPU covers), printed legs or brass standoffs, wrap wall / windows / vents, LiDAR deck (thickness, outline, pose, cable slot, window), DFR0969 carrier (frame, posts, inserts, plate bolts), point masses for the centre-of-mass estimate |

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
| Motor card box (optional) | Printed snap box on the bottom plate under the battery pack for 4 × INA219 + the rear TB6612, one flat layer: tray with ears to the inner plate holes, snap lid. `python cad/motor_card.py --render`; see [motor-card.md](../docs/subsystems/drivetrain/motor-card.md) | design |
| Driver board | Vendor STEP turned components-down on 10 mm standoffs (fallback: simple board) | `geometry/driver-board/*.step`, STL |
| UPS Module 3S | Vendor STEP, cells down on an insulating sheet. Orientation (cells down, axes along x, centred) matches a photo of the open compartment ([power](../docs/subsystems/power/README.md#mounting-in-the-chassis)). ⚠️ **height and exact x estimated**: the vendor STL has no UPS | `geometry/ups-module/*.step` |
| Rear panel | From −y: antenna (axis fitted to the STL), DC5521 charging jack (Ø7.98 hole), 12 mm power button (Ø11.98 hole), two capped spare SMA holes for host Wi-Fi antennas. Hole sizes from the STL; order and parts from the vendor top view and labelled render (`docs/images/wave-rover/WAVE-ROVER-details-size-1.jpg`, `-19.jpg`). ⚠️ protrusions | STL, vendor images |
| Expansion plate | Full outline, holes, slots, arc slots and flange from the EP DXF, on hex standoffs. The front flange tapers from the plate to 32 wide, has 45° chamfered bottom corners, and carries the front window's opening (26.9 notch, two lugs with hook slots, 14.8 neck, 18 wide window with angled corners) and two Ø2.75 holes. ⚠️ standoff height; ⚠️ flange depths and corner shapes, scaled from Waveshare's unscaled front view | EP DXF, [flange front view](../geometry/mounting-plate/EP_flange_front_view.png) |
| Pi Zero 2 W (stand-in for the Orange Pi Zero 2W) | Upside down on the 40-pin header. ⚠️ header gap. The host is now an Orange Pi Zero 2W: same 65 × 30 outline, but its connectors, part heights and holes are not modelled ⚠️ | `docs/guides/orange-pi-setup.md` |
| D500 LiDAR (optional) | `payload.d500=true`. STL-19P body with 2° draft, three ears (Ø2.5 + Ø4.46 × 2 counterbore), ZH1.5 socket, rotating head with the 10 mm IR window band, and the PETG adapter (3 × M2 insert holes, 2 × M3 counterbored bolt holes, optional riser). 0° direction, ear thickness and connector height are ⚠️ | [STL-19P datasheet](https://files.waveshare.com/wiki/D500-LiDAR-Kit/LDROBOT_STL-19P_Datasheet_EN_v1.0(1).pdf), [LD19 drawing](../hardware/datasheets/LD19_LDROBOT.pdf) |
| DFR0969 battery holder (optional, roof) | `payload.dfr0969=true`. 103.5 × 48 mm PCB with 4 mounting holes (95.5 × 33), acrylic base, 4 nut posts, cell tray and clips, USB-A, 2 slide switches, 2 × 5 pad rows, micro-USB, Type-C, power chips and level LEDs on the back, and two 18650 cells (`payload.dfr0969_cells=false` hides them). Placed with `dfr0969_x/y/yaw/standoff`. Height, post length and hole size are ⚠️ estimates | [DFRobot drawing](../geometry/dfr0969/DFR0969_dimension.png), [notes](../hardware/schematics/DFR0969_DFRobot.md) |

| AS7341 spectral breakout (on its own, not on the rover yet) | `python cad/as7341.py --render`, params in the `as7341` group (`AS7341Board`). 15 × 20 mm PCB with the Ø3 hole, the AS7341 (3.1 × 2 × 1) between two white LEDs, the 4-pin row and the 2-pin GPIO/INT column with bodies and long pins on the back, solder cones on the sensor face, back-side parts, and the Dupont plug (`as7341.plug`). Frame: origin at the hole on the sensor face, +z out of it. Writes STEP, STL and `report.json` (envelope, pin and chip positions from the hole) to `cad/out/as7341/`. Size and hole are measured; part positions, PCB thickness and header heights are ⚠️ from the owner's photos and standard part sizes. Previews: [face](docs/render_as7341_face.png), [iso](docs/render_as7341_iso.png), [back](docs/render_as7341_back.png) | Owner calipers + photos 2026-12-19, AS7341 datasheet |
| AMG8833 thermal IR breakout (on its own, not on the rover yet) | `python cad/amg8833.py --render`, params in the `amg8833` group (`AMG8833Board`). 18 × 17.5 mm PCB with the two Ø3 holes on the corners opposite the header, the Grid-EYE can (8.0 × 11.6 × 4.3, stepped cap, off-centre lens window from the Panasonic drawing), the 6-pin row (VIN GND SCL SDA INT AD0) with body and long pins on the back, solder cones on the sensor face, back-side parts, and single Dupont housings on the pins in `amg8833.plugged`. Frame: origin midway between the holes on the sensor face, +z out of it. Writes STEP, STL and `report.json` (envelope, hole, pin and lens positions from the origin) to `cad/out/amg8833/`. Size, hole Ø and hole positions (1 mm edge to hole) are measured; part positions, PCB thickness and header heights are ⚠️ from the owner's photos and standard part sizes. Previews: [face](docs/render_amg8833_face.png), [iso](docs/render_amg8833_iso.png), [back](docs/render_amg8833_back.png) | Owner calipers + photos 2026-12-19, Grid-EYE spec |
| Waveshare 0.91" SSD1306 OLED module (on its own, BOM #9) | `python cad/oled.py --render`, params in the `oled` group (`OLEDBoard`). 46.28 × 14 mm PCB with two Ø3 holes on the long axis, the 30 × 12 glass on foam tape with the active area and the dark driver band marked, the flex bent down at the driver end, the PH2.0 4P socket on the back with the plug and straight wire stubs (`oled.plug`), and back-side parts. Frame: origin midway between the holes on the display face of the PCB, +z out of the display, +x along the long side. Writes STEP, STL and `report.json` (envelope, hole and socket-pin positions, active-area centre) to `cad/out/oled/`. Board size, glass size, hole Ø and hole position (1.7 mm board edge to hole edge, so centres 39.88 apart) are measured; PCB and glass thickness, active area, socket type and position, and part positions are ⚠️ from the owner's photos and typical 0.91" panel sizes. Previews: [face](docs/render_oled_face.png), [iso](docs/render_oled_iso.png), [back](docs/render_oled_back.png) | Owner calipers + photos 2026-12-19 |
| I2C Expansion Board (the P1 splitter, on its own) | `python cad/i2c_hub.py --render`, params in the `i2c_hub` group (`I2CHubBoard`). 21.21 × 40 mm blue PCB with four Ø3 corner holes (centres 15.21 × 34.0 apart) and plated rings, ten rows of 4 straight pins (GND VCC SCL SDA on every row) as one header strip, the 1 × 4 right-angle input header with its pins 3.5 past the short edge, solder cones on the back, and 1 × 4 Dupont housings on the ports in `i2c_hub.plugged` (ports 1–6 from the input end: AMG8833, JD eyes, C4001, ToF, AS7341, OLED; ports 7–10 empty; `i2c_hub.port_devices`) and on the input (the P1 lead, `i2c_hub.input_plug`). Frame: origin at the board centre on the header face, +z out of it, +y away from the input header, GND at -x. Writes STEP, STL and `report.json` (envelope, hole and pin positions from the origin) to `cad/out/i2c_hub/`. Size, hole Ø, hole position (1.5 mm board edge to hole edge, read as edge to hole edge), pin order, port use and the P1 lead on the input are from the owner; row positions, PCB thickness and header heights are ⚠️ from the owner's photos and standard part sizes. Previews: [face](docs/render_i2c_hub_face.png), [iso](docs/render_i2c_hub_iso.png), [back](docs/render_i2c_hub_back.png) | Owner calipers + photos 2026-12-19 |
| DFRobot Fermion C4002 mmWave radar, SEN0691 (on its own, not on the rover yet) | `python cad/c4002.py --render`, params in the `c4002` group (`C4002Board`). 22 × 26 mm black PCB with 2.0 mm corner radii, two Ø2.0 holes (M2 ⚠️) 18.0 apart, 2.0 in from the side and header edges, with plated rings, the 5-pin 2.54 mm row (VIN GND RX TX OUT, RX on the centre line) 1.5 from the header edge, the TX patch (upper right) and RX patch (lower left) on their light keep-out panels, the RUN/OUT LEDs and small parts on the antenna face, a translucent keep-out slab for the unpublished back. The supplied header strip is drawn with its body on the back (`c4002.header`: back, front or none) and a 1 × 5 Dupont housing on it (`c4002.plug`). Frame: origin at the board centre on the antenna face, +z out of it (the way the radar looks), +y away from the header, VIN at -x. Writes STEP, STL and `report.json` (envelope, hole, pin and antenna-centre positions from the origin) to `cad/out/c4002/`. DFRobot publishes no dimension drawing: x/y positions are measured off the wiki's to-scale pinout render (the 22 × 26 outline and the 2.54 pitch agree on 27.8 px/mm), about ±0.1 mm. PCB thickness, part heights, hole Ø and the back are ⚠️. Keep metal off the two patches; plain PETG in front is fine. Previews: [face](docs/render_c4002_face.png), [iso](docs/render_c4002_iso.png), [back](docs/render_c4002_back.png) | [DFRobot wiki render](https://wiki.dfrobot.com/SKU_SEN0691_C4002_mmWave_Motion_and_Static_Presence_Module), product page (22 × 26) |
| DFRobot speech synthesis module DFR0760 (on its own; on the rover it is on the hood front piece's right wall, `sensors.speech*`) | `python cad/speech_synth.py --render`, params in the `speech` group (`SpeechSynthBoard`). 32 × 37 mm black PCB (1.6 mm, corner R1.75) with four Ø3.1 holes on 25 × 30 and Ø6 pad rings, the speaker 6.87 mm above the centre on the top face, its can touching the top edge (Ø23.26, just over the Ø23 silkscreen outline; owner 2026-12-21), with its 7 vent holes and ± wire pads, the 4-pin 2.0 mm side-entry Gravity socket (12.0 × 7.6, opening at the short edge; D/T C/R GND VCC from left), the I2C/UART slide switch (`speech.mode`), the AOP/AON pads, the Gravity plug and wire stubs (`speech.plug`), and a translucent back keep-out. Frame: origin at the board centre on the top face, +z out of it, +y away from the socket. Writes STEP, STL and `report.json` (envelope, hole, pin and pad positions) to `cad/out/speech_synth/`. Outline, holes and PCB thickness are dimensioned in DFRobot's drawing; part positions are measured off its vector paths (±0.05 mm). The speaker is on the top face (owner 2026-12-20). Heights and the back keep-out are ⚠️ (not in the drawing). The drawing is labelled V1.0; the owner's board is called v2.2 ⚠️. Previews: [face](docs/render_speech_synth_face.png), [iso](docs/render_speech_synth_iso.png), [back](docs/render_speech_synth_back.png) | [DFRobot dimension drawing](https://dfimg.dfrobot.com/wiki/18673/DFR0760_gravity-speech-synthesis-module_dimension_V2.0.pdf) |

## Accuracy

`validate.py` does four checks. Results are in [`docs/validation.md`](docs/validation.md).
1. **Surface distance in both directions** between the vendor STL and the model. Sheet metal and window: p90 0.02 mm, p99 0.18 mm.
2. **Every hole and cut-out** in each aluminium panel, compared at mid-thickness. 78 features match, worst position
   0.026 mm, worst size 0.010 mm. Missing and extra features fail the check.
3. **Envelope** against the vendor drawing.
4. **All-pairs interference.** Nothing overlaps except the estimated UPS (⚠️) and bodies inside the vendor
   driver-board STEP (see the report).

How the sheet metal is modelled:
- 2 mm sheet with sharp inside corners and an outside bend radius of t, as in the vendor STL. The 90° bends are rounded;
  the 45° bends are left sharp (0.17 mm error).
- Edges on the 45° panels are cut square to the panel, not vertical.

Simplifications: the tread is read from a photo of the stock tyre (shapes approximate), and the open gear train is
plausible but not tooth-accurate.

## Findings from building it

- **33.70 mm is ground clearance, not chassis height.** The vendor dimension drawing puts 33.70 between the
  ground and the bottom of the tub. The STL agrees (33.8). The deck is 88.5 mm above the ground.
- **Wheel track in the vendor STL is 129.9 mm,** not the firmware's `TRACK_WIDTH` = 125 mm. Overall width over the
  tyres is 172.4 (STL and RaspRover drawing), and 172.4 − 42.5 = 129.9. **Measured on this unit (2026-12-18): 126.7**
  (tyre middle 25.34 mm out from the side wall) and about 170 over the 43.3 mm tyres, closer to the product page's
  168. The model uses the measurement. Parameter `wheels.track`.
- **The stock wheel is smaller than the vendor STL's** (calipers 2026-12-18): tyre 80.0 over the lugs (STL 81.2),
  43.3 wide (42.5), rim 51.17 (53.7; the DXF hub circle is 51.1). It sits on a brass 12 mm hex coupler on the
  D-shaft, held by an M3 screw, 2.91 mm inboard of the tyre middle; the rim dish is open round the gearbox. The
  smaller tyre puts the axle at 40.0 and the body 0.8 mm lower than the STL. A new `wheels.tyre_od` moves the body
  with the axle.
- **Stock gearbox is 11.1 mm long** (2 + 5.1 + 4 mm plates and gap) in the vendor STL, against 9.03 mm on the
  encoder motor's drawing. The output shaft is Ø3 D-cut on both.
- **The top window is fused into the deck in the vendor STL.** The tinted acrylic window over the driver board
  (product photos, DWG top view) is the same body as the aluminium. Only a ring of internal faces marks its edge,
  so the deck looks continuous. The model makes it a separate part. The driver-board screws go through the acrylic,
  in Ø2.6 holes countersunk to Ø4.6 (the DXF's concentric 2.5 / 2.6 / 4.6 circles).
- **The bottom plate is flat, with ears to ±40.8 under the gearboxes.** The 81.6 mm "tub width" in the drawing is
  across these ears; there are no bent-up motor tabs. A top web joins the side walls under the deck.
- **The vendor STL clashes with itself.** The motors are 0.2 mm into the bottom plate, and the wall corners reach
  into the end-cap bends. In the model the motor sits on the plate: axle 40.0 (measured tyre), clearance 33.0,
  deck 87.74 (⚠️ derived; the drawing's 33.70 and 88.50 are for the vendor's larger tyre).
