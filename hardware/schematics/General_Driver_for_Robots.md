# General Driver for Robots: schematic reference

Source: [General_Driver_for_Robots_schematic.pdf](General_Driver_for_Robots_schematic.pdf) (Waveshare, single-page Altium schematic). This is the ESP32 driver board used in the WAVE ROVER.

Transcribed from the PDF render (high-res crops) and checked against a `pdftotext` dump. Anything not legible or inferred is marked **unverified**. Connector families and pitches are only given where the schematic prints them. Otherwise they are marked "not printed".

## Overview

The board is built around an **ESP32-WROOM-32UE** module (M2, U.FL/IPEX antenna variant). Its function blocks are:

- **PWR-IN**: 2-pin battery input H1. Then an AO4407 P-MOSFET for reverse-polarity protection, a slide power switch SW1 and the `DC_IN` rail. An INA219 shunt (0.01 R) sits between `DC_IN` and `VIN`.
- **5V-5A buck**: MP8759 (alt. MP8756), `VIN` 6-12 V to 5 V. A discrete AO4407 "ideal diode" follows (PNP pair). This rail feeds the 40-pin host header ("5V Power for RPi/Jetson nano").
- **Power**: Two USB-C VBUS inputs are OR'd onto `VDD5V` through MBR230 Schottky diodes. An AMS1117-3.3 LDO makes `VDD3V3`/`3V3`. An RT9193-1.8 LDO makes 1.8 V for the IMU.
- **IMU**: QMI8658C 6-axis and AK09918C 3-axis magnetometer, plus a BMP280 footprint. All of them are on a 1.8 V I2C bus. An LSF0204 level shifter connects that bus to the ESP32's 3.3 V bus.
- **Motor**: One TB6612FNG dual H-bridge powered from `DC_IN`. Each channel has two 2-pin motor ports and one 6-pin encoder-motor port.
- **Bus servo**: Half-duplex UART1 built from SN74LVC1G126 + SN74LVC1G125 buffers and a PNP direction switch. It drives two 3-pin servo headers powered from `DC_IN`.
- **USB to UART**: Two CP2102N chips. U11 connects the ESP32 UART0 to USB-C #1 and has DTR/RTS auto-program. U3 is the LiDAR bridge: LiDAR TX goes to U3 and out on USB-C #2.
- **Other**: MicroSD (SPI), EN/BOOT keys, PWM servo header, I2C header, 7-pin expansion header, power LED.

## Component table

