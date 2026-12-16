# DFR0969 2-Way 18650 Battery Holder: what DFRobot publishes

**No schematic, datasheet, wiki page, STEP or part numbers are published for this board** (checked 2026-12-16: the
[product page](https://www.dfrobot.com/product-2578.html) has an empty "Resource" tab, and `wiki.dfrobot.com/dfr0969/`
and the SKU-named wiki URL both return 404). Everything below is read from the product page text and from five images on
it, saved in [`geometry/dfr0969/`](../../geometry/dfr0969/). The images are © DFRobot, kept here for internal reference.

Anything not printed on the page or drawn on the images is marked ⚠️. Circuit statements are **inferred from the pictures**,
not from a schematic.

## What the product page says

| Item | Value |
|---|---|
| Name | "2-Way 18650 Battery Holder"; silkscreen "18650 Lithium Battery Shield". SKU **DFR0969**, $9.90 |
| Cells | Two 18650 Li-ion, **not included** (shipping list: "2-Way 18650 Battery Box × 1") |
| Output | **5 V 2 A (max 3 A, "3 A is not recommended")**; **3.3 V 1 A**. 1 × USB-A, 5 × 5 V pads, 5 × 3.3 V pads |
| Input | Micro-USB and USB Type-C (charging) |
| Protection | Overcharge, over-discharge, reverse connection |
| Button | Light press = on. Two presses within 1 s = off |
| HOLD / NORMAL switch | NORMAL: the module shuts off by itself when the output current is too low. HOLD: it keeps the output on until over-discharge protection trips |
| Notes | Max current 3 A (not recommended); output depends on cell quality. Do not mix brands; keep both cells at similar voltage |
| Not published | Input voltage and current, charge current, IC part numbers, efficiency, idle current, weight, operating temperature, connector pitch of the pads (measured 2.54 mm on the drawing) |

## Board views

| File | View |
|---|---|
| [`DFR0969_dimension.png`](../../geometry/dfr0969/DFR0969_dimension.png) | **Dimension drawing**, top (cell) side |
| [`DFR0969_board_front_overview.png`](../../geometry/dfr0969/DFR0969_board_front_overview.png) | Front (cell side) render: clips, switches, USB-A |
| [`DFR0969_board_back_overview.png`](../../geometry/dfr0969/DFR0969_board_back_overview.png) | Back (component) side render: 5 V and 3V3 pads, micro-USB, Type-C, power chips, level LEDs, "nut post" corners |
| [`DFR0969_led_discharging.png`](../../geometry/dfr0969/DFR0969_led_discharging.png), [`DFR0969_led_charging.png`](../../geometry/dfr0969/DFR0969_led_charging.png) | Level LED tables (transcribed below) |

## Dimensions (from the drawing)

Module frame: **u** along the 103.5 mm length (0 at the cell "+" end, 103.5 at the USB-A end), **v** across the 48 mm
width (0 at the 3V3 edge, 48 at the 5 V edge). Drawing values are marked **DWG**; positions read off the drawing with a
ruler (±0.5 mm) are **DRW**.

| Feature | Value | Basis |
|---|---|---|
| Board | **103.50 × 48.00 mm**, corner radius about 4.5 mm ⚠️ | DWG |
| Mounting holes | 4, at (4.0, 7.5), (4.0, 40.5), (99.5, 7.5), (99.5, 40.5). **95.50 × 33.00 mm** pattern | DWG |
| Hole size | The drawing shows a Ø4.7 outline. The render shows a Ø3 bore in a Ø5.9 pad with the label "nut post" ⚠️ treat as **M3, measure** | DRW |
| Pad rows | 2 rows × 5 pairs, rows **1.80 mm** from the long edges. 5 V row at v = 46.2, 3V3 row at v = 1.8 | DWG |
| Pair positions | First "−" pad at u = **34.23** (30.23 from the left hole centre), then every **11.13 mm**. "+" square pad **2.54 mm** after the "−" round pad | DWG |
| USB output (USB-A) | Centre line at v = 24.0 (the drawing's 24.00 mm mark), receptacle at the +u edge | DWG / DRW |
| HOLD / NORMAL switch | u = 90.5 (**9.00 mm** left of the right holes), v ≈ 42.9 | DWG / DRW |
| ON/OFF switch | u = 91.4 (**12.09 mm** from the right edge), v ≈ 4.8 | DWG / DRW |
| Charge inputs (back side, v = 48 edge) | Type-C at u ≈ **14.3**, micro-USB at u ≈ **26.8** (drawing marks 10.50 + 12.30 from the left hole) | DWG |
| Cell axes | v = 24 ± 9.7 (two cells side by side), along u, both "+" toward u = 0: **cells in parallel** | DRW: ⊕/⊖ silkscreen |
| Positive clips / negative springs | + at u ≈ 4.5–14.4, − at u ≈ 79.6–88.2 ⚠️ | DRW |
| Level LEDs | 4, on the back near the v = 0 edge, u ≈ 15–25 | DRW |
| Height | **Not published.** Model uses 2 mm acrylic base + 8 mm posts ⚠️ + 1.6 mm PCB + cell tray: about 46.7 mm above the roof with cells at a 15 mm standoff ⚠️ | ⚠️ |

## Pad map

Both rows use the same order, left to right in the drawing: round pad **−** (GND), square pad **+**.

| Row | Silkscreen | Voltage |
|---|---|---|
| v = 46.2 (top of the drawing, with the Micro/Type-C inputs) | "5V" | 5 V (2 A budget, shared with the USB-A port ⚠️) |
| v = 1.8 | "3V3" | 3.3 V (1 A) |

Pads are unpopulated plated holes. No header is supplied ⚠️.

## Battery level LEDs (LED1 to LED4, transcribed from the two tables)

| Battery | Discharging (steady) | Charging |
|---|---|---|
| 0 to 25 % | LED1 on | LED1 blinks |
| 26 to 50 % | LED1, LED2 on | LED1 on, LED2 blinks |
| 51 to 75 % | LED1 to LED3 on | LED1, LED2 on, LED3 blinks |
| 76 to 100 % | all four on | LED1 to LED3 on, LED4 blinks. All steady when full |

## What the pictures suggest about the circuit ⚠️ (inferred, not verified)

- **Two cells in parallel**, giving a single-cell pack (3.0 to 4.2 V). Both cell positions carry the same ⊕ and ⊖ marks, and the
  clips are labelled "Positive" and "Negative" with one lead each. This is why "5 V 2 A" needs a boost converter.
- **Back side parts:** one power inductor (about 6 × 6 mm) and a small QFN-type IC beside it (probably the boost/charge
  controller), a SOT-223 part (possibly the 3.3 V regulator), 4 level LEDs, and the two charge connectors. No part is
  legible, so none is identified.
- **Switches:** the front render shows a slide-type switch labelled "Mode Switch HOLD/NORMAL" and a second control
  labelled "Button ON/OFF" (the page text calls it a button you press lightly). Its real type is unconfirmed.
- **No battery data output** is listed: no I²C, UART or analog pad appears on the drawing. The level is visible only on the LEDs.

## Open items

Tracked in [open question 33](../../docs/ai-context/open-questions.md). To close them: weigh and measure the board, trace
the pads, read the IC markings, and measure the 5 V and 3.3 V rails, the idle shut-off, and the NORMAL-mode threshold.
