# Dimensions

All values in mm unless noted. **Sources:** PP = product page; FW = firmware constant; DXF = measured from the vendor
drawing in this folder (verified 1:1 against the 49 × 58 mm driver-board hole pattern); CR = community.

## Overall

| Dimension | Value | Source |
|---|---|---|
| Length × width × height | 194 × 168 × 100 | PP |
| Ground clearance (ground → tub underside) | 33.70 / 33.8 | DWG (vendor dimension drawing; the product page calls it "chassis height") / STL |
| Deck height (ground → deck top) | 88.50 / 88.54 | DWG / STL |
| Body length (nose to nose, over the r 2 nose bends) | 183.0 / 183.1 | DWG / STL |
| Deck | 136 (y) × 136 (x) between bends, 2 mm sheet, with a 123.2 × 70.9 opening for the top window | DWG, STL |
| Top window | Tinted acrylic, 2 mm, flush with the deck top, over the driver board. Outline: `cad/wave_rover_cad/outlines.py` (`DECK_WINDOW`), x −60.60 to 62.61, y −39.68 to 31.24 | photos, DWG, STL |
| Bottom plate width over the ears under the gearboxes | 81.6 (side walls 76 over the outside faces) | DWG, STL |
| Upper surface area | 17 551 mm² | PP |
| Mass (no cells) | 860 g | PP |
| Mass, 3 × 18650 | ≈ 3 × 47 g = 141 g (typical cell) | A |

## Wheels and drive geometry

| Dimension | Value | Source |
|---|---|---|
| Tyre diameter / width | 80.0 / 43.3 | Calipers on this unit, 2026-12-18 (PP 80 / 42.5) |
| Wheel radius | 40.0 | PP |
| Hub (drawing) diameter | 51.1 | DXF |
| Hub bolt circle | 10 × Ø3.3 holes on ~45 mm PCD, Ø4.0 centre | DXF |
| **Wheelbase** (front–rear axle) | **97.0** | DXF (hub centres at x = −611.52 / −514.52) |
| **Track width** (left–right wheel centres) | **125** | FW (`TRACK_WIDTH = 0.125`, mainType 1); **measured 126.7** on this unit (tyre middle 25.34 out from the side wall, calipers 2026-12-18); the vendor STL has **129.9** (wheel centres ±64.95; 172.4 over the tyres, = RaspRover drawing 172.4) |
| Effective skid-steer track | TBD (typically 1.2–1.6 × geometric) | calibrate |
| Ground clearance | 33.7 | DWG, STL |
| Motor body / shaft | 34 × 12 / 4 × 10 D-shaft | WK |

## Hole patterns

| Pattern | Holes | Spacing | Source |
|---|---|---|---|
| Driver board mount (top window) | 4 × Ø2.6, 90° countersink to Ø4.6 on top, through the acrylic and the tub web | 49 × 58 | DXF (concentric 2.5 / 2.6 / 4.6 circles), STL; matches the GD spec |
| Driver board (board itself) | 4 × Ø3.0 | 49 × 58, board 65 × 65 | GD, DXF |
| Top window, extra pair | 2 × Ø2.6, countersunk to Ø4.6 | 40 apart (y), at x −51.06 | DXF, STL |
| Deck corners | 4 × Ø3.2 | 56 × 123.45 | DXF, STL |
| Deck, outer pair rows | 4 × Ø2.05 | 86 × 58 (Jetson carrier pattern) | STL |
| Expansion plate: Jetson Nano / host | Ø2.6 | 58 × 86 | DXF (Jetson Nano carrier pattern) |
| Expansion plate: Raspberry Pi | Ø2.6 | 58 × 49 (shared holes) | DXF |
| Expansion plate: LiDAR / accessory | Ø3.2 pairs | 40, 34, 36.1 spacings | DXF |
| Expansion plate: centre | 1 × Ø6.0 | n/a | DXF (cable pass / pan-tilt) |
| Expansion plate: front flange | 2 × Ø2.75 near the bottom, 2 hook slots (2.16 wide, Ø2.32 end) open at the top | holes ≈ 21.3 apart, hooks 21.0 apart; flange 42.2 at the plate, 32 below the shoulders ⚠️ | DXF top view (widths), [front view](mounting-plate/EP_flange_front_view.png) (depths, unscaled ⚠️) |
| UPS Module 3S | 4 × Ø3.1 | 86 × 46 (board 93 × 60) | DXF |

## Aluminium case holes

Measured from the vendor STL (`geometry/chassis/WAVE_ROVER_model.stl`): each panel is sectioned at mid-thickness and
every hole circle-fitted (residual ≤ 0.01 mm). Coordinates are `base_footprint` (x forward, y left), mm. Regenerate
with `python cad/tools/measure_vendor.py`.

| Panel | Feature | Size | Position |
|---|---|---|---|
| Deck | 4 holes | Ø3.19 | x ±61.725, y ±28 |
| Deck | 4 holes | Ø2.04 | x 6.36 and −51.64, y ±43 |
| Deck | Opening for the top window | 123.21 × 70.92 overall, corner radii 0.6 to 1.5 | x −60.60 to 62.61, y −39.68 to 31.24 |
| Top window (acrylic) | 6 holes, 90° countersink to Ø4.6 | Ø2.59 | x 20.38 and −37.62, y ±24.5 (board); x −51.05, y ±20 |
| Top window (acrylic) | 2×20 header slot | 51.41 × 5.44 | centre x −8.55, y −24.6 |
| Tub web (2 mm under the deck) | 4 holes | Ø2.39 | under the deck's Ø3.2 holes |
| Tub web | 6 holes | Ø2.59 | under the window's countersunk holes (the window rests on the web) |
| Side walls | Dog-bone slots (3.2 wide, 7.2 in the middle) | 40.5 and 31.6 long | x 54.92 and −59.37, 33.7 above the plate top |
| Side walls | 45° slots near the nose | 13.1 × 2.9 | x ±83.58 |
| Side walls | Driver-board window (open to the top) | x −37.41 to 20.16 | bottom 30.12 above the plate top, r 1.6 corners |
| Bottom plate | 24 holes | Ø2.29 | x ±(48.5 ± 9.3), y ±20.1 / ±24.5 / ±28.9 |
| Bottom plate | 4 wall-tab slots | 22.2 × 2.4 | x ±48.5, y ±37.2 |
| Nose legs | 2 holes each | Ø2.39 | y ±24.5 |
| Bottom-plate flanges | 2 slots each | 8.4 × 3.2 | y ±24.5, matching the leg holes |
| Rear slope | DC5521 charging jack (M8 panel jack) | Ø7.98 | y −15.24 |
| Rear slope | Power ON/OFF button (12 mm latching metal push button) | Ø11.98 | y 0 |
| Rear slope | 3 D-holes (SMA): Wi-Fi antenna, then two capped "reserved interfaces" for host Wi-Fi antennas | Ø6.6, 5.88 across the flat | y −28.2 (antenna), 15.24, 28.2 |

## Driver board

65 × 65 mm. Hole spacing 49 × 58. Dimension callouts in the DXF: 6.26, 8.99, 49.0, 52.51, 56.01 (connector offsets).

## Still unknown (measure on the real robot)

- IMU position and orientation relative to `base_link`.
- Expansion-plate height above `base_link` (sets the LiDAR z).
- Centre of mass with your payload.
