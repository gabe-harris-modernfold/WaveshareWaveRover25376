# Chip list (all semiconductors in the WAVE ROVER)

Every IC and discrete semiconductor on the robot's boards, from the schematic transcriptions
(`hardware/schematics/*.md`), with the datasheet stored in [`datasheets/`](datasheets/).
Key ratings were read from those datasheets.

- **Boards:** **GD** = General Driver for Robots (ESP32 board) · **UPS** = UPS Module 3S · **OLED** = 0.91" module · **ACC** = optional accessory.
- **Sources:** datasheets are from the manufacturer where possible. Otherwise LCSC (manufacturer PDF) or RS Components (authorised distributor) was used.

## Processing and communication

| Board | Ref | Part | Manufacturer | Function | Key ratings / facts | Datasheet |
|---|---|---|---|---|---|---|
| GD | M2 | **ESP32-WROOM-32UE** | Espressif | MCU module (ESP32-D0WD-V3, 240 MHz dual-core, 4 MB flash, IPEX antenna) | VDD33 abs max 3.6 V. Total IO source current 1200 mA | [module](datasheets/ESP32-WROOM-32E_32UE_Espressif.pdf) · [chip](datasheets/ESP32_Series_Espressif.pdf) · [TRM](datasheets/ESP32_TechnicalReferenceManual_Espressif.pdf) |
| GD | U11 | **CP2102N** | Silicon Labs | USB-UART for ESP32 UART0 (USB-C #1), auto-program | VDD/VIO abs max 4.2 V, VREGIN 5.8 V. VID:PID 10c4:ea60 | [CP2102N](datasheets/CP2102N_SiliconLabs.pdf) |
| GD | U3 | **CP2102N** | Silicon Labs | LiDAR → USB passthrough (RX only, USB-C #2) | as above | [CP2102N](datasheets/CP2102N_SiliconLabs.pdf) |
| GD | U4 | **SN74LVC1G126** | TI | Servo-bus TX buffer (OE active-high) | VCC abs max 6.5 V, ±50 mA | [SN74LVC1G126](datasheets/SN74LVC1G126_TI.pdf) |
| GD | U5 | **SN74LVC1G125** | TI | Servo-bus RX buffer (OE active-low) | VCC abs max 6.5 V, ±50 mA | [SN74LVC1G125](datasheets/SN74LVC1G125_TI.pdf) |
| GD | U10 | **LSF0204** | TI | 4-ch I²C / INT level shifter, 3.3 V ↔ 1.8 V | VI/O abs max 7 V, 128 mA/ch | [LSF0204](datasheets/LSF0204_TI.pdf) |
| OLED | n/a | **SSD1306** | Solomon Systech | 128 × 32 OLED controller | VDD abs max 4 V. I²C 0x3C (SA0 = 0) / 0x3D | [SSD1306](datasheets/SSD1306_SolomonSystech.pdf) |

## Sensors

| Board | Ref | Part | Manufacturer | Function | Key ratings / facts | Datasheet |
|---|---|---|---|---|---|---|
| GD | U9 | **QMI8658C** | QST | 6-axis accel + gyro | VDD/VDDIO abs max 3.6 V. SA0 tied to GND → **0x6B** (SA0 = 1 → 0x6A). LGA-14. INT pins not wired to the ESP32 | [QMI8658C](datasheets/QMI8658C_QST.pdf) |
| GD | U8 | **AK09918C** | AKM | 3-axis magnetometer | **Vdd abs max 2.5 V** (1.8 V part, hence the RT9193-1.8 rail). I²C fixed **0x0C** | [AK09918C](datasheets/AK09918C_AKM.pdf) |
| GD | U7 | **BMP280** | Bosch | Pressure / temperature | VDD abs max 4.25 V. Printed 0xEE → SDO high → **0x77**. **Not fitted on this unit**: no ACK at 0x77 in the ESP32 bus scan (2026-12-19) | [BMP280](datasheets/BMP280_Bosch.pdf) |
| GD | U2 | **INA219** | TI | Pack-voltage + 5 V-branch current monitor, **0x42**, 0.01 Ω | VS abs max 6 V, IN± up to 26 V, 16 addresses | [INA219](datasheets/INA219_TI.pdf) |
| UPS | INA1 | **INA219** | TI | True battery current, **0x41**, bidirectional; shunt 0.01 or 0.1 Ω ⚠️ ([check](../docs/subsystems/power/README.md#ups-monitor-shunt-001-or-01-ω)) | as above | [INA219](datasheets/INA219_TI.pdf) |

## Motor drive

| Board | Ref | Part | Manufacturer | Function | Key ratings / facts | Datasheet |
|---|---|---|---|---|---|---|
| GD | TB1 | **TB6612FNG** | Toshiba | Dual H-bridge (A = left pair, B = right pair) | **VM max 15 V** (3S full = 12.6 V, 2.4 V margin), VCC 6 V, **1.2 A avg / 3.2 A peak per channel**, STBY tied high | [TB6612FNG](datasheets/TB6612FNG_Toshiba.pdf) |

## Power: General Driver

| Board | Ref | Part | Manufacturer | Function | Key ratings / facts | Datasheet |
|---|---|---|---|---|---|---|
| GD | U1 | **MP8759** | MPS | 5 V sync buck for host / logic ("5V-5A") | VIN 4.5–26 V, **8 A cont. / 10 A peak** (board labelled 5 A, limited by the inductor and thermals) | [MP8759](datasheets/MP8759_MPS.pdf) (alt. MP8756: not found) |
| GD | AMS-1 | **AMS1117-3.3** | Advanced Monolithic Systems | 3.3 V LDO (ESP32, CP2102N, TB6612 VCC…) | VIN max 15 V, 1 A, SOT-223 θJA 90 °C/W | [AMS1117](datasheets/AMS1117_AdvancedMonolithic.pdf) |
| GD | U6 | **RT9193-18** | Richtek | 1.8 V LDO for the IMU domain | VIN max 6 V, 300 mA | [RT9193](datasheets/RT9193_Richtek.pdf) (2013 rev.) |
| GD | M3 | **AO4407** | AOS | Input reverse-polarity P-FET | VDS −30 V, ID −12 A | [AO4407](datasheets/AO4407_AOS.pdf) |
| GD | M1 | **AO4407** | AOS | Ideal diode, buck → 5 V rail | as above | [AO4407](datasheets/AO4407_AOS.pdf) |
| GD | VT1, VT2 | **S8050** | JCET (CJ) | NPN auto-program (DTR/RTS → EN/IO0) | VCEO 25 V, 500 mA, SOT-23 | [S8050](datasheets/S8050_CJ.pdf) |
| GD | Q1, Q2, Q3 | PNP (part not printed) | ? | Ideal-diode gate drive; servo TX-enable | n/a | n/a |
| GD | D1, D2 | **MBR230LSFT1G** | onsemi | USB VBUS OR-ing Schottky | 30 V, 2 A | [MBR230LSFT1G](datasheets/MBR230LSFT1G_onsemi.pdf) |
| GD | TVS1 | **LTVS16H5.0ET5G** | LRC (Leshan Radio) | 5 V ESD/TVS on the rail | 1800 W pk, 150 A (8/20 µs) | [LTVS16H5.0ET5G](datasheets/LTVS16H5.0ET5G_LRC.pdf) |
| GD | D8 | **LM3Z3V6T1G** | LRC (Leshan Radio) | 3.6 V zener clamp on 3V3 | 200 mW, SOD-323 | [LM3Z series](datasheets/LM3Z3V3T1G_LRC.pdf) |
| GD | D4–D7 | LM3Z3V3T1G (**not fitted**) | LRC | Encoder-line clamps | Vz 3.1–3.5 V | [LM3Z series](datasheets/LM3Z3V3T1G_LRC.pdf) |
| GD | D3, D9 | **LL4148** | Vishay | Clamp diodes | 75 V, 300 mA | [LL4148](datasheets/LL4148_Vishay.pdf) |

## Power: UPS Module 3S

| Board | Ref | Part | Manufacturer | Function | Key ratings / facts | Datasheet |
|---|---|---|---|---|---|---|
| UPS | U8 | **S-8254AA** | ABLIC | 3S Li-ion protection (OV/UV/OC/short) | VDD/VMP abs max 26 V. 3S/4S via SEL. Thresholds depend on suffix (e.g. AAB = 4.25 V) | [S-8254A](datasheets/S-8254A_ABLIC.pdf) |
| UPS | U1–U6 | **AO4407A** | AOS | Protection (charge/discharge) and reverse-battery P-FETs | −30 V, −12 A, < 11 mΩ | [AO4407A](datasheets/AO4407A_AOS.pdf) |
| UPS | M1–M4 | P-MOSFET SO-8 (AO4407-type) | AOS? | Ideal diodes (charge in, output, 5 V) and output switch | n/a | [AO4407A](datasheets/AO4407A_AOS.pdf) (assumed) |
| UPS | U7, U9, U10 | **HY2213-BB3A** | HYCON | Per-cell balancer | VDD abs max 10 V. **Bleed starts at 4.200 ±0.025 V**, releases at 4.190 V | [HY2213](datasheets/HY2213-BB3A_HYCON.pdf) |
| UPS | Q1, Q4, Q5 | **SI2302** | Vishay | Balance bleed switches (62 Ω) | 20 V, 2.9 A, 75 mΩ | [SI2302CDS](datasheets/SI2302CDS_Vishay.pdf) |
| UPS | J*1 | **SY8286** (A) | Silergy | 5 V sync buck (≈5.2 V) for Type-C / header | VIN 4–23 V, **6 A** | [SY8286A](datasheets/SY8286A_Silergy.pdf) |
| UPS | U11 | **RT9193-33** | Richtek | 3.3 V LDO | 300 mA | [RT9193](datasheets/RT9193_Richtek.pdf) |
| UPS | U12 | **NDC7002N** | onsemi | Dual N-FET I²C level shifter | 50 V, 0.51 A | [NDC7002N](datasheets/NDC7002N_onsemi.pdf) |
| UPS | D1, D2 | **SMAJ13A** | Littelfuse | TVS on charge input and VBAT | 400 W, VR 13 V, VC ≈ 21.5 V (verify) | [SMAJ13A](datasheets/SMAJ13A_Littelfuse.pdf) |
| UPS | R4 | PPTC "16V 3A 1812" | n/a | Resettable fuse, charge input | 16 V / 3 A hold | n/a |

## Optional accessories

| Board | Part | Manufacturer | Key facts | Datasheet |
|---|---|---|---|---|
| ACC | **LD19** dTOF LiDAR | LDROBOT | 5 V (4.5–5.5 V), UART 230400, 12 m, 4500 Hz | [datasheet](datasheets/LD19_LDROBOT.pdf) · [protocol (LD06 = LD19)](datasheets/LD19_LD06-DevManual_LDROBOT.pdf) |
| ACC | **ST3215** bus servo | Waveshare / Feetech | User manual (setup/usage) | [manual](datasheets/ST3215_Waveshare.pdf) |

## Owned add-on: DFRobot SEN0628 ToF sensor

| Board | Ref | Part | Manufacturer | Function | Key ratings / facts | Datasheet |
|---|---|---|---|---|---|---|
| SEN0628 | n/a | **VL53L7CX** | STMicroelectronics | 8×8 multizone ToF, 940 nm VCSEL, 60° × 60° | AVDD 2.8/3.3 V, IOVDD 1.8/2.8/3.3 V, internal I²C 0x52 (8-bit), up to 350 cm, 60 Hz | [VL53L7CX](datasheets/VL53L7CX_ST.pdf) |
| SEN0628 | n/a | **RP2040** | Raspberry Pi | Sensor-module MCU (host I²C 0x30–0x33 / UART 115200) | Dual Cortex-M0+, 3.3 V IO | [RP2040](datasheets/RP2040_RaspberryPi.pdf) |
| SEN0628 | U6 | **TLV62569DBVR** | TI | 3.25 V buck from VCC (3.3–5 V) | n/a | (see [transcription](schematics/SEN0628_DFRobot.md)) |
| SEN0628 | U2 | **W25Q16JVUXIQ** | Winbond | 2 MB QSPI flash (firmware) | 3.3 V | n/a |
| SEN0628 | U1 | **2N7002KD** | various | Dual N-FET I²C/UART level shifter | n/a | n/a |
| SEN0628 | Q1 / Q2 | **AO3401** + **BCM857BS** | AOS / Nexperia-Diodes | Ideal diode VIN → VCC | n/a | n/a |
| SEN0628 | D1 | **SS24** | various | USB VBUS Schottky | 40 V, 2 A | n/a |
| SEN0628 | U7 | Unmarked 6-pin (D, C, VCC, RST, GND) | ? | 2-wire device on RP2040 IO6/IO7, likely an auth/ID chip ⚠️ | n/a | n/a |

## Owned add-on: AMG8833 thermal IR breakout (generic GY-AMG8833-style 18 × 17.5 mm board, measured; two Ø3 mm holes; pins VIN/GND/SCL/SDA/INT/AD0)

Brand: Teyleten Robot. The back-side photo shows a SOT-23-5 regulator, a SOT-23-6 dual N-MOSFET level shifter and a 4 × 10k pull-up array, matching the Adafruit topology. Exact part numbers ⚠️ not legible; the rows below are the Adafruit equivalents.

| Board | Ref | Part | Manufacturer | Function | Key ratings / facts | Datasheet |
|---|---|---|---|---|---|---|
| AMG8833 | U1 | **AMG8833** Grid-EYE | Panasonic | 8×8 thermopile array, 60° FoV | 3.3 V ± 0.3 V, 4.5 mA, 0–80 °C ±2.5 °C, 10 fps, I²C 0x68/0x69 | [Grid-EYE spec](datasheets/AMG8833_GridEYE_Panasonic.pdf) |
| AMG8833 | U2 | MIC5225-3.3 (Adafruit ref.; clones vary ⚠️) | Microchip | 3.3 V LDO | n/a | n/a |
| AMG8833 | Q1, Q2 | BSS138 (Adafruit ref.) | various | I²C level shift | n/a | n/a |

## Owned add-on: AS7341 spectral breakout (generic 15 × 20 mm board, measured; one Ø3 mm hole; pins SDA/SCL/VCC/GND + GPIO/INT; 2 white LEDs)

Only the AS7341 and the 2 white LEDs are confirmed from the listing images. The regulator and level-shifter rows are from the Adafruit reference and are ⚠️ unverified on this board.

| Board | Ref | Part | Manufacturer | Function | Key ratings / facts | Datasheet |
|---|---|---|---|---|---|---|
| AS7341 | U1 | **AS7341** | ams-OSRAM | 11-channel spectral sensor (F1–F8, Clear, NIR, flicker) | **VDD 1.8 V (abs max 2.2 V)**, 300 µA, I²C 0x39 | [AS7341](datasheets/AS7341_amsOSRAM.pdf) |
| AS7341 | U2 | AP7312-3.3/1.8 (Adafruit ref.; clones vary ⚠️) | Diodes Inc. | Dual LDO 3.3 V + 1.8 V | n/a | n/a |
| AS7341 | Q | BSS138 ×2 (Adafruit ref.) | various | I²C shift to 1.8 V | n/a | n/a |
| AS7341 | LED | White LED (Adafruit: 1 × EAHC2835WD6; **owned board: 2 × white LEDs**, part unknown) | n/a | Illumination | n/a | n/a |

## Available add-ons: DFRobot C4001 radars (SEN0609, SEN0610)

| Board | Ref | Part | Manufacturer | Function | Key ratings / facts | Datasheet |
|---|---|---|---|---|---|---|
| SEN0609 / SEN0610 | n/a | 24 GHz FMCW radar SoC (QFN, **not named** by DFRobot) ⚠️ | ? | Presence, distance and speed radar with integrated patch antennas | 3.3/5 V module supply | [SEN0609 module datasheet + protocol](datasheets/SEN0609_C4001_25m_DFRobot_datasheet.pdf), [dimensions](datasheets/SEN0609_C4001_25m_DFRobot_dimension.pdf). SEN0610: none published |

## Owned add-on (part of the robot): DFRobot HUSKYLENS 2 (SEN0638)

No schematic is published. Parts are from the product page. See [sensors](../docs/subsystems/sensors/README.md#dfrobot-huskylens-2-ai-vision-sensor-owned-part-of-the-robot).

| Board | Ref | Part | Manufacturer | Function | Key ratings / facts | Datasheet |
|---|---|---|---|---|---|---|
| HUSKYLENS 2 | n/a | **K230** | Canaan Kendryte | Dual-core RISC-V SoC, 1.6 GHz, 6 TOPS KPU | 1 GB LPDDR4, 8 GB eMMC | n/a (no public PDF found) |
| HUSKYLENS 2 | n/a | GC2093 | GalaxyCore | 2 MP 1/2.9" image sensor, 60 fps | n/a | n/a |
| HUSKYLENS 2 | n/a | Protocol | DFRobot | I²C 0x50 / UART 115200, `0x55 0xAA` frames | n/a | [HUSKYLENS2_Protocol_V0.4.md](datasheets/HUSKYLENS2_Protocol_V0.4.md) |

## Owned add-on: UNIHIKER K10 (DFR0992) + DFR1216 expansion board

See [unihiker-k10.md](../docs/subsystems/payloads/unihiker-k10.md). Sources: [K10 schematic](datasheets/UNIHIKER_K10_DFR0992_schematic.pdf), [DFR1216 schematic](datasheets/DFR1216_UNIHIKER_expansion_schematic.pdf).

| Board | Ref | Part | Manufacturer | Function | Key ratings / facts | Datasheet |
|---|---|---|---|---|---|---|
| K10 | U4 | **ESP32-S3-WROOM-1 N16R8** | Espressif | MCU, Wi-Fi, BLE | 16 MB flash, 8 MB PSRAM, 240 MHz | [ESP32-S3-WROOM-1](datasheets/ESP32-S3-WROOM-1_Espressif.pdf) |
| K10 | U5 | XL9535QF24 | Xinlong | 16-bit I²C I/O expander | 0x20; edge P2–P6, P8–P15, keys, LCD backlight, camera reset | n/a |
| K10 | Z2 | ILI9341 | Ilitek | 240 × 320 TFT controller (SPI) | n/a | [ILI9341](datasheets/ILI9341_Ilitek.pdf) |
| K10 | M1 | GC2145 | GalaxyCore | 2 MP camera sensor, DVP | SCCB on the shared I²C | n/a |
| K10 | U6 / U7 | BL8555-28PRA / AP7343Q-18W5 | Belling / Diodes | Camera LDOs 2.8 V / 1.8 V | n/a | n/a |
| K10 | U8 | ES7243E | Everest | Stereo audio ADC (I²S) | I²C 0x15 ⚠️ | n/a |
| K10 | U9, U10 | MSM381ACT001 | Memsensing | Analog MEMS microphones | n/a | n/a |
| K10 | U11 | NS4168 | Nsiway | I²S class-D amplifier | 2 W speaker | n/a |
| K10 | U1 | AHT20 | Aosong | Temperature/humidity | 0x38 | [AHT20](datasheets/AHT20_Aosong.pdf) |
| K10 | U2 | LTR-303ALS-01 | Lite-On | Ambient light | 0x29 | n/a |
| K10 | U3 | SC7A20H | Silan | 3-axis accelerometer | 0x19 | n/a |
| K10 | U15 | GT30L24A3W | Genitop | Font ROM (SPI) | n/a | n/a |
| K10 | RGB1–3 | WS2812 | Worldsemi | RGB LEDs | n/a | n/a |
| DFR1216 | U6 | **APM32F103RBT6** | Geehy | Coprocessor (STM32F103 equivalent): motors, servos, IR, SR04, GPIO | I²C 0x33, 8 MHz crystal, SWD | n/a |
| DFR1216 | U1–U4 | YX-75V18 | Youxin | Single H-bridge per motor | Rating unknown ⚠️; +VM about 5 V | n/a |
| DFR1216 | U7 | TP4056 | NanJing Top Power | 1S Li-ion charger | about 550 mA | [TP4056](datasheets/TP4056_NanJing_Top_Power.pdf) |
| DFR1216 | U8 | TPS61023DRLR | TI | Boost to 5.00 V | 1.5 A rated output | [TPS61023](datasheets/TPS61023_TI.pdf) |
| DFR1216 | U10 | TLV62569DBV | TI | Buck to 3.25 V | 1.5 A rated | (same family as SEN0628) |
| DFR1216 | Q2–Q7 | BCM857BS, AO3401 | Nexperia, AOS | Power path / 5 V I²C switching | n/a | n/a |
| DFR1216 | D1, D3–D6 | SS34, SBR3A40SA, 1N5819W | various | Schottky power-path diodes | n/a | n/a |
| DFR1216 | IR1 | H638T-TR2 | n/a | IR receiver | n/a | n/a |
| DFR1216 | RGB0/1 | WS2812 | Worldsemi | RGB LEDs | n/a | n/a |

## Not semiconductors / no datasheet

| Item | Note |
|---|---|
| GF12-N20 motors ×4 | No datasheet. Specs in [motors.md](../docs/subsystems/drivetrain/motors.md) |
| 18650 cells | User-supplied. Use the cell maker's datasheet |
| Switches, keys, TF socket, connectors | See [BOM §3](../docs/bom.md#3-connectors-and-cables-complete) |

## Design-margin notes from the datasheets

- **TB6612FNG VM 15 V max vs 12.6 V full pack:** fine on 3S. **Never use 4S** (16.8 V).
- **TB6612 1.2 A average per channel** carries two stock N20s (0.9 A at stall). Two encoder N20s (2.2 A at stall) exceed the average rating, so ramp commands and avoid stalls.
- **MP8759 is rated 8 A**, but the board's "5 A" label reflects the inductor and copper. Treat 5 A as the limit for host + LiDAR + servos.
- **AK09918C is a 1.8 V-only part** (2.5 V abs max). Never connect it directly to the 3.3 V bus.
- **HY2213-BB3A balances at 4.20 V.** Balancing happens only at the top of charge, so leave the rover on the charger after it turns green to let the cells equalise.
- **S-8254AA thresholds depend on the full suffix.** Read the marking on your chip to get the exact over/under-voltage values.
- **Datasheet revisions:** the RT9193 copy is DS9193-16 (2013), and the QMI8658C copy came via LCSC. Newer revisions may exist.
