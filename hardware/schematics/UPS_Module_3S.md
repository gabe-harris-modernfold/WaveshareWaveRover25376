# UPS Module 3S: schematic reference

Source: [UPS_Module_3S_schematic.pdf](UPS_Module_3S_schematic.pdf) (Waveshare, single-page Altium schematic).

This is the 3-cell (3S) 18650 battery / UPS board in the WAVE ROVER. It was transcribed from high-res crops of the PDF and checked against a `pdftotext` dump. Inferred or illegible items are marked **unverified**.

## Overview

The board holds three series 18650 cells (BAT1, taps VS/V1/V2/V3) and has these blocks:

- **Charge input**: P1 "INPUT" goes through a 3 A PPTC fuse, an SMAJ13A TVS and a P-MOSFET ideal diode to the pack bus `EB+`. **There is no charger IC on the sheet.** The input must already be a current-limited 3S CC/CV source (12.6 V class). This is inferred from the topology and is **unverified** as a usage statement.
- **Battery monitor**: INA219 @0x41 across a 0.1 R shunt between `EB+` and the protection FETs. It reads pack voltage and bidirectional charge/discharge current.
- **Battery protection**: S-8254AA 3/4-cell protector configured for 3 cells. It drives two back-to-back pairs of AO4407A P-MOSFETs on the positive path, with low-side current sense of 2x 0.01 R in parallel. A Key1 push-button bridges VMP to the pack.
- **Cell balancing**: one HY2213-BB3A per cell, each switching a 62 R bleed resistor through an SI2302.
- **Reverse-cell warning LEDs** (Led1-Led3, "WARNING").
- **Outputs**:
  - `VBAT` output on P3. It passes through a P-MOSFET ideal diode and a P-MOSFET switched by the external P4 "SWITCH" contact.
  - SY8286 buck, `VBAT` to 5 V, then an optional ideal diode to the P2 5 V output.
  - RT9193-3.3 LDO for 3V3.
- **I2C**: NDC7002N level shifter to a 4x2 header, with the high-side voltage selectable by solder jumper.

## Component table

