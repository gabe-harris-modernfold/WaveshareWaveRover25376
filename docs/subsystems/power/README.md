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
| Monitoring | INA219 @ **0x41**, shunt **0.01 or 0.1 Ω** ⚠️ ([sources disagree](#ups-monitor-shunt-001-or-01-ω)), true bidirectional battery current, on the 4 × 2 I²C header via an NDC7002N level shifter (solder jumper selects 3.3 / 5 V; 3.3 V is the default per the [product page](https://www.waveshare.com/ups-module-3s.htm)) |
| Charger | **12.6 V 2 A only** (DC5521). Cannot charge from 5 V. The board has **no charger IC**: input → 3 A PTC fuse → SMAJ13A TVS → ideal diode → battery, so the adapter itself must be a CC/CV Li-ion charger. Never use a plain 12 V supply |
| Size | 60 × 93 mm, Ø 3.0 mm holes |
| Interfaces | DC5521 in · XH2.54 battery out · Type-C 5 V out · header (5V, 3V3, SDA, SCL, GND) · switch · BOOT |

### UPS monitor shunt: 0.01 or 0.1 Ω

Waveshare's sources disagree on the shunt of the 0x41 INA219. **Read the marking on the owner's board** (open question
44); the wrong value makes current and power 10 times off. Pack voltage is not affected.

| Source | Shunt |
|---|---|
| [Product photo](../../images/ups-module-3s/UPS-Module-3S-details-intro.jpg): the resistor beside the INA219 is marked `R010` | 0.01 Ω |
| [V2 demo](https://files.waveshare.com/wiki/UPS%20Module%203S/UPS_Module_3S_V2%20%281%29.zip) (`INA219.py`, 2024-07-22), linked on the wiki as "RPI demo": 16 V / 5 A calibration, register 26868, 0.1524 mA per bit, ±80 mV range (±8 A) | 0.01 Ω |
| [Schematic](../../../hardware/schematics/UPS_Module_3S.md), R2 | 0.1 Ω |
| Older demo (`reference/vendor-code/UPS_Module_3S_demos/`): register 4096, 0.1 mA per bit, ±320 mV range (±3.2 A) | 0.1 Ω |

Both demos use address 0x41. 0.01 Ω is the likelier value on a current board ⚠️.

### Mounting in the chassis

From a photo of the open battery compartment
([`battery-compartment-underside.webp`](../../images/wave-rover/battery-compartment-underside.webp), owner-supplied,
2026-12-16, source not recorded) and the vendor drawings:

- **The cells face the bottom plate**, and the module sits in the tub under the driver board. The bottom plate comes
  off from below **with all four motors and wheels still on it** (the motors are clamped to the plate), and swings
  aside on the motor leads. The UPS module stays in the tub. **Changing cells means taking off the bottom plate.**
- **The cell axes run along the rover (x).** The three cells lie side by side across it (y), and the holder takes up
  most of the width between the side walls. Scale check: with the cells as 65 mm, the two motor clamps on the
  swung-out plate are about 97 mm apart, which is the wheelbase.
- **The holder looks roughly centred in x** between the end walls. The vendor STEP has the holder centred on the board:
  77.8 × 60 mm, which leaves a 7.6 mm strip of board at each end.
- The module is screwed in from the cell side. Screw heads show on the board strips beside the holder, so it is fixed
  to the tub structure, **not to the bottom plate** ⚠️ (the standoffs and their length are not visible).
  **It does not lie on the bottom plate:** it hangs from the mounting structure above, with **at least 15 mm** between
  the bottom plate and the cell holder (owner, 2026-12-21, estimate ⚠️). The CAD model uses 15 mm
  (`electronics.ups_floor_gap`); before that it had the holder resting on the insulator sheet. The mounting
  holes are at x ±43 (86 × 46 pattern). They fall just outside the driver board's footprint (x −41.1 to 24.8 in the
  CAD model), so standoffs from the tub web could pass beside the driver board ⚠️ (inference, not seen).
- The wiring (red and white leads) leaves at one end of the board: the 5V / BAT / SWITCH / INPUT edge on the
  [size drawing](../../images/ups-module-3s/UPS-Module-3S-details-size.jpg). SWITCH and INPUT go to the rear-panel
  switch and DC jack, so that end probably faces the rear ⚠️.
- **Holder and connector layout** (from the [product page](https://www.waveshare.com/ups-module-3s.htm) images
  [`details-pack`](../../images/ups-module-3s/UPS-Module-3S-details-pack.jpg) and
  [`details-13`](../../images/ups-module-3s/UPS-Module-3S-details-13.jpg)):
  - The holder is one black moulding, a full rectangle about 77.6 × 60 mm, scaled from the 93 mm board. That matches
    the vendor STEP (77.8 × 60). Its ends are inset from the board ends, so the four Ø3.0 corner holes stay clear.
  - The corners are square and full height. Only the long side walls are cut down in the middle, so the cells show
    from the side.
  - The four white XH2.54 sockets (5V, BAT, SWITCH, INPUT) are on the **cell side**, in the 7.6 mm strip at one short
    end. The BOOT button, the cell contacts and the 2 × 4 I²C header are at the other end.
  - The cells alternate (− +, + −, − +) for the series string.
  - In the rover photo, the red and white wiring is at the XH end.
- The cells in the photo print as LG INR18650MJ1 (3500 mAh, flat top). This may be a demo build, not what ships.
- The photo does not show the acrylic insulating board (rule 5 below). It would be on the bottom plate, which faces away
  from the camera.
- The retail module ships with its own acrylic case kit: 2 frames, 2 plates, 4 black hex standoffs and 8 screws. The
  case's cell-side standoffs rise past the cells to a cover plate. It also comes with cables: a latching push-button
  switch, a DC5521 panel jack, an XH2.54 double-ended lead and an XH2.54-to-USB-C lead (all about 15 to 20 cm), plus the
  optional 12.6 V 2 A charger ([pack photo](../../images/ups-module-3s/UPS-Module-3S-details-pack.jpg)). Which of the
  case parts the WAVE ROVER kit includes, and whether one acrylic plate is its "insulating board", is not known ⚠️.
- **Cable to socket** ([`details-9`](../../images/ups-module-3s/UPS-Module-3S-details-9.jpg)), along the XH end in
  the size drawing's order:

  | Socket | Kit cable | On the rover |
  |---|---|---|
  | 5V | XH2.54 → USB Type-C male, 5 V out | Not seen in the rover photos ⚠️ |
  | BAT | XH2.54 ↔ XH2.54, switched pack voltage | Probably the driver board's power input ⚠️ |
  | SWITCH | 2-wire latching metal push button, flat head, blue ring, panel nut. Two wires only, so no LED | Rear panel, **power ON/OFF** |
  | INPUT | DC5521 female panel jack with nut | Rear panel, **charging port** |

  The sockets are vertical (top-entry), so on the rover the plugs point down toward the bottom plate. In the inset the
  housings are shorter than the holder's end wall, so the plugs and the wire bends stay inside the holder depth.
- **Rear panel** (vendor top view [`WAVE-ROVER-details-size-1`](../../images/wave-rover/WAVE-ROVER-details-size-1.jpg)
  and labelled render [`-19`](../../images/wave-rover/WAVE-ROVER-details-19.jpg)). From the rover's right (−y): Wi-Fi
  antenna (ESP32), **charging port** in the Ø7.98 hole, **power ON/OFF** button in the Ø11.98 hole, then two capped
  "reserved interfaces" for the host computer's Wi-Fi antennas (spare SMA D-holes).
  - The hole sizes fit the kit parts: an M8-thread DC5521 jack and a 12 mm latching button ⚠️ (inference; thread sizes
    not measured).
  - Vendor note on the charging port: "also can be used to connect extra batteries" (details-19).
  - Until 2026-12-16 the CAD model had the switch and jack swapped and called the two spare SMA holes LEDs. Fixed in
    `electronics.rear_items`.
- **CAD model** (`electronics.ups_parts`): the vendor STEP is a single solid whose holder is a plain block, so the model
  keeps only its PCB and the two end strips and draws the holder itself: a black 77.8 × 60 moulding with full-height end
  walls and corners, long side walls cut down in the middle (wall thicknesses and cut depth ⚠️, from the photos), bay
  ribs, nickel spring contacts and three Ø18.4 × 65 cells (green, as in the rover photo). The four XH2.54 sockets are
  white, and that end faces the rear ⚠️. PCB and holder are black (product photos; owner, 2026-12-16).

  ![UPS module as modelled, from below](../../../cad/docs/render_ups_module.png)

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

### Running from the charger with no cells (bench, 2026-12-18)

With no cells fitted and the supplied 12.6 V 2 A charger in the DC jack, the rover runs normally, motors included. The
input feeds `EB+` through its ideal diode and on to `VBAT` without passing the protection FETs (see
[UPS_Module_3S.md](../../../hardware/schematics/UPS_Module_3S.md)), so nothing depends on the cells.

- `T:1001.v` read a steady **12.38–12.40 V** at rest, which looks like a healthy pack. The app cannot tell the charger
  from cells (the 0x41 monitor that sees pack current is not wired to the ESP32), so Rover Deck has a manual
  Power setting ([rover-deck.md](../../guides/rover-deck.md)).
- **Wheels up**, `T:1` ±0.2 (40 %), a `T:13` spin and `T:1` 0.5 (**100 %**), 2–4 s each: all four wheels behaved as on
  battery, and `v` stayed within **12.35–12.40 V**. A 90 s Deck drive stayed within 12.36–12.41 V.
- `v` changed in steps about 10 s apart during the log, so short dips could be missed ⚠️ (update rate not checked in
  the firmware).
- **On the floor (user report, 2026-12-18):** driven from the Steam Deck on hard floor and thin carpet, including
  hard spins, with only the power cord connected, and it kept running. `v` was not logged
  during those runs, so short dips are not ruled out ⚠️. Four stalled motors draw about 1.8 A (4 × 0.45 A), close to
  the charger's 2 A limit, plus the board's own draw, so a pull at stall may still drop the rail ⚠️.

## Battery facts

| Item | Value |
|---|---|
| Pack voltage | 12.6 V full · 11.1 V nominal · ~9.0 V UPS cutoff |
| "7800 mAh" | Marketing: 3 × 2600 mAh summed. Series cells add volts, not mAh. A 3 × 2600 mAh pack is 2600 mAh @ 11.1 V ≈ 29 Wh |
| Recommended cells | Flat-top, unprotected, high-drain, ≈ 65 mm (Panasonic NCR18650GA, Samsung 30Q, Molicel P28A). Product page: length **under 67 mm**, and some protected cells are not supported |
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
stall draw about 4 × 0.45 A = 1.8 A, plus the board and the host at about 1 A or less from the pack. With encoder N20s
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

**Owned cells (owner, 2026-12-16):** labelled "9900mAh 3.7V", brand not recorded. By the rule above the
label is false, so expect far less capacity than it says ([open question 35](../../ai-context/open-questions.md)).

**In use in the 3S pack since 2026-12-22.** The owner charged them fully and used the rover for about an hour with no
charger connected (owner report). Afterwards `v` read a steady 11.74–11.75 V at rest (`T:160`, about 0.2 A on the host
branch), and the board had not reset in its 30 min of uptime. This replaces the earlier advice here not to use them in
this pack.

- Not measured ⚠️: capacity, single-cell voltages, and the voltage while the motors run.
- Recharge at about `v` = 10 V, stay nearby while charging, and stop using a cell that gets hot or swells.
- If the rover resets when it accelerates or spins, suspect the cells first. The Samsung 30Q is still the
  recommended replacement.

### Where to buy cells

Samsung does not sell loose 18650 cells to consumers, so buy from a dedicated battery retailer. The list below is
based on community reputation (vaping and flashlight forums), not on test purchases ⚠️. Prices and stock not checked.

| Store | Region | Notes |
|---|---|---|
| [18650 Battery Store](https://www.18650batterystore.com/products/samsung-30q) | US | Authorised distributor; stocks the flat-top Samsung 30Q |
| [IMR Batteries](https://www.imrbatteries.com/) | US | Long-standing; bulk discounts |
| [Illumn](https://www.illumn.com/) | US | Flashlight-focused, good reputation |
| [Liion Wholesale](https://liionwholesale.com/) | US | Cheap in multiples |
| [Battery Junction](https://www.batteryjunction.com/) | US | Reputable, frequent sales |
| [Fogstar](https://www.fogstar.co.uk/) | UK | UK option |
| [NKON](https://www.nkon.nl/) | EU | EU option |

Buying rules:

- **Avoid marketplace sellers** (Amazon, eBay, AliExpress, Walmart marketplace): fake and rewrapped 30Qs are common there.
- **Buy the flat-top, unprotected model** (Samsung INR18650-30Q). Protected cells are longer than about 65 mm and may
  not fit the UPS holder.
- **Buy four, not three.** Charge them all and fit the three with the closest voltages; keep the fourth as a spare.
- **Expect about $4–6 per cell** plus about $5–10 ground shipping ⚠️ (lithium cells usually can't ship by air).
- **On arrival:** each cell should weigh about 45–48 g and read about 3.4–3.7 V out of the box
  ([counterfeit cells](#counterfeit-cells)). Don't use one that is far off the others.
- **If the 30Q is out of stock:** Molicel P28A or Panasonic NCR18650GA (see the comparison above).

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
independent 5 V supply for the rover's host (now the Orange Pi Zero 2W) and the sensors on it**, so motor sag or a UPS protection trip cannot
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

- **Use HOLD, not NORMAL.** The host or a radar in idle draws little, and NORMAL mode could switch the supply off
  under a light load.
- **Check the headroom.** The Orange Pi Zero 2W's maker asks for a 2 A or 3 A supply and its real draw is not known ⚠️. The HUSKYLENS 2
  adds 1.5 to 3 W (about 0.3 to 0.6 A at 5 V). The module gives 2 A, so measure the host before putting both on it. It is not enough for motors or the K10 expansion board's loads.
- **The host's header 5 V is the driver board's rail, so it must be isolated first.** The host sits on the driver board's
  40-pin header, and header 5 V is the MP8759 `VDD5V` net ([schematic](../../../hardware/schematics/General_Driver_for_Robots.md)).
  Feeding it from the DFR0969 while pins 2 and 4 are still connected ties two 5 V sources together (the double-feed
  that [orange-pi-setup §3](../../guides/orange-pi-setup.md#3-power) forbids). Options, none tested ⚠️: (a) tape or
  pull the host's 5 V header pins 2 and 4 and feed it at one of its USB-C ports or its 5 V pin from the DFR0969; (b) a diode-OR from
  both rails. Option (a) is simpler and keeps the two rails apart. Keep **GND, UART and I²C** connected.
- **Ground and back-feed.** The grounds must stay common for the UART and I²C. With the rover switch off and the host
  still running, its 3.3 V signals can drive the unpowered ESP32 pins and partly power it ⚠️. Test this before
  trusting it, and turn the host off before the rover. A laptop on the ESP32 USB-C also back-feeds the board's 5 V rail,
  which is harmless to the host once pins 2 and 4 are isolated.
- **Low-battery shutdown changes.** The host no longer loses power when the UPS cuts out at about 9 V. It keeps running
  until the DFR0969 cells run down, so the rover node should still shut down cleanly when `T:1001.v` falls under about
  10.2 V, and the cells need a separate level check (the LEDs only; no data signal is listed ⚠️).
- **Switching and charging.** The rover's slide switch no longer cuts the host. The DFR0969 has its own button and charges
  through micro-USB or USB-C. Decide whether the host should stay on while the rover charges, and write the shutdown procedure down.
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
