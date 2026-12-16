# Power: UPS Module 3S + driver-board regulation

The rover runs from three 18650 cells in a Waveshare **UPS Module 3S** board, which charges while running and
feeds the driver board through an XH2.54 lead.

**Sources:**

- [UPS Module 3S wiki](https://www.waveshare.com/wiki/UPS_Module_3S)
- schematic `hardware/schematics/UPS_Module_3S_schematic.pdf`, transcribed in [UPS_Module_3S.md](../../../hardware/schematics/UPS_Module_3S.md)
- [community field review §5](../../references/community-field-review.md)

**Geometry:** `geometry/ups-module/` (DXF, STEP). **Images:** `docs/images/ups-module-3s/`.

## UPS Module 3S

| Item | Value |
|---|---|
| Cells | 3 × 18650 Li-ion in series, **not included** |
| Outputs | Battery voltage (XH2.54), 5 V 5 A (Type-C + header), 3.3 V 300 mA (header) |
| 5 V regulator | SY8286 synchronous buck (≈5.2 V), "up to 5 A continuous"; 3.3 V from an RT9193 |
| Protection | S-8254AA (3-cell) driving back-to-back AO4407A P-FETs on the + side; current sensed by 2 × 0.01 Ω on the − side. Overcharge, over-discharge, overcurrent, short circuit |
| Balancing | One HY2213-BB3A per cell switching a 62 Ω bleed resistor through an SI2302 |
| Reverse-cell LEDs | Three WARNING LEDs, lit only when a cell is reversed |
| Monitoring | INA219 @ **0x41**, 0.1 Ω shunt, true bidirectional battery current, on the 4 × 2 I²C header via an NDC7002N level shifter (solder jumper selects 3.3 / 5 V) |
| Charger | **12.6 V 2 A only** (DC5521). Cannot charge from 5 V. The board has **no charger IC**: input → 3 A PTC fuse → SMAJ13A TVS → ideal diode → battery, so the adapter itself must be a CC/CV Li-ion charger. Never use a plain 12 V supply |
| Size | 60 × 93 mm, Ø 3.0 mm holes |
| Interfaces | DC5521 in · XH2.54 battery out · Type-C 5 V out · header (5V, 3V3, SDA, SCL, GND) · switch · BOOT |

### LEDs

| LED | Meaning |
|---|---|
| Red | Charging |
| Green | Fully charged (may blink when nearly full) |
| Off while on charger | Possible short circuit |
| Cell LED lit at insertion | That cell is **reversed**. Do not charge (explosion risk) |

### Safety rules (vendor)

1. Check the cell LEDs on first insertion. Lit means reversed.
2. No output after first inserting cells: press **BOOT** to wake the protection IC.
3. Charge only with the supplied 12.6 V 2 A supply.
4. Stop using a cell whose positive insulation ring is damaged. Remove cells by prying the negative end.
5. Install the acrylic insulating board under the module before use.
6. Don't mix old and new cells or brands. Replace cells after their rated cycles or 2 years.

## Battery facts

| Item | Value |
|---|---|
| Pack voltage | 12.6 V full · 11.1 V nominal · ~9.0 V UPS cutoff |
| "7800 mAh" | Marketing: 3 × 2600 mAh summed. Series cells add volts, not mAh. A 3 × 2600 mAh pack is 2600 mAh @ 11.1 V ≈ 29 Wh |
| Recommended cells | Flat-top, unprotected, high-drain, ≈ 65 mm (Panasonic NCR18650GA, Samsung 30Q, Molicel P28A) |
| Runtime estimate | `h ≈ (Wh × 0.75) / (≈1 W board + 2.6–6.5 W motors + host W)` |
| Reported runtimes | Pi Zero 2 W line follower: 30–40 min. Jetson Orin Nano 15 W SLAM: ~56 min (3 × 3500 mAh) |

## Choosing cells: Samsung 30Q vs Molicel P28A

Source: Shenzhen EMB Technology, [Samsung 30Q vs Molicel P28A](https://www.lithiumlifepo4-battery.com/blog/samsung-30q-vs-molicel-p28a-which-18650-battery-cell-is-better-for-your-application-430208.html),
dated 2026-10-30, read 2026-12-16. **This is a cell seller's blog post. It cites no datasheets or test data**, so every
figure below is ⚠️ until checked against the Samsung and Molicel datasheets.

| Item | Samsung INR18650-30Q | Molicel INR18650-P28A |
|---|---|---|
| Capacity (article says "nominal" and "typical", rate not given) | 3000 mAh | 2800 mAh |
| Nominal / charge / cut-off voltage | 3.6 / 4.2 / 2.5 V | 3.6 / 4.2 / 2.5 V |
| Max continuous discharge | 15 A ("under specified conditions", not stated) | 35 A |
| Weight | max 48 g | about 46 g |
| 3S pack energy (3.6 V × 3 × capacity) | about 32 Wh | about 30 Wh |
| Article's use case | Capacity per cell, balanced energy and power: e-bikes, portable power, general packs | High continuous current: power tools, high-power packs |
| Not in the article | Internal resistance, pulse rating, cycle life, temperature range, dimensions, **top type** (the UPS needs flat-top, see above) | Same |

**What this means for the WAVE ROVER (derived ⚠️).** The pack current is small for either cell. Stock: four N20s at
stall draw about 4 × 0.45 A = 1.8 A, plus the board and the Pi at well under 1 A from the pack. With encoder N20s
(about 1.1 A stall each, [chips.md](../../../hardware/chips.md)) the worst case is about 4.4 A plus the host. That is
inside the 30Q's 15 A rating with a wide margin, so the P28A's 35 A goes unused. **Prefer the Samsung 30Q**: about 7 %
more energy, so more runtime. The P28A remains a fine choice if it is easier to buy genuine. Either way, buy from a
reputable battery seller, check the cells are flat-top, and buy three from the same batch.

### Counterfeit cells

No genuine 18650 exceeds about 3500–3600 mAh. A cell labelled 5000, 9900 mAh or more is fake or relabelled, and
typically measures about 800–2000 mAh with poor current capability and weak or missing protection. In this rover that
means heavy voltage sag at motor start or stall (UPS trips, ESP32 brown-outs), short runtime, and unbalanced cells in the
3S string. Quick checks: a genuine 18650 weighs about 45–48 g (fakes are often 20–35 g); a capacity test on a charger
that measures mAh; a brand and model printed on the wrap.

**Owned cells (owner, 2026-12-16):** labelled "9900mAh 3.7V", brand not recorded. By the rule above they are not
genuine high-drain cells. **Do not use them in the 3S drivetrain pack.** At most, use them in the low-current
DFR0969 holder after a weight and capacity check ([open question 35](../../ai-context/open-questions.md)).

## Driver-board regulation

See [controller §5](../controller/README.md#5-power-tree). Input 7–13 V passes through the AO4407 reverse FET, then
splits to the motors (TB6612 VM), the servo bus, the MP8759 5 V/5 A host buck, and 3.3 V / 1.8 V logic.

## INA219 (driver board)

| Item | Value |
|---|---|
| Address | 0x42 on I²C SDA 32 / SCL 33 |
| Shunt | 0.01 Ω; PG_320 (±320 mV → ±32 A range); bus range 16 V; ADC BIT_MODE_9 |
| Reported | `T:1001.v` = bus V + shunt mV / 1000 |
| **Measures** | The shunt sits between `DC_IN` and `VIN`, and `VIN` feeds only the 5 V buck. **Voltage = pack voltage; current = host/logic 5 V branch only. Motor and servo current is not measured.** For true battery current, read the UPS INA219 (0x41) |
| Offset | Reads ~0.65 V under the pack voltage (input drop) |
| Thresholds (pack-referenced) | Warn 10.5 V, stop 9.9 V. Subtract ~0.65 V when comparing with `v` |

## DFRobot DFR0969: 2-way 18650 holder with 5 V and 3.3 V outputs (owned, not yet mounted)

A separate small battery module, **not** a replacement for the UPS Module 3S. **Role (owner answer, 2026-12-16): an
independent 5 V supply for the rover's Pi Zero 2 W and the sensors on it**, so motor sag or a UPS protection trip cannot
reset the host (BOM upgrade #3, "separate host power"). **Owned (owner answer, 2026-12-16), not yet mounted.** The owner's 18650s are labelled "9900mAh 3.7V", which no genuine cell
can be ([counterfeit cells](#counterfeit-cells)); check them before use here
([open questions 33 and 35](../../ai-context/open-questions.md)). Powering a pulled sensor trailer from it is a possible later use.

Source: [DFRobot product-2578](https://www.dfrobot.com/product-2578.html), read 2026-12-16. The page lists no wiki,
datasheet, schematic or dimensions ⚠️.

| Item | Value | Source |
|---|---|---|
| SKU / price | **DFR0969**, $9.90 (volume: $9.70 at 3+, $9.50 at 5+, $9.20 at 10+) | Product page |
| Cells | 2 × 18650 Li-ion, **not included** (shipping list is the holder only). **In parallel**: both cell slots carry the same ⊕ left / ⊖ right marks on the drawing ⚠️ (the page does not say). So the pack is 1S, 3.0 to 4.2 V, and a boost stage makes the 5 V | Product page, drawing |
| Outputs | **5 V 2 A** (max 3 A, "3 A is not recommended"), **3.3 V 1 A**. Connectors: 1 × USB, 5 × 3.3 V ports, 5 × 5 V ports | Product page |
| Charging | Micro-USB or USB Type-C input. Charge current is not listed ⚠️ | Product page |
| Protection | Overcharge, over-discharge, reverse connection. Short-circuit and over-current are not listed ⚠️ | Product page |
| Indicators / control | Charge LED (blinks while charging, stops when full), LED1 to LED4 battery level. Button: light press on, two presses within 1 s off | Product page |
| **HOLD / NORMAL switch** | NORMAL shuts the output off when the load current is too low. HOLD keeps the output on until over-discharge protection trips | Product page |
| Notes | Do not mix cell brands, keep the two cells at similar voltage. Output depends on cell quality | Product page |
| Size | **103.5 × 48 mm** board, corner radius about 4.5 ⚠️. Height and weight not published ⚠️ (model: about 47 mm above the roof with cells, 163 g with cells) | Drawing |
| Mounting holes | **4 holes on a 95.5 × 33.0 mm pattern**, 4.0 mm from the short edges and 7.5 mm from the long edges. Drawn Ø4.7; the "nut post" bore looks like M3 ⚠️ measure | Drawing |
| Pad rows | 5 pairs "− ○ □ +" on each long edge, 11.13 mm apart, 2.54 mm between the two pads of a pair, 1.8 mm from the edge. 5 V row on the v = 48 side (with the charge inputs), 3V3 row on the v = 0 side. Unpopulated holes, no header supplied | Drawing |
| Charge inputs | Type-C and micro-USB, on the back (component) side at the 5 V-row edge, 14.3 and 26.8 mm from the left end | Drawing |
| Level display | 4 LEDs on the back, tables in the [schematic notes](../../../hardware/schematics/DFR0969_DFRobot.md#battery-level-leds-led1-to-led4-transcribed-from-the-two-tables). **No data output** (no I²C, UART or analog pad on the drawing) | Page, drawing |
| Schematic / STEP | **None published** (empty Resource tab, wiki 404). See [DFR0969_DFRobot.md](../../../hardware/schematics/DFR0969_DFRobot.md). Parametric model: `cad/wave_rover_cad/battery_holder.py` | n/a |

Design notes (⚠️ all derived, not tested):

- **Use HOLD, not NORMAL.** A Pi Zero or a radar in idle draws little, and NORMAL mode could switch the supply off
  under a light load.
- **Check the headroom.** The Pi Zero 2 W peaks around 1 A and the HUSKYLENS 2 is 1.5 to 3 W (about 0.3 to 0.6 A at 5 V), so
  2 A is enough for both. It is not enough for motors or the K10 expansion board's loads.
- **The Pi's header 5 V is the driver board's rail, so it must be isolated first.** The Pi sits on the driver board's
  40-pin header, and header 5 V is the MP8759 `VDD5V` net ([schematic](../../../hardware/schematics/General_Driver_for_Robots.md)).
  Feeding the Pi from the DFR0969 while pins 2 and 4 are still connected ties two 5 V sources together (the double-feed
  that [raspberry-pi-setup §3](../../guides/raspberry-pi-setup.md#3-power) forbids). Options, none tested ⚠️: (a) tape or
  pull the Pi's 5 V header pins 2 and 4 and feed the Pi at PWR IN or its 5 V pin from the DFR0969; (b) a diode-OR from
  both rails. Option (a) is simpler and keeps the two rails apart. Keep **GND, UART and I²C** connected.
- **Ground and back-feed.** The grounds must stay common for the UART and I²C. With the rover switch off and the Pi
  still running, the Pi's 3.3 V signals can drive the unpowered ESP32 pins and partly power it ⚠️. Test this before
  trusting it, and turn the Pi off before the rover. A laptop on the ESP32 USB-C also back-feeds the board's 5 V rail,
  which is harmless to the Pi once pins 2 and 4 are isolated.
- **Low-battery shutdown changes.** The Pi no longer loses power when the UPS cuts out at about 9 V. It keeps running
  until the DFR0969 cells run down, so the rover node should still shut down cleanly when `T:1001.v` falls under about
  10.2 V, and the cells need a separate level check (the LEDs only; no data signal is listed ⚠️).
- **Switching and charging.** The rover's slide switch no longer cuts the Pi. The DFR0969 has its own button and charges
  through micro-USB or USB-C. Decide whether the Pi should stay on while the rover charges, and write the shutdown procedure down.
- **Mass counts.** Two cells and the holder weigh in at roughly 100 g ⚠️ (cells about 45 g each plus the board). That is
  about 10 % of the rover's 860 g and sits against a sustained pull budget of 0.1 to 0.3 kgf
  ([open question 22](../../ai-context/open-questions.md)), so mount it low and central.
- Loose cells in a spring holder on a robot that drives over a door track: check the cell retention first.
- **Roof mounting (CAD).** `python cad/build.py --set payload.dfr0969=true` places it. The four holes (95.5 × 33 mm) match
  none of the deck's holes (Ø3.2 on 123.45 × 56, Ø2.05 on 86 × 58), so new holes or an adapter are needed. Across the
  rover (yaw 90°, the default) the holes fall on the aluminium strips either side of the top window; along the rover
  they fall in the window opening, over acrylic. The Pi Zero top stands 11.5 mm above the deck, so the holder needs at least
  about 13 mm of standoff, which puts the cell tops about 47 mm above the deck and about 135 mm above the ground ⚠️. The
  holder can instead sit on the expansion plate (long side along the rover, acrylic base left off, PCB on 12 mm posts ⚠️, top
  about 66 mm above the deck); that needs four new holes in the plate. See [cad/README.md](../../../cad/README.md).

## Known power failure modes

- **UPS 5 V overload latch** (Jetson on Type-C): squealing, then the output latches off. Recover by pulling the cells. Power big hosts from the battery rail through their own regulator.
- **Only one 12 V (battery) connector:** a Jetson plus the driver board needs a Y-splitter.
- **"Only powers on while plugged in":** tripped protection or a dead cell. Check cell voltages.
