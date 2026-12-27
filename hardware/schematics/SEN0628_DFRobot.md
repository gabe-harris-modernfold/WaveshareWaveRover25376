# DFRobot SEN0628 "Matrix LiDAR Distance Sensor": schematic transcription

Source: [`../datasheets/SEN0628_DFRobot_schematic.pdf`](../datasheets/SEN0628_DFRobot_schematic.pdf)
(https://dfimg.dfrobot.com/wiki/21121/SEN0628_rp2040-8-8-matrix_schematics_v1.0.pdf), rev **V1.0**, 2024-12-18, drawn "lfwag-CD".
Sheets 1–4 are the schematic (Main, TOF, POWER, Connect). PDF pages 5–17 are PCB layer prints (not transcribed).
Owned sensor; see [sensors](../../docs/subsystems/sensors/README.md#dfrobot-sen0628-88-matrix-tof-owned).

## Summary

```
J1 PH2.0-4P ── VIN ─► Q1 AO3401 ideal diode (BCM857BS gate driver) ─┬─► VCC ─► U6 TLV62569 buck ─► 3V3 (3.25 V) ─► RP2040, flash, VL53L7CX, LED2
                                                                    │
USB-C (U5) ── VUSB ─► D1 SS24 Schottky ─────────────────────────────┘
J1 SDA/TX, SCL/RX ◄─ 10k to VIN ─ U1 2N7002KD shifter ─ 10k to 3V3 ─► RP2040 GPIO16 (SDA0/TX0) / GPIO17 (SCL0/RX0)
RP2040 GPIO2/3 (I2C1) ─► VL53L7CX (0x29), own private bus with 2.2k pull-ups
USB-C D+/D− ─► RP2040 USB (firmware update, "USB flash drive" mode)
```

## Component table

| Ref | Part (as printed) | Function | Notes |
|---|---|---|---|
| U3 | **RP2040** | Module MCU: runs DFRobot firmware, I²C slave / UART to the host, I²C master to the ToF | IOVDD 3V3, internal VREG to 1V1 (DVDD). ADC_AVDD 3V3 via R6 200R + C13 |
| U2 | **W25Q16JVUXIQ** | 16 Mbit (2 MB) QSPI flash, firmware storage | 3V3 |
| X1 | 12 MHz crystal | RP2040 clock | C20/C21 22 pF, R15 1k series, R14 NC |
| K1 | Push button "BOOT" | Pulls QSPI_SS low via R5 1k: RP2040 USB bootloader | n/a |
| RUN | Test point | RP2040 reset | n/a |
| U4 | **VL53L7CX** | 8×8 ToF sensor | AVDD (B1/B7) and IOVDD (A4) at 3V3. C14 4.7 µF, C17 100 nF. **I²C address 0x29** (7-bit) on the private bus |
| R7, R8 | 2.2k | VL53L7CX SCL/SDA pull-ups to 3V3 | n/a |
| R9, R10 | 47k | INT and LPn pull-ups to 3V3 | n/a |
| R12 | 47k | I2C_RST pull-down | n/a |
| R11 | 47k | RSVD6 to IOVDD (per ST) | RSVD1–4 to GND |
| U6 | **TLV62569DBVR** | 3.3 V sync buck, VCC → 3V3 | L1 2.2 µH. R24 44.2k / R25 10k, VFB 0.6 V → **Vout 3.25 V** (as noted on the sheet). C1 10 µF + C3 100 nF in; C4/C5 22 µF + C6 100 nF out. C2 22 pF NC. EN tied to VIN |
| LED2 + R23 | Red LED + 2.2k | Power LED on 3V3 | n/a |
| Q1 | **AO3401** P-MOSFET | Ideal diode VIN → VCC (blocks USB back-feed into the host's VIN) | Gate driven by Q2 |
| Q2A/Q2B | **BCM857BS-7-F** matched PNP pair | Ideal-diode controller for Q1 | R17/R18 100k to GND |
| D1 | **SS24** Schottky | VUSB → VCC (USB-C power OR-ing) | n/a |
| U1 | **2N7002KD** dual N-MOSFET | Bidirectional I²C/UART level shifter, VIN side ↔ 3V3 side | Gates at 3V3. **R2/R3 10k pull-ups to VIN** (connector side); R4/R16 10k to 3V3 (MCU side) |
| U5 | USB Type-C receptacle | USB 2.0 to RP2040 | CC1/CC2: R19/R21 5.1k to GND (sink). Shell to GND |
| K2 | 3-position DIP switch (silkscreen: 3 = **A1**, 2 = **A0**, 1 = **I2C** / UART) | Address and mode select, read by RP2040 IO9 (K_A1), IO10 (K_A0), IO11 (mode) | R1/R13/R20 10k pull-ups to 3V3; switch ON = GND. Mode/address mapping from the DFRobot board drawing |
| U7 | 6-pin IC, pins D, C, VCC, RST, GND, NC (part number not printed) | 2-wire device on RP2040 IO6 (M_D) / IO7 (M_C) | R22/R26 10k pull-ups. Likely an authentication/ID chip ⚠️ unidentified |
| MH1–MH6, FD1–FD4 | Mounting holes, fiducials | n/a | n/a |
| C7–C12, C15, C16, C18, C19, C22–C24 | 100 nF / 2.2 µF | Decoupling (flash, RP2040 IOVDD/DVDD/USB/VREG) | n/a |

## Connector J1 (PH2.0-4P, Gravity)

| Pin | Net | Notes |
|---|---|---|
| 1 | **SDA/TX** | I²C SDA, or UART TX (module → host) in UART mode. 10k pull-up to **VIN** |
| 2 | **SCL/RX** | I²C SCL, or UART RX (host → module). 10k pull-up to **VIN** |
| 3 | GND | Confirmed by the board silkscreen (VCC, GND, C/R, D/T) |
| 4 | **VIN** (silkscreen "VCC") | 3.3–5 V |

## RP2040 pin use

| RP2040 pin | GPIO | Net | Function |
|---|---|---|---|
| 2 | GPIO0 | TOF_LPn | VL53L7CX LPn (comms enable) |
| 3 | GPIO1 | TOF_INT | VL53L7CX interrupt |
| 4 | GPIO2 | SDA1 (TOF_SDA) | I2C1 SDA to the ToF |
| 5 | GPIO3 | SCL1 (TOF_SCL) | I2C1 SCL to the ToF |
| 6 | GPIO4 | TOF_RST | VL53L7CX I2C_RST |
| 8 | GPIO6 | M_D | U7 data |
| 9 | GPIO7 | M_C | U7 clock |
| 12 | GPIO9 | K_A1 | K2 switch (address bit 1) |
| 13 | GPIO10 | K_A0 | K2 switch (address bit 0) |
| 14 | GPIO11 | K2 switch 1 | I²C / UART mode select |
| 27 | GPIO16 | SDA0/TX0 | Host I²C0 SDA / UART0 TX, via level shifter to J1-1 |
| 28 | GPIO17 | SCL0/RX0 | Host I²C0 SCL / UART0 RX, via level shifter to J1-2 |
| 46/47 | USB_DM/DP | USB_N/USB_P | USB-C |
| 24/25 | SWCLK/SWDIO | n/a | Debug, not broken out on the sheet |
| 26 | RUN | RUN | Test point |

The host-facing address (0x30–0x33) is set in firmware from K_A0/K_A1. The VL53L7CX itself stays at 0x29 on its private bus, so it **never appears on the host bus**.

## Consequences for the WAVE ROVER (if read by the host)

- **Power VIN from 3.3 V, not 5 V.** The connector-side I²C pull-ups (R2/R3) go to VIN. At 5 V they would pull the host's 3.3 V I²C pins to 5 V, which it can't tolerate. At VIN = 3.3 V the buck runs in dropout (100 % duty), so 3V3 ≈ VIN minus small drops (≈ 3.2 V). That's within the VL53L7CX/RP2040 range. ⚠️ Not measured.
- **USB-C plugged in while on the rover is safe for the host:** Q1 (ideal diode) blocks VUSB from back-feeding VIN.
- **Pull-up budget (earlier plan, host add-on bus):** this board adds 10k to VIN (3.3 V). With the AMG8833 and AS7341 boards' pull-ups in parallel, the bus stays well above the I²C minimum (≈ 3k total).
- **Mode/address (from the board drawing):** K2 switch 1 = I²C/UART, switch 2 = A0, switch 3 = A1. The printed address table gives A0/A1 = 0/0 → **0x30**, 0/1 → 0x31, 1/0 → 0x32, 1/1 → 0x33. Power-cycle after changing them (wiki). Project setting: I²C, A0 = A1 = 0 → 0x30.

## Mechanical (DFRobot dimension drawing)

| Item | Value |
|---|---|
| Board outline | **42 × 27.5 mm** (main body 42 × 22 mm + a 22 mm-wide tab at the bottom carrying the USB-C), corner radius R3.5 |
| Height | **11.5 mm** overall, PCB 1.6 mm |
| Mounting holes | **6 × Ø3.1 mm (M3)**: 2 top corners **35 mm** apart, centres 3.5 mm below the top edge. 2 side holes 35 mm apart, **15 mm** below the top pair. 2 tab holes **15 mm** apart, 5.5 mm below the side pair |
| Front (connector side) | PH2.0-4P J1 (VCC, GND, C/R, D/T), BOOT button, K2 DIP switch, I²C address table, PWR LED |
| Back | **VL53L7CX probe at the top-centre edge**, RP2040, crystal, USB-C on the tab |
| Zone layout | 8 × 8 grid x0…x7 (left → right) × y0…y7 (top → bottom), seen looking out from the sensor with the board upright (connector at the bottom), per the DFRobot zone diagram. ⚠️ Confirm mirroring on hardware (wave a hand across) |
| Bracket | Supplied aluminium bracket with thumb screws gives a tilt adjustment |
