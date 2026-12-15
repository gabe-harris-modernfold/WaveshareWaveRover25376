# ROS Driver for Robots (RaspRover / UGV): schematic reference

Source: [ROS_Driver_for_Robots_schematic_RaspRover.pdf](ROS_Driver_for_Robots_schematic_RaspRover.pdf) (Waveshare, single-page Altium schematic, title block "ROS Driver for Robots").

This is the sibling of the [General Driver for Robots](General_Driver_for_Robots.md) used in the WAVE ROVER. It is transcribed here for comparison. It was transcribed from high-res crops of the PDF and checked against a `pdftotext` dump. Inferred or illegible items are marked **unverified**.

The sheet carries Chinese design notes. Where they state a connector family, the family is quoted with a short translation. Those notes are treated purely as data.

## Overview

The ROS Driver keeps the General Driver's core: an ESP32-WROOM-32UE, the same ESP32 pin assignment, an MP8759 5 V/5 A buck with an AO4407 ideal diode, AMS1117-3.3 and RT9193-1.8 LDOs, INA219 @0x42, an LSF0204 level shifter, the half-duplex bus-servo interface, dual USB-C and a 2x20 host header. The main changes are:

- The IMU is a **TDK ICM-20948** 9-axis IMU (block title "10DOF" / "10-DOF-IMU-Sensor-D") in place of QMI8658C + AK09918C (+BMP280).
- Both USB-UART bridges are **WCH CH343P** instead of CP2102N.
- There are **two TB6612FNG** drivers sharing the same control signals, giving 4 independent motor ports (2 with encoders).
- A new **IO Control** block: GPIO4/GPIO5 drive two low-side N-MOSFET switches for `DC_IN`-powered loads on 4 two-pin ports ("I:3Amax").
- **No power switch** on the board.
- **No microSD socket** was found on the sheet.

## Component table

| Designator | Part number (as printed) | Function | Key values | Notes |
|---|---|---|---|---|
| M3 | ESP32-WROOM-32UE | Main MCU | 3.3 V | Block "ESP-32UE" |
| TB1, TB2 | TB6612FNG (x2) | Dual H-bridge x2 | VM = `DC_IN`; Vcc = 3V3 | Both driven by the same S0-S5 nets: PWMA = S0, AIN2 = S1, AIN1 = S2, BIN1 = S3, BIN2 = S4, PWMB = S5. TB2 drives MA1/MA2/MB1/MB2 (encoder ports). TB1 drives MA1'/MA2'/MB1'/MB2'. Bulk: C47/C45 10uF/50V + C49/C48 104; C51/C50 104 on Vcc. STBY appears tied to 3V3 as on the General Driver (**unverified**) |
| U1 | ICM-20948 | 9-axis IMU (accel/gyro + internal magnetometer) | VDD/VDDIO = 1V8 | nCS pulled up to 1V8 (R1 10k), so it runs in I2C mode. AD0/SDO to GND via R3 10k. FSYNC to GND via R2 10k. REGOUT C11 100 nF. AUX_CL/AUX_DA unconnected. Sheet note: 要注意方向 ("mind the orientation") |
| U4 | LSF0204PWR | Level shifter 1V8 to 3V3 | VCCA = 1V8, VCCB = 3V3 | B side: `EXT_ICM_FSYNC`, `EXT_ICM_INT`, `ICM_SDA`, `ICM_SCL`. A side: `ICM_FSYNC`, `ICM_INT`, `I2C_SDA_ICM`, `I2C_SCL_ICM`. Pull-ups R7/R8 4.7k (3V3), R5/R6 4.7k (1V8). OE via R9 10k to 1V8 |
| U2 | RT9193-1.8GB | LDO 3V3 to 1V8 | 1.8 V | C3 10uF, C4 1uF, C5/C6, C7 22nF |
| U5 (from text dump) | MP8759GD | Buck `VIN` 6-12 V to 5 V | "5V-5A"; FB R14 75k 1% / R17 10k 1% | Same topology as the General Driver: L2 1.5uH "7\*7\*5", R10 3.3R + C15 220nF bootstrap, R13 1.5M EN. Sheet note says the inductor footprint should be one size larger |
| M2 | AO4407 | Ideal diode on the 5 V output | n/a | Q1/Q2 **MMBT3906**, R18 100K, R19 470K; C27 10uF, C20 100uF/10V |
| M1 | AO4407 P-MOS | Input reverse-polarity protection | n/a | Gate to GND via R15 2K. Source goes **directly to `DC_IN`** (no switch) |
| U6 | INA219BIDR (SOP-8) | Power monitor | **0x42**; shunt R21 **0.01R 1% 2512 2W** (alloy) | Same placement as the General Driver (`DC_IN` to `VIN`). Sheet note says to check whether IIC has strong pull-ups |
| AMS-1 | AMS1117-3.3 | LDO `VDD5V` to 3V3 | 3.3 V | PWR1-PWR4 as on the General Driver |
| U7 | CH343P | USB-UART for the ESP32 (Type_C1) | Powered from 3V3 (`3V3_OP`) | TXD/RXD to U0RX/U0TX via R33/R34 "22R/1K". DTR/RTS go to auto-program VT1/VT2 (S8050, R35/R38 12K). R31 NC/10K, R32 10K pull-ups. C35/C36 1uF |
| U3 | CH343P | USB-UART for the LiDAR (Type_C2) | Powered from 3V3 | RXD from `CP_RX` via R4 1K. TXD not connected. `VDD3V3`, `3V3_OP` and `3V3OUT` are tied together on the sheet |
| D1, D2 | MBR230LSFT1G (marking "L3N") | VBUS OR-ing | n/a | D1 from `VDDUSB1`, D2 from `VDDUSB` (designators swapped vs the General Driver) |
| TVS1 | LTVS16H5.0ET5G (as printed) | TVS on 3V3 | n/a | Exact string **unverified** |
| D3 | B5819WS | Diode on VDD3V3 to GND | n/a | With C40 330uF/6.3V, C41 104 (the General Driver uses LL4148 here) |
| D8 | NC/LM3Z3V6T1G | 3.6 V zener on 3V3 | n/a | **Not fitted** here (fitted on the General Driver) |
| Q3 | MMBT3906 | Servo bus TXEN generator | R47 10K, R49 20K | R46/R48 10K pull-ups |
| U8 / U9 | SN74LVC1G126DBV / SN74LVC1G125DBV | Servo bus TX / RX buffers | 3V3 | DATA pull-up R45 10K |
| D4 | B5819WS | Clamp on servo-bus `DC_IN` | n/a | The General Driver uses LL4148 (D9) |
| Q4, Q5 | N-MOSFET (part number **not printed**) | Low-side switches for IO Control | "I:3Amax" | Gate: IO4 via R54 10R (R56 10K pull-down); IO5 via R55 10R (R57 10K) |
| LED1 + R11 | Red LED 0402 + 2.2K | Power LED (3V3) | n/a | n/a |
| S2 / S1 | SMD 2-pin key 3x4x2 | EN / IO0 | R29/R30 10K, C33 104, C34 NC/104 | n/a |

