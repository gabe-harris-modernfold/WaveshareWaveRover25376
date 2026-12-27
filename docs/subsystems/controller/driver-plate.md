# Driver plate (printed, PETG)

A printed plate that lifts the **General Driver for Robots** out of the chassis onto the deck, with the **I²C expansion
board** (the blue 1-in, 10-out splitter) in front of it. It bolts to the four brass standoffs in the deck's expansion-plate
holes and replaces the stock expansion plate. Owner request, 2026-12-19: no DFR0969 2-cell pack and no LiDAR on this build.

Model: [`cad/wave_rover_cad/driver_plate.py`](../../../cad/wave_rover_cad/driver_plate.py), parameters in the
`DriverPlate` group of [`cad/wave_rover_cad/params.py`](../../../cad/wave_rover_cad/params.py). Build, check and export:

```powershell
python cad/driver_plate.py --config cad/config/driver_plate.yaml --render
```

That writes `driver_plate.stl` / `.step` (print-ready, flat side down), `report.json` (heights, hole positions,
clearances, interference) and previews to `cad/out/driver_plate*/` (git-ignored). In the full model,
`--set driver_plate.enabled=true` moves the board up onto the plate (`cad/build.py`, `cad/explode.py`).

Print-ready files: [`cad/print/driver_plate/`](../../../cad/print/driver_plate/).

⚠️ **Designed from the CAD model, not yet test-printed.** The fits are computed against the vendor board STEP and the
measured I²C board model. Check the first print on the robot.

![on the rover](../../../cad/docs/driver_plate_rover_iso.png)

| Plate with both boards | Plate, top (front at the bottom) |
|---|---|
| ![plate](../../../cad/docs/driver_plate_iso.png) | ![top](../../../cad/docs/driver_plate_top.png) |

## Layout

- **Standoffs:** the four brass standoffs in the deck's 86 × 58 holes (x 6.365 / −51.635, y ±43; Ø2.05, M2.5 tapped).
  Two stacked, **13.21 mm** total (owner, 2026-12-19). The plate's ears take an M3 × 6 pan-head screw down into each
  standoff's female top (Ø3.4 clearance). ⚠️ The deck holes are M2.5 tapped, so the standoff tops may be M2.5: an
  M2.5 screw also passes the Ø3.4 hole.
- **Driver board:** mounted as stock, only higher: **components down**, the 2 × 20 headers' pins **up**, host header on
  the rover's right (−y). It stands on four printed posts, Ø6.4 × 16 mm, at its 58 × 49 hole pattern; the rear edge is at
  x −66, 2 mm inside the deck's rear bend. The first print had 10 mm posts (stock is 10 mm from the deck underside to the
  PCB). On the rover that left the wiring under the board strained and too short to reach, so the owner had the posts
  raised 6 mm (2026-12-20). All underside parts (up to 12.9 mm) now clear the plate top by at least 3.1 mm.
  - Mounted this way, the **two USB-C ports are on the board's front edge, under it** (y −16.5 … 7.4). The ESP32 USB-C
    is the one nearest the TF slot.
  - The board's plugs face down into a large opening in the plate, and their cables drop through to the deck window
    and the UPS module below.
  - The **Orange Pi Zero 2W** is to go upside down on the host header. The model still draws a Pi Zero 2 W
    (`payload.pi_zero=true`): same 65 × 30 mm outline, other connector positions and heights ⚠️ check the fit.
- **I²C expansion board:** in front of the driver board, header face up, long side across the rover, on four 5 mm posts
  (its Ø3.0 holes, M3 × 6). Its rear edge is **1.1 mm ahead of the USB-C sockets**. The owner had it moved back
  against the driver board and the plate shortened (2026-12-20; the first layout left 22 mm for a USB-C plug). It can't
  tuck under the board, because its headers rise past the board's underside.
  - **Flipped and slid right** (owner, 2026-12-20): the right-angle input now points **right (−y)** and the board sits
    at y −39 … 1, so its whole header strip is clear of the **ESP32 USB-C** (the port beside the TF slot). That
    includes the six plugs and the four empty ports' bare pins, which stand 8.5 mm tall. A straight USB-C plug there
    clears it by 1.26 mm. That figure assumes an overmold 12.2 × 6.5 mm ⚠️; `driver_plate.esp32_plug` sets it.
  - The **second USB-C** (the LiDAR port; no LiDAR fitted) is still blocked by the header strip.
  - The plate grows a pad under the I²C board where it passes the body's edge. The input plug ends at y −50.5, over
    the right front ear (the deck edge is at −68).
  - The six device plugs stand up from the ports. A window inside the I²C board's posts lets cables drop through. The
    cable band in front of the driver board was removed.

