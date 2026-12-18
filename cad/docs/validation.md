# Validation against the vendor files

Run: `python cad/validate.py` (default parameters, vendor STEP boards present), 2026-12-15; sections 1, 3 and 4 re-run
2026-12-18 with the measured wheel.

The model's wheels are the ones measured on this unit (2026-12-18): tyre 80.0 × 43.3, rim 51.17, track 126.68. The
vendor STL's tyres are 81.2 across and its wheel centres 1.6 mm further out on each side. With the motors sitting on
the bottom plate (see [Vendor-model defects](#vendor-model-defects)), the model's body is 0.8 mm lower than the STL's
and its axles 0.6 mm lower. `validate.py` shifts the vendor bodies, and the vendor wheels sideways to the measured
track, by the same amounts before comparing shapes.

## 1. Surface distance, both directions

Points are sampled on one surface, and the distance to the other surface is measured (mm). vendor → model finds
material the model is missing. model → vendor finds material the vendor part does not have (this direction caught
the invented motor tabs of the first version).

| Group | vendor → model p50 / p90 / p99 | model → vendor p50 / p90 / p99 | Limit (p90) | Result |
|---|---|---|---|---|
| Sheet metal and top window (deck, end caps, nose legs, skirts, walls, tub web, acrylic) | 0.00 / 0.02 / 0.03 | 0.00 / 0.02 / 0.18 | 0.25 both ways | OK |
| Bottom plate | 0.00 / 0.00 / 0.06 | 0.00 / 0.00 / 0.05 | 0.25 both ways | OK |
| Tyres | 1.02 / 2.32 / 2.78 | 0.74 / 7.00 / 11.63 | 3.0 vendor → model | OK |
| Rims | 0.80 / 1.95 / 10.59 | 0.57 / 2.45 / 10.13 | 4.0 vendor → model | OK |

The sheet-metal p99 values come from bend-relief and corner fillets of 0.4 to 1 mm on the vendor part. The model
leaves out fillets smaller than 0.6 mm. Tyres and rims are simplified (tread read from a photo, straight spokes, no
inner detail) and are the measured size, not the vendor's, so only vendor → model is graded for them.

## 2. Holes and cut-outs

Each aluminium panel is sectioned at mid-thickness on the same plane in the vendor STL and in the model. Every
opening then comes out as a closed loop. Circles are least-squares fitted, and other cut-outs are compared by
centre and minimum-rectangle size. A loop counts only if a ray through it along the panel normal meets no
material, which drops the vendor mesh's internal faces. Tolerance: 0.15 mm on position and size.

| Panel | Openings | Result |
|---|---|---|
| Deck and top window | Deck 4 × Ø3.2, 4 × Ø2.05; acrylic window 6 × Ø2.6 countersunk to Ø4.6, header slot 51.41 × 5.44 | OK |
| Tub web (under the deck) | 4 × Ø2.4, 6 × Ø2.6 | OK |
| Side walls (each) | 2 dog-bone slots, 2 × 45° nose slots | OK |
| Bottom plate | 24 × Ø2.29, 4 wall-tab slots 22.2 × 2.4 | OK |
| Nose legs (each) | 2 × Ø2.39, 2 wall cross-sections | OK |
| Flanges (each) | 2 slots 8.4 × 3.2 | OK |
| Rear slope | Ø7.98, Ø11.98, 3 × D 6.6/5.88 | OK |
| Front slope | none | OK |

**78 features matched. Worst position error 0.026 mm, worst size error 0.010 mm.** Regenerate the vendor table with
`python cad/tools/measure_vendor.py`.

## 3. Envelope against the vendor dimension drawing and the measured wheels

| Check | Model | Drawing | Result |
|---|---|---|---|
| Overall length incl. antenna | 194.93 | 194.0 ± 1.5 | OK |
| Body length (over the nose bend radii) | 183.08 | 183.0 | OK |
| Overall width over the tyres | 169.98 | 169.98 measured: 76 + 2 × (3.69 + 43.3) (RaspRover drawing 172.4; product page 168) | OK |
| Overall height | 98.83 | 100.0 | OK |
| Deck above the axle | 47.74 | 47.90 (drawing 88.50 − STL axle 40.6) | OK |
| Tub underside below the axle | 7.00 | 6.90 (STL axle 40.6 − drawing 33.70) | OK |
| Bottom plate width at the motors | 81.60 | 81.60 | OK |

## 4. Interference, all pairs

Every pair of parts whose bounding boxes overlap is intersected: 301 pairs (2026-12-18). Sheet metal, motors, clamps,
wheels (tyre, rim, hex coupler, hub screw),
boards, header, rear panel and antenna share no volume. Parts that should touch do so face to face:
- motor on the bottom plate;
- flange on nose leg;
- wall edges on the end-cap inside faces;
- web between the walls.

**Vendor driver-board STEP (seen 2026-12-18):** its own bodies overlap each other (`driver_board_smd` ×
`driver_board_metal` 129 mm³ and smaller ones, `driver_board_pins` × `gpio_header` 0.24 mm³), and one pair
(`driver_board_smd` × `driver_board_ics`) makes the OCC boolean fail; `validate.py` now reports that pair as SKIP
instead of crashing. These are inside the vendor file, the same at the old and the new heights, and make the run
exit 1.

**Remaining: UPS module × the four motor clamps (136 mm³ each).** The vendor STL has no UPS module. Its position
(`electronics.ups_x`, cells down on the bottom plate) is an estimate (⚠️). The clear length between the clamps is
72.6 mm, while the UPS holder is about 77 mm, so the real module must sit higher, offset or elsewhere. Measure it on the
robot and update `electronics` in `params.py`.

A photo of the open compartment ([power: mounting](../../docs/subsystems/power/README.md#mounting-in-the-chassis))
confirms the orientation the model uses: cells down toward the bottom plate, cell axes along x, holder roughly centred.
It also shows that the module is fixed to the tub, not to the bottom plate, which comes away with the motors on it. The
clash is only at the holder's corners (x 36.2 to 38.9, |y| 24.7 to 30, below the clamp tops at z 47.1). The module
cannot rise above the clamps, because 23.1 mm of module would then reach the driver board (lowest part z 63.1). So the
fix is in plan. The product images rule out a smaller holder: it is a full 77.6 × 60 rectangle with square,
full-height corners, as in the STEP ([power: mounting](../../docs/subsystems/power/README.md#mounting-in-the-chassis)).
The holder is 60 wide in a 72 mm tub, so moving it sideways would only swap one pair of clamps for the other. That
leaves the clamps. The real clamps are shorter than 24.6 mm along x (clear length needs ≥ 77.8, so clamp ≤ about
19 mm), or they sit further out than the wheel centres. Measure the clamp length and its x position on the plate.

## Vendor-model defects

The vendor STL contradicts itself in a few places. The model keeps the parts apart instead of copying these.

| Where | Vendor STL | Model |
|---|---|---|
| Motors on the bottom plate | Axle 40.6 − 5 = 35.6, plate top 35.8: the gearboxes are 0.2 mm into the plate | Motor sits on the plate. Tyre OD 80.0 (measured; STL 81.2), so axle 40.0, clearance 33.0 and deck 87.74 (⚠️ derived, drawing 33.70 / 88.50) |
| Wheels | Tyre 81.2 × 42.5, rim 53.7, centres ±64.95, 7 mm hex nut on the hub face, rim press-fit on the shaft | Measured on this unit: tyre 80.0 × 43.3, rim 51.17, centres ±63.34, 12 mm hex coupler on the shaft, M3 hub screw |
| Wall top corners | Reach x = ±69.2 at z 84.5 to 86.3, 2 mm² into each end-cap bend | Wall edge follows the end-cap inside face |
| Bottom-plate flange | Lies 0.01 mm inside the nose leg | Flange top on the leg's outer face: the nose is placed from the plate (flat length 128.0), body 183.08 |
| Top window | Fused into the deck: the acrylic and the aluminium are one body, with the window edge as internal faces | Separate acrylic part in the deck opening, 0.1 mm clearance per side (⚠️ design choice) |
| Motor clamp | Lip 0.6 mm past the wall's inside face, 0.09 off-centre in the motor window | Lip only in the window, centred |

## Parameter robustness

Built with `wheels.track=125`, `wheels.wheelbase=102`, `chassis.deck_height=95`, `drivetrain.encoder=true`,
`payload.expansion_plate=true`, `payload.pi_zero=true`, `electronics.use_vendor_step=false`. All 79 parts are valid
solids. The all-pairs interference check finds no overlap.
- The motors move with the track, since the wheel sits on the shaft.
- The bottom-plate ears stop at the flange bend.
- The nose grows with the deck (body 189.64).

Limits: the wheelbase fits up to about 103 mm. Beyond that the motor clamps and wall tabs reach the bottom-plate
flange bends, so the plate itself would have to be longer (`chassis.bottom_flat_length`).
