# Chassis

| Item | Value | Source |
|---|---|---|
| Outline | 194 × 168 × 100 mm | product page |
| Chassis height | 33.70 mm | product page |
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

## Drawings and models (in repo)

| File | Content |
|---|---|
| `geometry/chassis/WAVE_ROVER_chassis.dxf` / `.pdf` | Chassis outline and hole pattern |
| `geometry/chassis/WAVE_ROVER_model.stl` | Full 3D model |
| `geometry/mounting-plate/WAVE_ROVER-EP_mounting_plate.dxf` / `.pdf` | Expansion plate holes |
| `geometry/rasprover-reference/*` | RaspRover (same chassis plus Pi kit), Fusion 360 `.f3z` and STEP |

Product photos: `docs/images/wave-rover/`. Dimension figures are `WAVE-ROVER-details-size-1.jpg` and `-size-2.jpg`.
