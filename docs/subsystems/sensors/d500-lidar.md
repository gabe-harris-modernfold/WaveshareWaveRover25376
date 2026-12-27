# D500 LiDAR kit (LDROBOT STL-19P): specs, wiring and mounting

🛒 **Planned purchase** (2026-12-16): the "Dxtvate D500 LiDAR Kit" on Amazon, ASIN
[B0FZ8TZHV2](https://www.amazon.com/dp/B0FZ8TZHV2). This is the 360° LiDAR the [sensor inventory](README.md) lists
as the next purchase. It replaces the LD19 that earlier docs assumed.

> **What it is.** The D500 is LDROBOT's developer kit: the **STL-19P** dTOF sensor plus a **CP2102 USB adapter**. The
> STL-19P succeeds the LD19. It has the same footprint, holes, connector and serial frame, but it is 0.2 mm taller,
> samples faster (5000 vs 4500 Hz) and copes with more ambient light (60 vs 30 klux). Waveshare sells the same kit as
> SKU 25978. The Amazon listing could not be read (Amazon returned HTTP 503 to the research fetch), so the seller's box
> contents are ⚠️ unverified.

**Sources** (read 2026-12-16):
- **[DS]** [LDROBOT STL-19P datasheet EN v1.0](https://files.waveshare.com/wiki/D500-LiDAR-Kit/LDROBOT_STL-19P_Datasheet_EN_v1.0(1).pdf) (2023-09-28): specs and the dimensioned drawing (±0.2 mm).
- **[WW]** [Waveshare wiki: D500 LiDAR Kit](https://www.waveshare.com/wiki/D500_LiDAR_Kit) · **[WP]** [Waveshare product page](https://www.waveshare.com/d500-lidar-kit.htm).
- **[LD19M]** [LD19 development manual V2.3](https://elecrow.com/download/product/SLD06360F/LD19_Development%20Manual_V2.3.pdf): the serial frame and CRC. There is no public STL-19P protocol manual.
- **[LD19]** [LD19 datasheet](../../../hardware/datasheets/LD19_LDROBOT.pdf) (in the repo): same footprint and holes.
- Waveshare's downloadable [STEP](https://files.waveshare.com/upload/d/d2/DTOF-LIDAR-LD19-STEP.zip) and [STL](https://files.waveshare.com/upload/1/1d/DTOF-LIDAR-LD19-STL_%281%29.zip) are of the **LD19**, not the STL-19P. The parametric model in [`cad/`](../../../cad/README.md) follows the STL-19P drawing.

## 1. Specifications

| Item | Value | Source |
|---|---|---|
| Ranging | dTOF, **5000 samples/s** (fixed) | DS |
| Range | 0.03–12 m on a white target (80 %); 0.03–8 m on a black target (4 %) | DS |
| Accuracy | ±10 mm (σ 2) at 0.03–0.5 m; ±20 mm (σ 4) at 0.5–2 m; ±30 mm (σ 15) at 2–12 m | DS |
| Scan rate | 6 / **10** / 13 Hz (min / typ / max). Set with the PWM pin; internal 10 Hz otherwise | DS |
| Angular resolution | 0.72° at 10 Hz (≈ 500 points per turn) | DS |
| Field of view | 360° | DS |
| Beam pitch error | 0.5–2° (the scan is a shallow cone, not a perfect plane) | DS |
| Laser | 905 nm (895–915), IEC 60825-1 **Class 1**, 21 CFR 1040.10/.11 | DS |
| Ambient light | up to 60 klux | DS |
| Glass | multi-echo, detects glass within ±5° of normal incidence | DS |
| Supply | 4.5 / **5** / 5.5 V, **290 mA** working (1.45 W). Start-up current is "TBD" in DS ⚠️ (LD19: 300 mA) | DS, WW |
| Motor | brushless (BLDC); noise ≤ 45 dB at 30 cm | DS |
| Interface | UART **230400 8N1**, output only, 3.3 V logic (high 3.0–3.6 V). Streams on its own once the rotation is stable | DS |
| Connector | **ZH1.5T-4P**: 1 Tx, 2 PWM, 3 GND, 4 P5V | DS |
| Size | 54.00 × 46.29 × 35.0 mm over the ears; body 38.59 × 38.59 | DS |
| Weight | 45 g without cable | DS, WP |
| Environment | −10 to 45 °C operating, −30 to 70 °C storage, **IP5X**, ≥ 10 000 h life | DS |
| Kit contents (Waveshare) | Sensor, CP2102 USB adapter, USB-A ↔ micro-USB cable (~20 cm), 4-pin cable (~100 mm) | WP |

**Source conflicts:**
- **The PWM pin when unused.** DS and LD19M say "must be grounded". WW says a floating or high-impedance pin selects internal 10 Hz. The General Driver leaves it floating (below). The LD19 works that way on this board, and the D500 is expected to as well ⚠️.
- **Tx high level.** DS gives a 3.6 V maximum; WW gives 3.5 V.
- **Size.** WW quotes "38.59 × 38.59 × 33.50", which is the bare body with the LD06 height. Use DS.

## 2. Data

There are no commands: start, stop and speed are set only through the PWM pin. The frame below is the LD19's [LD19M §3].
The STL-19P is read as an LD19 by LDROBOT's own `ld_desktop` ("LDS19") and by third-party libraries, so the frame is
assumed to be the same ⚠️.

| Field | Bytes | Meaning |
|---|---|---|
| Header | 1 | `0x54` |
| VerLen | 1 | `0x2C`: type 1, 12 points |
| Speed | 2 | deg/s (3600 = 10 Hz) |
| Start angle | 2 | 0.01° |
| Points | 12 × 3 | distance u16 in mm, intensity u8 (≈ 200 for white within 6 m) |
| End angle | 2 | 0.01° |
| Timestamp | 2 | ms, wraps at 30000 |
| CRC8 | 1 | table lookup over all the preceding bytes, init 0 (table in LD19M pp. 8–9) |

47 bytes per frame, little-endian. Point *i* has angle `start + i × (end − start) / 11` (handle the wrap through 360°).
At 5000 points/s that is ≈ 417 frames/s and ≈ 19.6 kB/s, about 85 % of the 230400-baud line. The rover node forwards
the raw bytes ([architecture](../../project/architecture.md): about 0.2 Mbit/s).

**Angle convention.** 0° is the triangle mark on the head ("This forward"). Angles increase **clockwise seen from
above**: a left-handed frame [DS §5.5]. The ROS driver flips this (`laser_scan_dir: True`). In the sensor's own
right-handed frame (x = 0°, z up), the connector faces **−y**, the single ear is at **+y**, and the two-ear pair sits
front and back, 8.53 mm toward −y. This was read from three drawing views and the triangle, not tested ⚠️
([open question 36](../../ai-context/open-questions.md)).

## 3. Wiring on the WAVE ROVER

```
STL-19P ZH1.5T-4P ── ZH1.5-4P ↔ male Dupont cable ──► driver H7 "LiDAR" (female Dupont on this unit) ─► CP2102N U3 ─► driver USB-C #2 ─► Orange Pi Zero 2W USB1 (host)
   1 Tx  ─────────────────────────────────────────►  1 CP_RX (LiDAR TX in)
   2 PWM ─────────────────────────────────────────►  2 not connected (internal 10 Hz)
   3 GND ─────────────────────────────────────────►  3 GND
   4 P5V ◄─────────────────────────────────────────  4 5 V (MP8759 rail)
```

- The pin order of the driver's H7 port ([schematic](../../../hardware/schematics/General_Driver_for_Robots.md)) matches the sensor's, so the cable is **straight through**.
- **This unit's H7 is on a female Dupont housing** (owner, 2026-12-19), not the stock PH2.0 socket ([controller](../controller/README.md#dupont-breakouts-on-this-unit-owner-2026-12-19)). So the cable is **ZH1.5-4P ↔ male Dupont**, about 250 mm, in H7's order (1 TX, 2 NC, 3 GND, 4 5 V). Check pin 1 at both ends and the 5 V pin on a meter before powering up: a Dupont plug can go on reversed.
- *(Stock board only.)* **The kit has no PH2.0 ↔ ZH1.5 cable.** That cable comes with Waveshare's LD19, not with the D500.
- **Alternative, without the driver board:** plug the sensor into the kit's own CP2102 adapter, and the adapter's micro-USB into the Zero's USB1 port. This uses the same single USB port.
- **Power.** 290 mA at 5 V fits the MP8759's 5 A easily ([Zero setup](../../guides/orange-pi-setup.md)).
- **udev.** The driver's U3 and the kit adapter are both CP210x (`10c4:ea60`), the same as the ESP32 bridge. Use `ATTRS{serial}` or the port path ([host-computer](../host-computer/README.md)).
- **Speed control.** Not wired on this board (H7-2 is NC). To use it, run a wire from sensor pin 2 to a free 3.3 V PWM pin (20–50 kHz, 40 % duty ≈ 10 Hz).

## 4. Mounting and CAD

### 4.1 The payload stack (chosen layout)

The rover carries the expansion plate, the DFR0969 battery pack and the D500 together. Three facts force the layout:
- **The LiDAR can't go on the roof with the plate fitted.** The plate covers the deck front, and its top (120.4 mm) sits in a roof scan band (119.6–123.6).
- **The battery pack takes the whole plate.** The holder is 103.5 mm long and the plate's flat body is 113 mm. With cells it stands 33 mm proud of the plate.
- **The LiDAR should be the highest object**, so nothing on the rover cuts its 360° view. It should also sit over the skid-steer rotation centre (x 0), so that turning on the spot doesn't look like translation to scan matching (rf2o, slam_toolbox).

So the payload is a layer cake under a **sealed, two-piece printed hood**. The hood stands on the rover's roof on a
foam gasket and screws into the roof's own corner holes. Its ceiling is the LiDAR deck, and nothing needs drilling.

![payload stack, exploded](../../../cad/docs/render_stack_exploded_iso.png)

| Level (bottom up) | Part | Fixing | Height (base_footprint) |
|---|---|---|---|
| Roof | Foam gasket, 6 × 3 mm closed-cell (EPDM / neoprene) tape ⚠️, compressed to 1.5 | stuck to the roof under the hood's wall and foot | 88.4–89.9 |
| Deck | Orange Pi Zero 2W (drawn as a Pi Zero 2 W, same outline), upside down on the 40-pin header | header | top 99.9 |
| Expansion plate | Vendor aluminium plate | its 4 standoffs on the deck's 86 × 58 Ø2.05 holes (30 mm ⚠️); the plate's own screws back in the top | top 119.7 |
| **Carrier (printed PETG, blue)** | 107 × 59 × 3 mm frame + four Ø8 posts, 8 mm tall, ≈ 19 g | **4 × M3 through the plate's existing holes**: the Ø3.2 pair at x −35.9, y ±17, and the middle of the two front slots at x −3.2, y ±24.5. Nuts under the plate | top 122.7 |
| DFR0969 + 2 × 18650 | Long side along x, USB-A and switches forward | 4 × M3 into heat-set inserts in the carrier posts (replaces the brass posts and acrylic base) | cells top 152.7 |
| **LiDAR mount (printed PETG, blue)** | Centre pad (5 mm, holds the M2 inserts and the cable slot) in a hole through the lid, a drip flange under the lid's edge, four arms over the cells, and four Ø10 legs. 88 × 96 × 42 mm, ≈ 35 g | **4 × M2.5 down the legs** into the plate's standoff holes (the plate's own screws come out) | pad top 161.7 |
| **Hood, front piece (printed PETG, orange)** | 77 × 141 × 76 mm, ≈ 39 g, with the sloped nose and the lens funnel. Half of the hole round the LiDAR pad. A 6 × 1.2 mm lap flange runs inside the rear piece's walls and under its ceiling | 2 × captive M3 × 10 into the roof's **front corner holes** (x 61.7, y ±28) | lid top 161.7 |
| **Hood, rear piece (printed PETG, light orange)** | 74 × 141 × 76 mm, ≈ 43 g. The other half of the hole round the LiDAR pad. Closes down over the front piece's lap | 2 × captive M3 × 10 into the roof's **rear corner holes** (x −61.7, y ±28) | lid top 161.7 |
| TPU covers | **None** (`stack.covers: false`, owner 2026-12-18). The four Ø6.5 screwdriver holes and the mount's 14 × 7 cable slot stay open. `covers: true` brings back the grommet and 4 caps | — | — |
| D500 | Axis at x 0, y 0. **Sensor 0° forward**; connector to the right (−y), single ear left | 3 × M2 into heat-set inserts in the mount's pad | **scan plane 188.9**, top 196.7 |

![sealed hood, plan and sections](../../../cad/docs/drawing_stack_plan.png)

![sections A-A, C-C and B-B](../../../cad/docs/drawing_stack_sections.png)

Results (`python cad/lidar.py --config cad/config/payload_stack.yaml`):
- **No interference** between any stack part and the rover, or between the stack parts themselves.
- **The config also fits the printed motor shrouds** (`shroud.enabled`, [motor-shroud.md](../drivetrain/motor-shroud.md)). They sit under the deck, well away from the stack. Their ≈ 200 mm³ overlap with the UPS module's holder is already known: the UPS position in the model is estimated.
- **Clear 360° scan.** The whole hood is below the scan band.
- **URDF `laser` in `base_link`:** x 0, y 0, z 0.1489, yaw 0.
- **Centre of mass ≈ 74.9 mm** above the ground, 2 mm behind centre, ≈ 1.3 kg as modelled ⚠️ (boards, UPS with cells and LiDAR are point-mass estimates).
- **Static tip angles:** 40.2° sideways, 34.0° forward, 31.8° backward. Comfortable: the rover won't climb anything near those slopes.

**The hood.**
- **Alternative shell, not chosen: `stack.style: pod`**, traced from the owner's concept render (`cad/concept/pod_concept.webp`, a 2×2 sheet: front, both sides, rear). The owner chose the box hood as the prototype (2026-12-17); the traced shell stays in the model as an option. The rest of this bullet describes it.
  - `cad/tools/trace_concept.py` measures the silhouettes and the features on one scale for every view (0.502 mm/px: ground to the hood top = 162.44 mm). It writes them to `cad/concept/pod_trace.json`: front and rear reach and half width at each height, the side-view top and bottom edges, the front-view chin, the turret, the camera face, the lens, the lamp, the corner vents, the side panel and the rear panel.
  - `wave_rover_cad/pod_trace.py` builds the hood from those numbers. It is a ruled loft through horizontal sections. The front half of each section is a superellipse, with its exponent (`stack.pod_nose_n`) set so the corner vents traced in the front and the side views both land on the surface. The skin is the exact 1.2 mm inward offset, so it is 3 lines thick everywhere, slopes included.
  - Recesses fold the skin in 3 mm (`stack.pod_recess`, owner's choice 2026-12-17, so they read like the concept's shadows): the camera face, the corner vents, the side panels and the rear panel. The camera face's floor tapers back to the Ø14 lens hole. The trapezoid is the camera's field of view (≈ 68° wide at the outline, against the HUSKYLENS's assumed 60° ⚠️).
  - Fit to the concept (`cad/tools/concept_compare.py`, ![overlay](../../../cad/docs/drawing_concept_compare.png)). It compares the hood as seen in each view (the rest of the rover hides what is behind it), on the concept's pixel grid:
    - front: IoU 0.85, mean edge gap 6.0 mm. The gap is the chin, 12 mm above the front view's line (the side view's chin, as chosen);
    - side, counting the chassis's own aluminium side skirts: IoU 0.90, mean 3.6 mm. The rear apron shows here and the concept's side view doesn't have it;
    - rear: IoU 0.88, mean 4.9 mm. The largest gaps (up to 46 mm) are the antenna slot down the apron.
  - **Where it can't follow the concept:**
    - **Wheels.** The concept's wheels are 8 mm further out (hubs at x ±56.8, against the real ±48.5), so the arches are re-centred on the real wheels.
    - **The tan dip between the wheels** is the chassis's aluminium side skirt, not hood.
    - **Turret.** The concept's head is too small for the real D500, so the turret is widened 1.24× to clear it. It stops at z 184, below the scan window.
    - **The two traced views disagree on the chin** by 12 mm. The model follows the side view (`stack.pod_chin: side`, owner's choice 2026-12-17): the chin's bottom edge is at z 69.9, and only its corners keep the front view's line. `pod_chin: front` gives the front view's z 57.9.
    - **The two views also disagree on the rear.** The rear view shows a lower panel down to z 31 between the wheels; the side view shows nothing below z 67 there. The model follows the rear view (`stack.pod_rear_apron`, owner's choice 2026-12-17). Its inside face is at x −97, behind the chassis's rear end (x −91.5). It lowers the departure angle from ≈ 74° to ≈ 42° (derived from the wheel geometry ⚠️).
    - **Overhang.** The hood overhangs the chassis ends: x ±98, against ±91.5.
  - **Lamp:** the round bezel under the face is the concept's light. With the chin raised, the traced Ø21.6 bezel at z 71 no longer fits, so `stack.pod_lamp: fit` scales it into the gap between the chin and the camera face: a Ø10.4 bezel round a Ø5.4 hole at z 77.6 (a 5 mm LED). No part is chosen ⚠️, so it is an open hole. `pod_lamp: traced` or `none` are the other choices.
  - **Rear:** the apron's slot for the antenna runs down to its bottom edge. A Ø14 hole for the charge jack and a Ø18 hole for the power button ⚠️ (positions from the model). A slot round the Wi-Fi antenna lets the rear piece lift off over it.
  - **Masses** (PETG, as modelled): front piece ≈ 63 g, rear piece ≈ 69 g, LiDAR mount ≈ 47 g. With it, the rover's centre of mass is at z 78.1 mm. Tip angles: 39.8° sideways, 33.1° forward, 30.6° backward.
- **Chosen: `stack.style: box`** (the default). The next four bullets (box, rim, sloped nose, lens funnel) describe it. The seal, walls, bosses and split below apply to both styles.
- **Box:** 133 × 106 mm walls on the roof, 74 mm tall, inside the deck's flat 136 × 136 area. The rear charging jack, power button and antenna stay outside it.
- **Rim** (`stack.rim`): a 1.2 mm skirt flares out at 45° from the bottom of the walls to the roof's edges (x ±68.4, where the front and rear bends start; y ±68, the side edges) and ends in a drip lip 0.3 mm above the roof. The whole top is covered, and the 45° prints without supports with the hood lid-down. The roof's side edges have no bend (the side walls are separate), so the rim stops at them.
- **Walls** are 1.2 mm: three 0.4 mm lines from a 0.4 nozzle (`stack.wrap_t`; change it to suit your slicer's line width).
- **Ceiling** is 2 mm, except a 5 mm pad under the LiDAR for its 4 mm M2 inserts.
- **Sloped nose** (`stack.nose`): the front wall stands vertical up to a knee at z 123, then slopes back to meet the lid
  at x 32, about 41° from vertical. The LiDAR and its pad stay where they were (the lid top still runs to x 32). The slope
  clears the holder's USB-A corner, the cell clips and the cells; the front screwdriver holes sit on the
  slope.
- **Lens funnel** (`stack.lens`, `lens_hole`, `lens_fov`): a round, concave cone in the front wall, centred on the
  expansion plate's flange window (x 57, y 0, z 107.9 ⚠️), where a camera lens goes. It is Ø14 at the lens and opens at
  90° included to the outer face, so the wall doesn't crop a wide lens. Its 1.2 mm shell is printed with the front piece.
  The lens position is an estimate until a camera is chosen and mounted; with no camera, plug the hole.
- **The LiDAR has its own mount** (`stack.lidar_mount: centre`). It stands on four legs on the plate's standoff holes, with its pad in a hole through the lid, so the hood carries nothing: **the seam is straight at x 0** and each half wraps half way round the pad. Nothing of the mount is above the lid, so either half lifts straight off and the LiDAR doesn't move. The 0.4 mm gap round the pad is covered underneath by the mount's 3 mm drip flange, which sits 0.3 mm under the lid's edge (a labyrinth, not a seal ⚠️; add a foam ring there if water gets in). `lidar_mount: hood` gives the earlier layout: the pad in the front piece, the seam stepped round it.
- **Gasket:** a 4.8 mm inward foot gives a 6 mm land for the foam tape. A Ø6 stub under each screw boss stands on the roof through the foam and stops it at 1.5 mm. That makes the compression set by the screws, not by the plate's ⚠️ standoff height.
- **Screw bosses:** one in each corner, Ø9, with a 45° corbel up into the wall, so the hood prints lid-down with no supports.
  - The M3 × 10 goes through the boss, the 2 mm deck and the 2 mm tub web, replacing the vendor screw that held the deck to the tub web ⚠️.
  - The hole in the boss is 2.7 mm, so the screw threads in a few turns and stays put while you lower the piece. Tighten it through the Ø6.5 hole in the ceiling (`stack.seal_access`, owner 2026-12-18; was Ø4 for a hex key). The hole is wider than the Ø6.2 head bore, so the screw also drops in from above, and a hex key or a screwdriver up to Ø6 fits.
- **Openings:** none in the walls (`stack.wrap_windows` is empty, owner's choice 2026-12-16). The USB-A output, the slide switches and the charge ports are reached by lifting a hood piece off (below). The LiDAR cable slot, the four screwdriver holes and the lens funnel are open (no TPU covers). `stack.wrap_windows: [front, charge]` brings back the two windows with TPU plugs: the front one on the slope for the USB-A and switches, the left one over the charge ports.
  - Better long term: run the USB-A output to the Pi inside the hood, and fit a panel-mount waterproof USB-C for charging ⚠️.
- **Taking it apart:**
  - **Rear piece off** (2 screws; the LiDAR is undisturbed): this exposes the charge ports, the back of the holder, the back of the Pi Zero and the "+" ends of the cells.
  - **Front piece off** (2 screws; the LiDAR is undisturbed too): this opens the front of the holder (USB-A output, slide switches).
  - **Cells:** the mount's arms run 1 mm over the cells, so changing cells means taking the mount off as well: both hood pieces, the 4 leg screws, and unplug the LiDAR cable. The LiDAR comes away on its mount.
- **What it seals, and what it doesn't.** The hood keeps rain and dust off everything above the roof. But its footprint includes the top window's header slot, which opens into the chassis, and the chassis has its own openings: side-wall slots, the bottom plate and the rear-panel holes. Plug the header slot round the Pi header with foam, or seal the chassis separately.
- **The front screws** land near the top-window acrylic's front edge (the window opening runs to x 62.6 in the vendor STL). Check on the rover that they go through aluminium ⚠️.
- **Heat.** With no vents, the Pi Zero and charging losses (about 3–4 W) should warm the inside by an estimated 7–10 K ⚠️. That's fine for the cells. Add a breather vent if condensation shows up.
- **Wi-Fi:** PETG is transparent to it. The Orange Pi's external antenna can go under the hood, clear of the aluminium ([open question 24](../../ai-context/open-questions.md)).
- `stack.seal: false` gives the earlier open-bottom wrap, and `stack.wrap: false` the open deck on printed legs. `stack.split: false` makes the hood one piece.

```powershell
python cad/lidar.py --config cad/config/payload_stack.yaml --render
```

```powershell
python cad/explode.py --config cad/config/payload_stack.yaml
```

```powershell
python cad/tools/stack_drawing.py
```

The printed parts are exported to `cad/out/lidar/stack/` as STL and STEP, in the model's orientation; flip the hood
pieces lid-down in the slicer.
- **PETG** (4 perimeters on the carrier and the mount, 3 on the hood, 30–40 % infill): `dfr0969_carrier`, `stack_lidar_mount` (print it pad-down), `stack_deck` (front piece), `stack_hood_rear`.
- **TPU 95A:** none by default. With `stack.covers: true` the build adds `stack_grommet` and `stack_caps` (one file of four: split it in the slicer), plus `stack_plug_front` / `stack_plug_charge` if the windows are on too.

All dimensions are in `params.Stack`.

**Trade-offs and choices to revisit:**
- **The scan plane is high (188.9 mm).** The beam sees walls, furniture and people's legs, but it passes over anything lower than about 19 cm: shoes, pet bowls, toys, sofa bases. The front SEN0628 ToF ([sensors](README.md)) has to cover the low near-field. To lower the stack:
  - Shorter plate standoffs (the 30 mm is ⚠️ unmeasured; 20 mm is the least that clears the plate's front flange).
  - A lower lid (`stack.standoff`). It already sits 4 mm over the cells; measure the real holder first.
  - Shorter carrier posts (`stack.carrier_post_h`; the USB-C socket under the holder PCB needs about 4).
- **The cable** leaves the connector through the cable slot at y −24.8. It runs down inside the hood to the driver board's H7 port through the top window's header slot. It needs about 250 mm of ZH1.5 ↔ male Dupont cable ⚠️ (H7 is on female Dupont on this unit; route not modelled).
- **Future sensors** must stay below 187.6 mm (the scan band) anywhere within the rover's outline, or go above the LiDAR. The plate's front flange is now inside the hood; the lens funnel in the front piece is where a camera in the flange window looks out (a HUSKYLENS 2 would need its own bracket there, below the band).

### 4.2 Single-payload mounts (no battery pack on the plate)

`cad/` also places the sensor alone, on a printed adapter. Enable it with `payload.d500=true`. `d500_mount=auto` picks
`stack` when the plate and the holder are both fitted, `plate` with the plate alone, and `roof` otherwise.

| | **Roof** | **Plate** |
|---|---|---|
| Where | Front of the deck, just ahead of the upside-down Pi Zero. Axis at x 45.5, y 0. Body 2.4 mm clear of the Pi; the front ear and the adapter overhang the deck bend by up to 7.5 mm | Front of the expansion plate, axis at x 26, y 0, over the plate's Ø11 cross cut-out |
| Adapter fixing | 2 × M3 through the deck's front Ø3.2 holes (x 61.725, y ±28), nuts under the deck ⚠️ access | 2 × M3 through the plate's Ø3.2 pair (x 49.8, y ±18.06) |
| Sensor fixing | 3 × M2 into heat-set inserts in the adapter (the ears are Ø2.5 with Ø4.46 × 2 counterbores) | same |
| Scan plane | 120.9 mm | 152.9 mm (30 mm ⚠️ standoffs) |
| Orientation | Connector left, **sensor 0° backward** (the only fit ahead of the Pi) | Connector right, sensor 0° forward |
| URDF `laser` in `base_link` | x 0.0455, y 0, z 0.0809, yaw π | x 0.026, y 0, z 0.1129, yaw 0 |
| Shadows | None | None |

**Why the roof orientation is backward.** The deck ahead of the Pi Zero runs from x 24 to the bend at x 68, which is
44 mm. The sensor is 46.3 mm long across body and single ear, and 54 mm across the ear pair. Only one orientation fits:
the ear pair front and back, with the rear ear's 8.5 mm offset taking it beside the Pi rather than into it. Code that
reads raw angles on the robot must add 180°.

**The roof mount and the battery pack don't mix.** The DFR0969 on the roof stands 135.3 mm high. It shadows the rear
≈ 114° of the 120.9 mm roof scan, and a riser tall enough to clear it hits the Pi and the holder. Use the stack.

Keep the optical window band, 23.2 to 33.2 mm above the ears, uncovered all the way round.

**Numbers to measure once the sensor arrives** (all ⚠️ in `params.Lidar`): ear thickness (3.5 scaled), connector
height, body corner radius, real mass, and the 0° direction.

## 5. Software

| Layer | What | Notes |
|---|---|---|
| Rover (Orange Pi Zero 2W) | Forward the raw 230400 stream to the server | [architecture](../../project/architecture.md), option A. `/dev/lidar` udev symlink |
| Server, ROS 2 | [`ldlidar_stl_ros2`](https://github.com/ldrobotSensorTeam/ldlidar_stl_ros2), `ld19.launch.py`, `product_name: LDLiDAR_LD19` | **There is no STL-19P entry.** The driver accepts only LD06/LD19/STL27L; LD19 is the match ⚠️ untested. Defaults: topic `scan`, frame `base_laser`, `/dev/ttyUSB0`, 230400, `laser_scan_dir: True`, and a static TF at z 0.18 that must be replaced with the URDF `laser` frame |
| Alternatives | [Myzhar/ldrobot-lidar-ros2](https://github.com/Myzhar/ldrobot-lidar-ros2) (LD06/LD19), Waveshare `ugv_ws` (`LDLIDAR_MODEL=ld19`), [pschatzmann/ldrobot-lidar-stl](https://github.com/pschatzmann/ldrobot-lidar-stl) (Arduino; lists the D500) | |
| Bench test | LDROBOT `ld_desktop` (Windows), device "LDS19", through the kit's CP2102 adapter | [WW] |
| Odometry / SLAM | rf2o_laser_odometry + slam_toolbox on the server | No wheel encoders, so LiDAR odometry is the main motion estimate |

## Open questions

See [open-questions.md](../../ai-context/open-questions.md) #36–#38: the 0° direction and the protocol on real hardware,
the box contents and cable, and whether the floating PWM pin really gives 10 Hz.