## Printing and fixings

- PETG, 3 mm plate, prints flat with the posts up and needs no supports.
- **12 × M3 × 6 pan-head screws** (owner, 2026-12-20): 4 down through the ears into the standoffs, 4 through the
  driver board and 4 through the I²C board into the posts.
- **No inserts:** the board and I²C screws thread straight into the PETG posts through Ø2.5 × 6 pilots ⚠️. Open them to
  Ø2.6–2.7 if the screws are too stiff. An M3 insert's Ø4.0–4.2 pilot would leave only 1.1 mm of wall in a Ø6.4 post,
  and the posts can't grow: the front-right one is 0.53 from the right USB-C shell.
- Through a 1.6 mm PCB an M3 × 6 reaches 4.4 mm into the post; the pilot leaves 1.6 mm spare below the tip.
- ⚠️ Both boards have **Ø3.0 holes** (vendor STEP; owner calipers on the I²C board). An M3 thread (Ø2.86–2.98) passes
  only just; the I²C board note says M3 needs Ø3.2.
- ⚠️ On the I²C board, the two holes beside the Dupont headers have 2.53 mm of radius before the header housings and
  2.62 before the input plug. An M3 pan head (Ø5.6) overlaps the housings' edges by about 0.25 mm. The model reports
  this as the only collision. An M2.5 head (Ø5.0) clears them.

## Fit check (model)

From `report.json` (heights in base_footprint, mm above the ground):

| Item | Value |
|---|---|
| Deck top / plate underside / plate top | 87.74 / 100.95 / 103.95 |
| Driver board component face (on the posts) / top face | 119.95 / 120.36 |
| Female host header top / Pi Zero 2 W top | 134.4 / 143.9 |
| I²C board top (Dupont housings) | 127.1 |
| Collisions | M3 heads on the I²C board's two header-side holes overlap the header housings (≈ 0.25 mm, see above); nothing else |
| Closest board part to the plate | 0.53 (the right USB-C shell, beside the front-right post) |
| Lowest board part | 107.05, 3.1 above the plate top, 19.3 above the deck |
| USB-C socket fronts → I²C board | 1.1; ESP32 USB-C plug → I²C board 1.26 (second port blocked) |
| Board rear edge / deck rear bend | x −65.7 / −68.0 |
| I²C board y extent (input plug end … PCB) | −50.5 … 1.0 |
| Plate | 93.2 × 95 mm (x −67 … 26.2), 19 mm tall, 17.7 g solid |

Hole positions (world x, y): standoffs (6.365, ±43), (−51.635, ±43); board posts (−4.5 | −62.5, 29 | −20);
I²C posts (4.0 | 19.2, −2 | −36).

## Open points

- The wiring under the board has not been checked again since the posts were raised to 16 mm.
- The standoffs' hex size (5 mm across flats), their top thread, and the Ø2.5 self-tap pilot are assumptions ⚠️.
- The sensor hood was laid out round the old expansion plate. Reworked for this plate on 2026-12-20
  (`cad/config/hood_driver_plate.yaml`, print files in `cad/print/hood/`): the rear wall moved back 2.1 mm and the
  OLED moved up clear of the Pi. The rear piece was first held by two 50 mm standoffs on this plate's rear ears. Since
  2026-12-21 (owner: no screws from above, standoffs removed) all four roof screws go up from under the roof, so the
  ears keep their M3 × 6. Later the same day the rear pair of screws went too (owner): the rear piece now slides in
  under the front piece's rim, so only the front piece is screwed down. Nothing on this plate changes.
  Fit-checked in CAD only ⚠️.
