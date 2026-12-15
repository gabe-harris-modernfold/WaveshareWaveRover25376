# Dimensions

All values in mm unless noted. **Sources:** PP = product page; FW = firmware constant; DXF = measured from the vendor
drawing in this folder (verified 1:1 against the 49 × 58 mm driver-board hole pattern); CR = community.

## Overall

| Dimension | Value | Source |
|---|---|---|
| Length × width × height | 194 × 168 × 100 | PP |
| Chassis (body) height | 33.70 | PP |
| Upper surface area | 17 551 mm² | PP |
| Mass (no cells) | 860 g | PP |
| Mass, 3 × 18650 | ≈ 3 × 47 g = 141 g (typical cell) | A |

## Wheels and drive geometry

| Dimension | Value | Source |
|---|---|---|
| Tyre diameter / width | 80.0 / 42.5 | PP |
| Wheel radius | 40.0 | PP |
| Hub (drawing) diameter | 51.1 | DXF |
| Hub bolt circle | 10 × Ø3.3 holes on ~45 mm PCD, Ø4.0 centre | DXF |
| **Wheelbase** (front–rear axle) | **97.0** | DXF (hub centres at x = −611.52 / −514.52) |
| **Track width** (left–right wheel centres) | **125** | FW (`TRACK_WIDTH = 0.125`, mainType 1); consistent with 168 − 42.5 = 125.5 |
| Effective skid-steer track | TBD (typically 1.2–1.6 × geometric) | calibrate |
| Ground clearance | TBD | measure |
| Motor body / shaft | 34 × 12 / 4 × 10 D-shaft | WK |

## Hole patterns

| Pattern | Holes | Spacing | Source |
|---|---|---|---|
| Driver board mount (chassis) | 4 × Ø4.6 (clearance) | 49 × 58 | DXF, matches the GD spec |
| Driver board (board itself) | 4 × Ø3.0 | 49 × 58, board 65 × 65 | GD, DXF |
| Chassis small holes | 6 × Ø2.6 | 49 × 58 group with extra pair | DXF |
| Chassis | 4 × Ø3.2 | 56 × 123.45 | DXF |
| Expansion plate: Jetson Nano / host | Ø2.6 | 58 × 86 | DXF (Jetson Nano carrier pattern) |
| Expansion plate: Raspberry Pi | Ø2.6 | 58 × 49 (shared holes) | DXF |
| Expansion plate: LiDAR / accessory | Ø3.2 pairs | 40, 34, 36.1 spacings | DXF |
| Expansion plate: centre | 1 × Ø6.0 | n/a | DXF (cable pass / pan-tilt) |
| UPS Module 3S | 4 × Ø3.1 | 86 × 46 (board 93 × 60) | DXF |

## Driver board

65 × 65 mm. Hole spacing 49 × 58. Dimension callouts in the DXF: 6.26, 8.99, 49.0, 52.51, 56.01 (connector offsets).

## Still unknown (measure on the real robot)

- Ground clearance.
- IMU position and orientation relative to `base_link`.
- Expansion-plate height above `base_link` (sets the LiDAR z).
- Centre of mass with your payload.