## Connector table

| Designator | Type / family / pitch | Pins | Pin-by-pin | What plugs in |
|---|---|---|---|---|
| H2 | Annotated **XH2.54-2P** white, vertical SMD (插座 立式贴片拔插式 XH2.54-2P 白色). A second label "5.5\*2.1 DC005" is also printed next to it | 2 | 1 = `VDD_DC_JACK` (+), 2 = GND | Battery / UPS. Which label reflects the shipped part is **unverified** (likely XH2.54) |
| P2 | 2x20 header (pitch not printed) | 40 | Same nets/numbering as the General Driver P4: 1,3 = 5V; 4 = IIC_SDA; 6 = IIC_SCL; 7 = P_TX; 9 = P_RX; GND on 5/10/19/26/29/33/40 | Raspberry Pi (mirrored footprint, same interpretation as the General Driver, **unverified**) |
| P1 | 2x20 header, mirror/pass-through of P2 | 40 | Same nets | Pass-through |
| Type_C1 | USB Type-C, "贴片母座 type C 16P" (SMD receptacle, 16-pin) | n/a | VBUS = `VDDUSB`, DP/DN = `USBD_P/N` (to U7), CC 5.1K (R23, R27) | PC / ESP32 serial. Note 不对外供电: the port does not supply power out |
| Type_C2 | USB Type-C 16P | n/a | VBUS = `VDDUSB1`, DP/DN = `D_P/D_N` (to U3), CC 5.1K (R24, R28) | Host USB for LiDAR |
| H1 | **PH2.0 4P**, off-white, vertical SMD (PH2.0连接器4P 米白色立贴) | 4 | 1 = `CP_RX`, 2 = NC, 3 = GND, 4 = 5V | LiDAR |
| P3, P4 | **PH2.0 4P**, off-white, vertical SMD | 4 | 1 = VDD3V3, 2 = GND, 3 = IIC_SDA, 4 = IIC_SCL | I2C peripherals (OLED etc.) |
| H5 | **PH2.0 6P**, vertical SMD | 6 | 6 = MA1, 5 = 3V3, 4 = A_C1 (R39 10R), 3 = A_C2 (R40 10R), 2 = GND, 1 = MA2 | Encoder motor A (TB2) |
| H3 | **PH2.0 6P** | 6 | 6 = MB1, 5 = 3V3, 4 = B_C1 (R36 10R), 3 = B_C2 (R37 10R), 2 = GND, 1 = MB2 | Encoder motor B (TB2) |
| H6 | **PH2.0 6P** | 6 | 6 = MA1', 1 = MA2'; pins 2-5 not connected | Motor A' (TB1, no encoder) |
| H4 | **PH2.0 6P** | 6 | 6 = MB1', 1 = MB2'; pins 2-5 not connected | Motor B' (TB1, no encoder) |
| H7, H8 | **3PIN-2.5mm 5264-3A** (Molex 5264-style) | 3 | 3 = GND, 2 = `DC_IN`, 1 = `DATA` | Serial bus servos (pan-tilt / arm) |
| J1, J3 | 2-pin (family not printed) | 2 | 2 = `DC_IN`, 1 = Q4 drain (switched low side) | Load switched by GPIO4 (e.g. LED lights). J1 and J3 are in parallel |
| J2, J4 | 2-pin (family not printed) | 2 | 2 = `DC_IN`, 1 = Q5 drain | Load switched by GPIO5. J2 and J4 are in parallel |

