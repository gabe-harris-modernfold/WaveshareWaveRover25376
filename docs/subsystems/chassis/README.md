# Chassis

| Item | Value | Source |
|---|---|---|
| Outline | 194 × 168 × 100 mm | product page |
| Ground clearance | 33.70 mm (the product page's "chassis height"; vendor drawing and STL show it is ground → tub underside) | vendor drawing, STL |
| Deck height | 88.5 mm above ground | vendor drawing, STL |
| Upper surface area | 17 551 mm² | product page |
| Mass | 860 g (Amazon lists 1.18 kg incl. packaging) | product page, CR |
| Material | 2 mm 5052 aluminium alloy | product page |
| Payload | 0.8 kg (turning becomes marginal well before this, see drivetrain) | product page, CR |
| Climb / step | 22° / 40 mm (lightly loaded) | product page |
| Turning radius | 0 m (in-place) | product page |
| Suspension | Shock-absorbing motor mounts | product page |
| Ingress | Not waterproof; avoid severe impact | RaspRover wiki |

## Mounting

- The **expansion plate (EP)** takes a Raspberry Pi 4B / 5 / Zero, Jetson Nano / Orin Nano, an LD19 or STL-27L LiDAR, and a pan-tilt.
- The Pi mounts **upside down** on the driver board's 40-pin header. Pi 4B standoffs are reported missing or short.
- Keep the centre of gravity low: tall payloads (RoArm-M2) tip the rover under hard acceleration.

## Parametric CAD model

[`cad/`](../../../cad/README.md): CadQuery model of the whole rover (shell, skirts, walls, tub web, bottom plate,
wheels, N20 motors, boards, expansion plate), checked against the vendor STL. The sheet-metal surfaces are within
0.02 mm (p90), and all 78 holes and cut-outs within 0.03 mm. `python cad/build.py --render`.

The case is 2 mm sheet with an outside bend radius of 2 mm and sharp inside corners. Over the driver board the deck
has a 123 × 71 mm opening filled by a flush, 2 mm tinted acrylic window. The window carries the driver-board screws
(Ø2.6, countersunk to Ø4.6) and the slot for the 40-pin header, and it rests on the tub web. The bottom plate is flat, with ears to 81.6 mm under the gearboxes.
Hole table: [`geometry/dimensions.md`](../../../geometry/dimensions.md#aluminium-case-holes).

## Drawings and models (in repo)

| File | Content |
|---|---|
| `geometry/chassis/WAVE_ROVER_chassis.dxf` / `.pdf` | Chassis outline and hole pattern |
| `geometry/chassis/WAVE_ROVER_model.stl` | Full 3D model |
| `geometry/mounting-plate/WAVE_ROVER-EP_mounting_plate.dxf` / `.pdf` | Expansion plate holes |
| `geometry/rasprover-reference/*` | RaspRover (same chassis plus Pi kit), Fusion 360 `.f3z` and STEP |

Product photos: `docs/images/wave-rover/`. Dimension figures are `WAVE-ROVER-details-size-1.jpg` and `-size-2.jpg`.