| Designator | Part number (as printed) | Function | Key values | Notes |
|---|---|---|---|---|
| INA1 | INA219 | Pack voltage/current monitor | **I2C 0x41** (A0 = 3V3, A1 = GND); shunt **R2 0.1R 1% 2512** | IN+ on `EB+` (charger/output side), IN- on the battery side of R2. Vs = 3V3, C1 104. Measures charge (into pack) and discharge (out of pack) current, because both the charge input and the outputs sit on `EB+` |
| U8 | S-8254AA | 3S/4S Li-ion protection IC | SEL via R16 1K to VSS (3-cell); VC4 tied to the VSS bus; CTL via R15 1K to VS | VC1/VC2/VC3 from V3/V2/V1 via R11/R12/R14 1K. C3/C4/C5 104, C6 2.2uF (VDD). CDT C8 2.2uF, CCT C9 104. VINI from the current-sense node via R17 1K. VSS to VS via R18 51R |
| U1, U5 | AO4407A | Protection FETs, gate = COP (charge control) | Parallel pair | Gate pull-up R6 1M; R5 5.1K to VMP |
| U2, U6 | AO4407A | Protection FETs, gate = DOP via R7 5.1K (discharge control) | Parallel pair | Drain-to-drain with U1/U5 (back-to-back) |
| U3, U4 | AO4407A | Most likely reverse-battery protection P-MOSFETs between cell stack top (V3) and the pack bus | n/a | **Symbol rendering is garbled in the PDF.** Read as: drains to V3, gate to VS (pack negative), sources to the pack bus. This conducts only when the cells are inserted correctly. **Unverified interpretation** |
| R21, R22 | 0.01R 2512 (x2, parallel) | Protection current sense (low side, VS to GND/`EB-`) | 5 mΩ effective | Sensed by S-8254 VINI |
| Key1 | Push-button | Connects VMP to the pack-positive node | n/a | Likely the protection "wake/activate" button after cell insertion or a fault (**unverified purpose**) |
| U7, U9, U10 | HY2213-BB3A | Single-cell balancer (one per cell) | R3/R13/R20 100R + C2/C7/C10 104 supply filter | OUT drives the SI2302 gate |
| Q1, Q4, Q5 | SI2302 | Balance bleed switches | Bleed R1/R8/R19 **62R** | One per cell |
| R4 | "16V 3A 1812" | PPTC resettable fuse on charge input | 3 A, 16 V | n/a |
| D1 | SMAJ13A | TVS on charge input | 13 V standoff | n/a |
| M1 | AO4407 type MOSFET-P (SO-8) | Ideal diode on charge input (blocks back-feed into P1) | Q2/Q3 PNP, R9 100K, R10 470K | Marked "OPTION" |
| M4 | MOSFET-P (SO-8) | Ideal diode `EB+` to output | Q8/Q9 PNP, R40 100K, R41 470K | Marked "OPTION" |
| M3 | MOSFET-P (SO-8) | Output on/off switch | R39 1M gate-source | Gate pulled low by the external switch on P4, so the output turns on when P4 is closed |
| D2 | SMAJ13A | TVS on `VBAT` | n/a | n/a |
| J\*1 | SY8286 | Sync buck `VBAT` to 5V | FB R24 **76.8K 1%** / R28 **10K 1%** | Vout is about 5.2 V if VFB = 0.6 V (assumed, **unverified**). L1 1.5uH. R42 0R + C28 10pF feed-forward. EN from VBAT via R26/R27 100K, R31 1M to GND. PG pull-up R25 100K. Input C25/C12 22uF, C13/C19 10uF, C23 4.7uF, C24 104. Output C15/C16/C17 22uF, C26 10uF, C27 4.7uF, C18 104. Designator printed as "J\*1" |
| M2 | MOSFET-P (SO-8) | Ideal diode 5V to P2 | Q6/Q7 PNP, R29 100K, R30 470K | Marked "OPTION" |
| U11 | RT9193-33 | LDO 5V to 3V3 | 3.3 V | C20 1uF, C21 22nF (BP), C22 1uF |
| U12A/U12B | NDC7002N | Dual N-MOSFET I2C level shifter | Pull-ups R32/R34 4.7K (VCC side), R33/R35 4.7K (3V3 side) | EXT_SCL/EXT_SDA (VCC) to SCL/SDA (3V3, INA219) |
| J1 | JPAD3 | Solder jumper selecting `VCC` for the I2C pull-ups | A = 3V3, COM = VCC, B = 5V | n/a |
| Led1/Led2/Led3 | Red LED | Reverse-cell warning ("WARNING") | R36/R37/R38 10K | Led1 VS to V1, Led2 V1 to V2, Led3 V2 to V3 (anode on the lower tap). They are reverse-biased in normal use and light only if a cell is inserted backwards |
| BAT1 | 3-cell battery symbol | 3x 18650 in series | Taps VS / V1 / V2 / V3 | Holder type not printed |

## Connector table