## ESP32 GPIO map

The ESP32 pin assignment is identical to the General Driver except where noted in the Function column.

| GPIO | Net | Function | Connector |
|---|---|---|---|
| EN / GPIO0 | `#EN` / IO0 | Reset / boot (keys + CH343P auto-program) | n/a |
| GPIO1 / GPIO3 | U0TXD / U0RXD | UART0. Host header `P_RX`/`P_TX`; U7 CH343P via R33/R34 | P2/P1 pins 9 / 7 |
| GPIO4 | IO4 | **IO Control switch Q4** (General Driver: PWM servo header) | J1, J3 |
| GPIO5 | IO5 | **IO Control switch Q5** (General Driver: P3-1) | J2, J4 |
| GPIO12/13/14/15 | SPI_SO / SPI_MO / SPI_CK / SD_CS | SD-card SPI labels present ("MicroSD" block) | **No TF socket found on the sheet** (unverified) |
| GPIO16 / GPIO27 | B_C2 / B_C1 | Encoder B | H3 |
| GPIO34 / GPIO35 | A_C1 / A_C2 | Encoder A | H5 |
| GPIO25 / 17 / 21 | S0 / S1 / S2 | PWMA / AIN2 / AIN1 (TB1 **and** TB2) | n/a |
| GPIO26 / 22 / 23 | S5 / S3 / S4 | PWMB / BIN1 / BIN2 (TB1 **and** TB2) | n/a |
| GPIO18 / GPIO19 | U1RXD / U1TXD | Bus servo half-duplex | H7, H8 |
| GPIO32 / GPIO33 | IIC_SDA = ICM_SDA / IIC_SCL = ICM_SCL | I2C (3.3 V side) | P3, P4, host header |
| GPIO2, 36, 39 | IO2, SVP, SVN | Not used | n/a |

The ICM-20948 interrupt and FSYNC (`EXT_ICM_INT`, `EXT_ICM_FSYNC`) are level-shifted to 3.3 V, but no ESP32 GPIO connection was found (**unverified**).

## Power tree

```
H2 (6-12 V, XH2.54-2P per note)
 └─ M1 AO4407 (reverse polarity, gate to GND via 2K)        [no power switch]
     └─ DC_IN ─┬─ TB1 + TB2 VM (4 motors)
               ├─ H7/H8 bus servo power
               ├─ J1-J4 IO-control loads (low-side switched, "I:3Amax")
               └─ R21 0.01R 2W shunt (INA219 @0x42)
                    └─ VIN ── U5 MP8759GD buck "5V-5A" (R14 75k / R17 10k)
                         └─ M2 AO4407 ideal diode (MMBT3906 pair)
                              └─ 5V / VDD5V ─┬─ host header 5V, LiDAR 5V
                                             └─ AMS1117-3.3 ── VDD3V3 (ESP32, CH343P x2, TB Vcc, encoders, buffers)
                                                               └─ RT9193-1.8 ── 1V8 (ICM-20948, LSF0204 A side)
VDDUSB  ── D2 MBR230LSFT1G ──┐
VDDUSB1 ── D1 MBR230LSFT1G ──┴─> VDD5V
```

As on the General Driver, the INA219 shunt only carries the 5 V buck input. Motors, servos and IO-control loads are on `DC_IN` upstream of the shunt and are not measured.