| Designator | Part number (as printed) | Function | Key values | Notes |
|---|---|---|---|---|
| M2 | ESP32-WROOM-32UE | Main MCU module | 3.3 V (`VDD3V3`) | Block title "ESP-32UE". UE = external-antenna (IPEX) variant |
| TB1 | TB6612FNG | Dual DC motor H-bridge | VM1/2/3 = `DC_IN`; Vcc = 3V3 | STBY (pin 19) tied to 3V3, so the driver is always enabled. C23 10 uF + C28 0.1 uF on `DC_IN`; C29 0.1 uF on Vcc |
| U9 | QMI8658C | 6-axis accel/gyro | VDD/VDDIO = 1.8 V | SDO/SA0 tied to GND. INT1/INT2 go to LSF0204 A2/A3 |
| U8 | AK09918C | 3-axis magnetometer | VDD = 1.8 V | On the 1.8 V I2C bus |
| U7 | BMP280 | Barometric pressure sensor | VDD/VDDIO = 1.8 V; "Addr 0xEE", "I2C address=1110111x(R/W)" | CSB tied high (I2C mode). Whether it is fitted on production boards is **unverified** |
| U10 | LSF0204PWR | 4-ch bidirectional level shifter | VCCA = 1.8 V, VCCB = VDD3V3 | B1/B2 = `MPU_INT2`/`MPU_INT1`, B3/B4 = `IIC_SCL`/`IIC_SDA` (3.3 V). A1/A2 = `INT2`/`INT1`, A3/A4 = `I2C_SCL`/`I2C_SDA` (1.8 V). OE pulled to 1.8 V via R41 10 k. Pull-ups: R39/R40 4.7 k to VDD3V3 (B side), R37/R38 4.7 k to 1.8 V (A side) |
| U6 | RT9193-1.8GB | LDO 3.3 V to 1.8 V | Vout 1.8 V | C32 10 uF, C33 1 uF in; C34 1 uF, C35 0.1 uF out; C36 22 nF BP |
| AMS-1 | AMS1117-3.3 | LDO `VDD5V` to `VDD3V3`/`3V3` | Vout 3.3 V | PWR1 10 uF, PWR2 104 in; PWR3 10 uF, PWR4 104 out |
| U1 | MP8759 (MP8756) | Sync buck `VIN` to 5 V | Heading "5V-5A"; FB R5 75 k / R7 10 k | Vout is about 5.1 V if VFB = 0.6 V (datasheet value assumed, **unverified**). L1 1.5 uH "7\*7\*5"; R1 3.3 R + C1 220 nF bootstrap; EN pulled up by R4 1.5 M (R10 NS). R3/C2/R6 NC. Designator read from the text dump (`PIU1xx`); not legible in the image |
| M1 | AO4407 (MOSFET-P SO-8) | Reverse-current blocking / ideal diode, buck output to `5V`/`VDD5V` | n/a | Gate driven by matched PNPs Q1/Q2 (R8 100 k, R9 470 k). C14 10 uF + C6 100 uF/10 V after it |
| M3 | AO4407 (MOSFET-P SO-8) | Input reverse-polarity protection | n/a | Drain = H1 pin 1 (`VDD_DC_JACK`), source to SW1, gate to GND via R49 2 k |
| SW1 | Switch1P2T | Main power switch | n/a | Output net `DC_IN` |
| U2 | INA219 (SOP-8) | Bus voltage/current monitor | **I2C 0x42** (A1 = GND, A0 = SDA); shunt R11 **0.01 R** | IN+ on `DC_IN`, IN- on `VIN`. Vs = 3V3. See note on what current it measures |
| U11 | CP2102N | USB-UART for the ESP32 (USB-C #1) | n/a | TXD to `U0RX` via R47 1 k; RXD to `U0TX` via R48 1 k. DTR/RTS go to the auto-program circuit. VBUS/REGIN from 5V. R44 10 k (U0RX) and R45 10k/NC (U0TX) pull-ups to 3V3OUT |
| U3 | CP2102N | USB-UART for the LiDAR (USB-C #2) | n/a | Only RXD (pin 25) is used: `CP_RX` via R15 1 k. TXD is unconnected, so it is receive-only. REGIN/VBUS from 5V |
| VT1, VT2 | S8050 | Auto-program (DTR/RTS to EN/IO0) | R22, R23 12 k | Standard ESP32 cross-coupled circuit; truth table printed on the sheet |
| U4 | SN74LVC1G126DBV | Servo bus TX buffer (OE active-high) | VCC 3V3 | A = `U1TXD`, OE = `TXEN`, Y = `DATA` (R28 10 k pull-up to 3V3) |
| U5 | SN74LVC1G125DBV | Servo bus RX buffer (OE active-low) | VCC 3V3 | A = `DATA`, OE = `TXEN`, Y = `U1RXD` |
| Q3 | PNP (part number not printed) | Generates `TXEN` from `U1TXD` | R30 10 k base; R32 + R33 10 k + 10 k to GND | R29/R31 10 k pull-ups on U1TXD/U1RXD |
| D1, D2 | MBR230LSFT1G | USB VBUS OR-ing Schottkys | n/a | D1: `VDDUSB` (USB-C #1); D2: `VDDUSB1` (USB-C #2), both to `VDD5V` |
| TVS1 | LTVS16H5.0ET5G (as printed) | TVS on 3V3 rail | 5.0 V class | Exact part string **unverified** (text dump shows a trailing "5") |
| D8 | LM3Z3V6T1G | 3.6 V zener clamp on `VDD3V3` | 3.6 V | Fitted (no "NC" prefix) |
| D3 | LL4148 | Diode on `VDD3V3` to GND | n/a | Next to C30 330 uF/6.3 V and C31 0.1 uF bulk on 3V3 |
| D9 | LL4148 | Clamp on servo-bus power (`DC_IN`) to GND | n/a | Near H5 |
| D4-D7 | NC/LM3Z3V3T1G | 3.3 V clamps on encoder lines A_C1/A_C2/B_C1/B_C2 | 3.3 V | Not fitted ("NC") |
| L2 + R2 | LED + 2.2 k | Power LED on VDD3V3 | n/a | n/a |
| S2 | Key, "KEY_RST/USER" | EN reset | R16 10 k pull-up, C18 104 | Chinese note on the sheet: EN must reach ground faster than IO0 |
| S1 | Key, "KEY_FLASH" | IO0 boot | R17 10 k pull-up | n/a |
| TF1 | TF-SD | MicroSD socket (SPI mode) | n/a | R25/R26/R27 10 k pull-ups on SPI_CK / SPI_MO / SD_CS. **R24 on SPI_SO (GPIO12) is NC**, which keeps the GPIO12 strapping pin low. CD (pin 9) tied to GND |
| R19, R46, R21/R34/R35/R36 | 10 R | Series resistors | n/a | IO5 to P3, IO4 to H2, encoder lines |

## Connector table

| Designator | Type / family / pitch | Pins | Pin-by-pin (as drawn) | What plugs in |
|---|---|---|---|---|
| H1 | "Header 2+0" (family/pitch **not printed**; known context: XH2.54) | 2 | 1 = `VDD_DC_JACK` (+), 2 = GND | Battery / UPS output (6-12 V) |
| P4 | 2x20 header (pitch not printed; 2.54 mm standard) | 40 | See [40-pin header](#40-pin-host-header-p4--p2) | Raspberry Pi / Jetson Nano (host) |
| P2 | 2x20 header, mirror of P4 | 40 | Pins 11-40 pass straight through from P4; same nets as P4 | Stacking / pass-through |
| Type_C1 | USB Type-C (16-pin receptacle symbol) | n/a | VBUS = `VDDUSB`, DP/DN = `USBD_P`/`USBD_N` (to U11), CC1/CC2 5.1 k to GND (R18, R20) | PC for ESP32 flashing/serial |
| Type_C2 | USB Type-C | n/a | VBUS = `VDDUSB1`, DP/DN = `D_P`/`D_N` (to U3), CC 5.1 k (R42, R43) | Host USB for the LiDAR data stream |
| H7 | **PH2.0**, 4-pin (printed) | 4 | 1 = `CP_RX` (LiDAR TX in), 2 = not connected, 3 = GND, 4 = 5V | LiDAR (e.g. LD19/D500 style UART LiDAR) |
| H3 | "Header6+0" (family not printed; known context PH2.0 6P) | 6 | 6 = MA1, 5 = 3V3, 4 = A_C1 (via R35 10 R), 3 = A_C2 (via R36 10 R), 2 = GND, 1 = MA2 | Motor A with Hall encoder (encoder powered at 3.3 V) |
| H4 | "Header6+0" | 6 | 6 = MB1, 5 = 3V3, 4 = B_C1 (R21 10 R), 3 = B_C2 (R34 10 R), 2 = GND, 1 = MB2 | Motor B with Hall encoder |
| MOTOR-A1, MOTOR-A2 | "Header 2+0" (family not printed; known context PH2.0 2P) | 2 | 2 = MA1, 1 = MA2 (A1 and A2 in parallel) | Left/right side motors, channel A (WAVE ROVER: 2 motors per side) |
| MOTOR-B1, MOTOR-B2 | "Header 2+0" | 2 | 2 = MB1, 1 = MB2 (parallel) | Channel B motors |
| H5, H6 | "Header 3" (family **not printed**) | 3 | 3 = GND, 2 = `DC_IN`, 1 = `DATA` | Serial bus servos (ST/SC series, half-duplex TTL) |
| H2 | "Header 3", labelled 舵机接口 ("servo interface") | 3 | 1 = IO4 (via R46 10 R), 2 = 5V, 3 = GND | PWM servo / GPIO4 accessory |
| P1 | "Header 4" (IIC block) | 4 | 1 = VDD3V3, 2 = GND, 3 = IIC_SDA, 4 = IIC_SCL | I2C peripherals (e.g. SSD1306 OLED @0x3C used by firmware) |
| P3 | "Header 7" | 7 | 1 = IO5 (via R19 10 R), 2 = VDD3V3, 3 = GND, 4 = IO16, 5 = IO27, 6 = `CP_RX`, 7 = `U0RX` | Expansion/debug. IO16/IO27 are shared with encoder B |
| TF1 | MicroSD (TF) socket | 8 + CD | 2 = SD_CS, 3 = SPI_MO, 4 = VDD3V3, 5 = SPI_CK, 6 = GND, 7 = SPI_SO, 1/8 NC | microSD card |
| ESP32 antenna | IPEX (implied by "-32UE") | n/a | n/a | External 2.4 GHz antenna (connector itself is on the module) |

### 40-pin host header (P4 / P2)

Pin numbers below are **as drawn on the schematic**. The schematic numbering is odd/even swapped compared with the standard Raspberry Pi numbering. This matches a header that is mirrored because it is mounted on the underside to mate with the Pi. The "RPi pin" column is an interpretation and is **unverified**, but every net matches the RPi function on that basis.

| Schematic pin | Net | RPi pin (mirrored interpretation) | RPi function |
|---|---|---|---|
| 1, 3 | 5V | 2, 4 | 5 V power (board **supplies** the host) |
| 2 | no label (P4-2 to P2-2 only) | 1 | 3V3 (not connected to the board's 3V3) |
| 4 | IIC_SDA | 3 | GPIO2 / SDA1 |
| 6 | IIC_SCL | 5 | GPIO3 / SCL1 |
| 7 | P_TX (to ESP32 `U0RXD`, GPIO3) | 8 | GPIO14 / TXD |
| 9 | P_RX (from ESP32 `U0TXD`, GPIO1) | 10 | GPIO15 / RXD |
| 5, 19, 29, 33 | GND | 6, 20, 30, 34 | GND |
| 10, 26, 40 | GND | 9, 25, 39 | GND |
| 8, 11-40 (others) | pass-through P4 to P2 | n/a | Not used by the board |

## ESP32 GPIO map

| GPIO | Module pin | Net | Function | Goes to |
|---|---|---|---|---|
| EN | 3 | `#EN` | Reset | S2 KEY_RST/USER, VT1 auto-program, R16/C18 |
| GPIO0 | 25 | IO0 | Boot strap | S1 KEY_FLASH, VT2 auto-program |
| GPIO1 | 35 | U0TXD / `U0TX` | UART0 TX (host + USB) | Header `P_RX`; U11 RXD via R48 1 k |
| GPIO3 | 34 | U0RXD / `U0RX` | UART0 RX | Header `P_TX`; U11 TXD via R47 1 k; P3-7 |
| GPIO2 | 24 | IO2 | n/a | No connection found besides the module label (**unverified**) |
| GPIO4 | 26 | IO4 | PWM servo / GPIO | H2-1 via R46 10 R |
| GPIO5 | 29 | IO5 | GPIO | P3-1 via R19 10 R |
| GPIO12 | 14 | SPI_SO | SD MISO (D0) | TF1-7 (pull-up R24 NC, strapping pin) |
| GPIO13 | 16 | SPI_MO | SD MOSI (CMD) | TF1-3 |
| GPIO14 | 13 | SPI_CK | SD SCK | TF1-5 |
| GPIO15 | 23 | SD_CS | SD CS (CD/D3) | TF1-2 |
| GPIO16 | 27 | B_C2 | Encoder B phase 2 | H4-3, P3-4 |
| GPIO17 | 28 | S1 | TB6612 **AIN2** | TB1-22 |
| GPIO18 | 30 | U1RXD | Servo bus RX | U5 Y |
| GPIO19 | 31 | U1TXD | Servo bus TX | U4 A, Q3 |
| GPIO21 | 33 | S2 | TB6612 **AIN1** | TB1-21 |
| GPIO22 | 36 | S3 | TB6612 **BIN1** | TB1-17 |
| GPIO23 | 37 | S4 | TB6612 **BIN2** | TB1-16 |
| GPIO25 | 10 | S0 | TB6612 **PWMA** | TB1-23 |
| GPIO26 | 11 | S5 | TB6612 **PWMB** | TB1-15 |
| GPIO27 | 12 | B_C1 | Encoder B phase 1 | H4-4, P3-5 |
| GPIO32 | 8 | IIC_SDA | I2C SDA (3.3 V) | INA219, LSF0204 B4, P1-3, host header |
| GPIO33 | 9 | IIC_SCL | I2C SCL (3.3 V) | INA219, LSF0204 B3, P1-4, host header |
| GPIO34 | 6 | A_C1 | Encoder A phase 1 (input-only pin) | H3-4 |
| GPIO35 | 7 | A_C2 | Encoder A phase 2 (input-only pin) | H3-3 |
| GPIO36/39 | 4/5 | SVP / SVN | n/a | Labels only; no other connection found |
| GPIO6-11 | 17-22 | SD2/SD3/CMD/CLK/SD0/SD1 | Module flash | Not brought out |

All of these match the firmware pin set in the brief: PWMA 25, AIN1 21, AIN2 17, PWMB 26, BIN1 22, BIN2 23, encoders 34/35 and 27/16, I2C 32/33, servo RX 18 / TX 19, SD 14/12/13/15, UART0 1/3. `MPU_INT1`/`MPU_INT2` (IMU interrupts, 3.3 V side) are **not connected to any ESP32 GPIO** on this sheet.

## Power tree

```
H1 (6-12 V, battery / UPS VBAT)
 └─ M3 AO4407 P-MOSFET (reverse-polarity protection, gate to GND via 2k)
     └─ SW1 power switch
         └─ DC_IN ─┬─ TB6612FNG VM (motors)
                   ├─ H5/H6 servo bus power (pin 2)
                   └─ R11 0.01 R shunt (INA219 @0x42 senses across it)
                        └─ VIN "6-12V" ── U1 MP8759 buck "5V-5A" (≈5.1 V, R5 75k / R7 10k)
                              └─ M1 AO4407 ideal diode (Q1/Q2 PNP)
                                   └─ 5V / VDD5V ─┬─ 40-pin header 5V (powers RPi/Jetson)
                                                  ├─ H2 servo 5V, H7 LiDAR 5V
                                                  ├─ CP2102N U11/U3 VBUS/REGIN
                                                  └─ AMS1117-3.3 ── VDD3V3 / 3V3 (ESP32, TB6612 Vcc, encoders, SD, buffers)
                                                                     └─ RT9193-1.8 ── 1.8V (QMI8658C, AK09918C, BMP280, LSF0204 VCCA)
USB-C #1 VBUS (VDDUSB)  ── D1 MBR230LSFT1G ──┐
USB-C #2 VBUS (VDDUSB1) ── D2 MBR230LSFT1G ──┴─> VDD5V (USB alone can power the 5V/3V3 logic)
```

- The only current ratings printed are the "5V-5A" heading and the "6-12V" label on VIN. No fuse is drawn on this board.
- **INA219 measurement scope.** The shunt sits between `DC_IN` and `VIN`, and `VIN` only feeds the 5 V buck. So the INA219 bus voltage reads the battery (after the switch), but the **current it measures is only the 5 V buck input**. Motor (TB6612 VM) and bus-servo currents come from `DC_IN` upstream of the shunt and are **not** measured.
- USB VBUS is OR'd onto the same `VDD5V` net that feeds the host header. With only USB connected, the 40-pin header 5V is back-powered through a Schottky diode.

## I2C bus devices

Bus: ESP32 GPIO32 (SDA) / GPIO33 (SCL), 3.3 V. The 1.8 V sub-bus is behind the LSF0204.

| Device | Bus side | 7-bit address | Source |
|---|---|---|---|
| INA219 (U2) | 3.3 V | **0x42** | Printed "0x42"; A1 = GND, A0 = SDA |
| QMI8658C (U9) | 1.8 V | 0x6B | SA0 tied to GND on the schematic; 0x6B (SA0 low) is from the QMI8658 datasheet convention. **Unverified** |
| AK09918C (U8) | 1.8 V | 0x0C | Fixed address per datasheet (not printed) |
| BMP280 (U7) | 1.8 V | 0x77 | Printed "0xEE" / "1110111x" (8-bit form). Fitment **unverified** |
| External on P1 | 3.3 V | e.g. 0x3C | SSD1306 OLED used by firmware (`SCREEN_ADDRESS 0x3C`); not on this board |
| Host (RPi/Jetson) | 3.3 V | n/a | IIC_SDA/IIC_SCL are wired to the host header (RPi I2C1 pins), so the host shares this bus |

## Notes / uncertainties

- **Unverified:** physical connector families for H1, H3, H4, MOTOR-x, H5/H6, P1, P3 and H2. The schematic only says "Header N". PH2.0 is printed only for H7 (LiDAR). The RaspRover sibling board labels its motor ports "PH2.0 6P" and its servo ports "3PIN-2.5mm 5264-3A".
- **Unverified:** the 40-pin header mirror interpretation (see table). The schematic pin numbers are as drawn.
- **Unverified:** MP8759 output voltage. It is computed from the divider assuming a 0.6 V reference.
- **Unverified:** whether the BMP280 is populated. The current firmware does not use it.
- **Unverified:** the QMI8658C address (0x6B), derived from SA0 = GND.
- **Unverified:** the exact TVS1 part string.
- UART0 is shared by the host header (`P_TX`) and CP2102N U11 TXD. Both drive ESP32 RX: the host directly, U11 through R47 1 k. Avoid using both at once.
- LiDAR data path: LiDAR TX (H7-1) goes to `CP_RX`, then to CP2102N U3, then to USB-C #2. It also appears on P3-6. It is **not** routed to any ESP32 GPIO, and nothing drives the LiDAR's RX (H7-2 unconnected).
- The encoder clamp zeners D4-D7 are not fitted.
- The Chinese text on the sheet is limited to block labels and design notes. Only the translations given above were used.