| Designator | Type / family / pitch | Pins | Pin-by-pin | What plugs in |
|---|---|---|---|---|
| P1 "INPUT" | 2-pin (family **not printed**) | 2 | 2 = + (to R4 fuse), 1 = GND (`EB-`) | 3S Li-ion charger (12.6 V CC/CV, **unverified**) |
| P3 "OUTPUT" | 2-pin (family not printed) | 2 | 2 = `VBAT` (switched pack voltage), 1 = GND | Robot main power, e.g. General Driver H1 (XH2.54 per known context, **unverified** on this sheet) |
| P2 "OUTPUT" | 2-pin (family not printed) | 2 | 2 = 5V (after M2), 1 = GND | 5 V accessory output |
| P4 "SWITCH" | 2-pin (family not printed) | 2 | 2 = M3 gate (R39 node), 1 = GND | External power switch (closing it turns on VBAT and therefore 5V/3V3) |
| Header 1 | "Header 4X2" (pitch not printed) | 8 | 1 = 5V, 2 = 5V, 3 = GND, 4 = GND, 5 = 3V3, 6 = 3V3, 7 = EXT_SCL, 8 = EXT_SDA | I2C/power link to a host (e.g. the driver board's I2C bus). How it is wired in the WAVE ROVER is **unverified** |
| J1 | JPAD3 solder jumper | 3 | 1 = 3V3, 2 = VCC (COM), 3 = 5V | Configuration only |
| BAT1 | 18650 holders | 3 cells | VS (-), V1, V2, V3 (+) | 3x 18650 |

## Power tree

```
P1 INPUT (charger, ~12.6 V)
 └─ R4 PPTC 16V/3A ── D1 SMAJ13A TVS to GND
     └─ M1 P-MOSFET ideal diode (OPTION)
         └─ EB+ (pack bus) ── INA219 IN+
             ├─ R2 0.1R shunt ── U1/U5 (COP) ⇄ U2/U6 (DOP) back-to-back AO4407A ── U3/U4 (reverse-cell, unverified) ── BAT1 + (V3)
             │                                       BAT1 − (VS) ── R21‖R22 0.01R ── GND/EB-   (S-8254AA VINI sense)
             └─ M4 P-MOSFET ideal diode (OPTION)
                 └─ M3 P-MOSFET switch (gate via P4 SWITCH)
                     └─ VBAT ─┬─ P3 OUTPUT (pack voltage, ~9-12.6 V) ── D2 SMAJ13A
                              └─ J*1 SY8286 buck (≈5.2 V)
                                  └─ 5V ─┬─ M2 ideal diode (OPTION) ── P2 OUTPUT 5V
                                         ├─ Header 1 5V
                                         └─ U11 RT9193-33 ── 3V3 (INA219 Vs, level shifter, Header 1)
```

- Printed current/voltage ratings: input PPTC "16V 3A". Nothing else is printed (no output current rating for the SY8286 path).
- The 5 V and 3.3 V rails exist only while the P4 switch is closed, because they derive from the switched `VBAT`. The INA219 is powered from that 3V3, so with the switch open the monitor is unpowered (**inferred from the drawing**).
- When the charger and load are both connected, current flows charger → M1 → `EB+` → M4/M3 → load. The battery floats on `EB+` through R2 and the protection FETs, which gives the UPS behaviour.

## I2C bus devices

| Device | Address (7-bit) | Source |
|---|---|---|
| INA219 (INA1) | **0x41** | Printed "0x41"; A0 = 3V3, A1 = GND |

There is no other I2C device on the board. The bus is exposed as EXT_SCL/EXT_SDA on Header 1 through the NDC7002N shifter. The high side is 3V3 or 5V, selected by J1.

If this header is joined to the General Driver bus, 0x41 does not collide with the driver's INA219 at 0x42. Whether it is connected in the WAVE ROVER is **unverified**.

## Notes / uncertainties

- **The board may differ from this sheet:** Waveshare's [product photo](../../docs/images/ups-module-3s/UPS-Module-3S-details-intro.jpg)
  shows the INA219 shunt marked `R010` (0.01 Ω, not R2's 0.1R) and the two protection sense resistors marked `R020`
  (not 0.01R). Its V2 demo also calibrates for 0.01 Ω ([details](../../docs/subsystems/power/README.md#ups-monitor-shunt-001-or-01-ω)).
- **Unverified:** connector families and pitches for P1-P4 and Header 1. None are printed on this sheet.
- **Unverified:** the U3/U4 symbols, which are garbled in the PDF render. Part number "AO4407A" is legible, but the role is inferred from connectivity.
- **Unverified:** the SY8286 output voltage. It is computed with an assumed 0.6 V reference.
- **Unverified:** the S-8254AA 3-cell configuration. It was read from wiring (SEL to VSS via 1K, VC4 to VSS bus) and matches the datasheet 3-cell usage.
- **Unverified:** the Key1 function, which is inferred.
- There is **no charger IC** and **no fuel-gauge/MCU** on the board. Charging relies on an external CC/CV supply. Protection is handled by the S-8254AA and passive balancing by the HY2213s.
- The S-8254AA COP/DOP outputs drive P-channel high-side FETs here. That is unusual: the datasheet reference uses low-side N-FETs. It was transcribed as drawn.
