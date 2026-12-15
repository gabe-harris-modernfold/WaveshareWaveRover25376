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

## Known power failure modes

- **UPS 5 V overload latch** (Jetson on Type-C): squealing, then the output latches off. Recover by pulling the cells. Power big hosts from the battery rail through their own regulator.
- **Only one 12 V (battery) connector:** a Jetson plus the driver board needs a Y-splitter.
- **"Only powers on while plugged in":** tripped protection or a dead cell. Check cell voltages.