## I2C bus devices

| Device | Address (7-bit) | Source |
|---|---|---|
| INA219BIDR (U6) | **0x42** | Printed; A1 = GND, A0 = SDA |
| ICM-20948 (U1) | 0x68 | AD0 to GND via R3 10k; 0x68 follows the datasheet (AD0 = 0). **Unverified** |
| AK09916 magnetometer inside ICM-20948 | 0x0C | Only reachable in I2C bypass mode; datasheet knowledge, not on schematic |
| Host (RPi) | n/a | Shares the bus via header pins (RPi SDA1/SCL1 under the mirrored interpretation) |

## Differences vs General Driver for Robots

| Area | General Driver (WAVE ROVER) | ROS Driver (RaspRover) |
|---|---|---|
| IMU | QMI8658C (6-axis) + AK09918C (mag) + BMP280 footprint, on a 1.8 V bus | ICM-20948 (9-axis, built-in mag) on a 1.8 V bus. No BMP280 |
| IMU interrupts | QMI8658C INT1/INT2 to LSF0204 (`MPU_INT1/2`), not routed to ESP32 | ICM INT/FSYNC to LSF0204 (`EXT_ICM_INT/FSYNC`), not routed to ESP32 |
| USB-UART chips | CP2102N x2 (U11 ESP32, U3 LiDAR), self-regulated from 5V | CH343P x2 (U7 ESP32, U3 LiDAR), powered from the board 3V3 |
| Motor drivers | 1x TB6612FNG; each channel has a 6-pin encoder port plus two parallel 2-pin ports (MOTOR-A1/A2, B1/B2) | 2x TB6612FNG in parallel control. TB2 drives the encoder ports H5/H3. TB1 drives H6/H4 (6-pin housing, only the motor pins wired) |
| Motor connectors | "Header6+0" / "Header 2+0" (family not printed) | PH2.0 6P vertical SMD (printed) |
| Encoder clamp zeners | D4-D7 NC/LM3Z3V3T1G footprints | None drawn. A sheet note says 3V3 zeners and larger caps should be added on motor feedback lines, and 3V6 zeners on the supply |
| GPIO4 / GPIO5 | H2 PWM-servo header (IO4, 5V, GND) / P3-1 | IO Control: low-side MOSFETs switching `DC_IN` loads on J1/J3 and J2/J4 ("I:3Amax") |
| Expansion headers | P1 I2C 4-pin, P3 7-pin (IO5, 3V3, GND, IO16, IO27, CP_RX, U0RX) | P3 + P4 I2C 4-pin PH2.0. No 7-pin header, no PWM-servo header |
| Power switch | SW1 slide switch after M3 | None. M1 source goes directly to `DC_IN` |
| Power input connector | H1 "Header 2+0" | H2 annotated XH2.54-2P (also "5.5\*2.1 DC005") |
| INA219 shunt | R11 0.01R | R21 0.01R 1% 2512 2W alloy |
| Buck | MP8759 (MP8756), R5/R7 | MP8759GD, R14/R17 (1%) |
| Ideal-diode PNPs | Q1/Q2 "PNP" | Q1/Q2 MMBT3906 |
| 3V3 protection | D3 LL4148, D8 LM3Z3V6T1G fitted | D3 B5819WS, D8 not fitted |
| Servo-bus clamp | D9 LL4148; servo connectors "Header 3" | D4 B5819WS; connectors 5264-3A 2.5 mm |
| TXEN pull-down | R32 + R33 (10K + 10K) | R49 20K |
| MicroSD | TF1 socket (SPI on GPIO12-15) | Labels only; no socket found (**unverified**) |
| Keys | KEY_RST/USER, KEY_FLASH | SMD 2-pin keys (3x4x2), same function |

## Notes / uncertainties

- **Unverified:** Q4/Q5 MOSFET part number (not printed).
- **Unverified:** whether H2 is XH2.54-2P or a DC005 barrel jack. Both annotations are printed; XH2.54 matches the General Driver's 2-pin header.
- **Unverified:** absence of the TF socket. The `MicroSD` block label and SD net names exist, but no TF-SD symbol was found in the image or in the text dump.
- **Unverified:** the ICM-20948 address 0x68, derived from AD0 tied low through 10k.
- **Unverified:** the 40-pin header mirrored numbering (same as on the General Driver).
- **Unverified:** TB6612 STBY wiring on TB1/TB2, which was not traced at full resolution.
- The sheet has a note near USB-UART about phones and OTG ("需要使用手机，如果需要安装固件，就OTG功能无法使用"). Its exact intent is unclear and it was not used for any connection data.
