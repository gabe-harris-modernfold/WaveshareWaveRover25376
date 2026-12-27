# UNIHIKER K10 + DFR1216 Multi Function Expansion Board (owned)

Two owned DFRobot boards. The K10 is a self-contained ESP32-S3 computer with a screen, camera, microphones and speaker.
The DFR1216 is its battery, motor and servo expansion board. **Their role on the robot has not been decided yet**: see
[Possible roles](#possible-roles).

Sources:
- K10: [unihiker.com/wiki/K10](https://www.unihiker.com/wiki/K10/), [DFRobot DFR0992](https://www.dfrobot.com/product-2904.html), schematic V1.0 (2025-02-13).
- DFR1216: [DFRobot product-2974](https://www.dfrobot.com/product-2974.html), [wiki](https://wiki.dfrobot.com/dfr1216/), schematic V1.0 (2025-04-09).
- Library: [DFRobot_UnihikerExpansion](https://github.com/DFRobot/DFRobot_UnihikerExpansion) (Arduino, MicroPython and PinPong).

Local files:
- Schematics: `hardware/datasheets/UNIHIKER_K10_DFR0992_schematic.pdf` and `hardware/datasheets/DFR1216_UNIHIKER_expansion_schematic.pdf`.
- K10 user guide: `hardware/datasheets/UNIHIKER_K10_user_guide.pdf`.
- 3D models and drawings: `geometry/unihiker-k10/` (STEP and STL) and `geometry/dfr1216-expansion/` (dimension and layout PDFs).

## UNIHIKER K10 (DFR0992)

| Item | Value | Source |
|---|---|---|
| Module | ESP32-S3-WROOM-1 **N16R8**: dual-core LX7 at 240 MHz, 16 MB flash, 8 MB PSRAM, 512 KB SRAM | Spec page, schematic p1 |
| Wireless | Wi-Fi 802.11 b/g/n 2.4 GHz, Bluetooth 5 (LE) | Spec page |
| Display | 2.8" 240 × 320 colour LCD, ILI9341 driver (SPI). Backlight is switched by the I/O expander | Spec page, schematic p5 |
| Camera | GalaxyCore GC2145, 2 MP, 80° FOV, 8-bit DVP. Supply rails: BL8555-28 (2.8 V) and AP7343Q-18 (1.8 V) | Spec page, schematic p7 |
| Audio in | 2 × MEMS microphones (MSM381ACT001) into an ES7243E ADC (I²S, I²C control) | Schematic p6 |
| Audio out | NS4168 I²S class-D amplifier driving a 2 W speaker | Schematic p6 |
| Temperature/humidity | AHT20, I²C **0x38**. −40 to 85 °C ±0.3 °C; 0–100 %RH ±2 %RH | Spec page, schematic p10 |
| Ambient light | LTR-303ALS-01, I²C **0x29**, 0–64 k lux | Spec page, schematic p10 |
| Accelerometer | SC7A20H, I²C **0x19**, ±2/4/8/16 g. No gyroscope on the schematic, although the wiki mentions one ⚠️ | Spec page, schematic p10 |
| I/O expander | XL9535QF24, I²C **0x20**. Carries edge pins P2–P6 and P8–P15, buttons A/B, LCD backlight, camera reset and the user LED | Schematic p3 |
| Other I²C | ES7243E ADC at 0x15 ⚠️ ("0x15 ?" on the schematic); GC2145 camera (SCCB) shares the bus | Schematic p6, p7 |
| LEDs | 3 × WS2812 RGB LEDs and 1 user LED | Schematic p4 |
| Buttons | A, B, RST, BOOT | Schematic p4 |
| Storage | microSD (SPI) and a GT30L24A3W font chip on the same SPI bus | Schematic p9 |
| Power | USB-C 5 V; PH2.0-2P battery input, 3.0–6.0 V (1S LiPo or 3 × AA recommended); or via the edge connector | Spec page |
| Ports | 2 × PH2.0-3P GPIO (P0, P1), 1 × PH2.0-4P I²C (Gravity), edge connector (micro:bit layout) | Spec page, schematic p1 |
| Size | 51.6 × 83 × 11 mm | DFRobot |
| Software | Mind+, Arduino IDE (board "UNIHIKER K10" from `https://downloadcd.dfrobot.com.cn/UNIHIKER/package_unihiker_index.json`; enable *USB CDC on Boot*), MicroPython, PlatformIO | Wiki |
| On-device AI | Face detection, image recognition, cat/dog detection, QR codes, motion detection, and offline voice commands (EN or CN model, one at a time) | DFRobot |

A user review reports that some USB-C power banks make the K10 reboot. ⚠️

### Edge connector (micro:bit layout, J9)

| Pin(s) | Signal | Driven by |
|---|---|---|
| P0, P1 | GPIO, analog in | **ESP32-S3 directly**. These are the only fast pins: use them for UART, PWM or ADC |
| P19 / P20 | I²C SCL / SDA (shared with every onboard I²C device) | ESP32-S3 |
| P2, P3, P4, P5 (button A), P6, P8–P15 | Digital I/O | **XL9535 I²C expander**. Slow and digital only: no PWM, no ADC, no UART |
| 3V3, GND | Power | n/a |

P5 and P11 are buttons A and B. P7 and P16 appear on the edge connector but are not on the XL9535 net list, so their
source is unknown ⚠️.

**Practical consequence:** a K10 has only two fast spare pins (P0 and P1) plus I²C. A serial link to another board
uses P0 and P1.

## DFR1216 Multi Function Expansion Board (Power & Motion)

The K10 plugs into the edge-connector slot. The board's own MCU does the motor, servo, IR, ultrasonic and GPIO work,
and the K10 controls it over I²C.

| Item | Value | Source |
|---|---|---|
| Coprocessor | **Geehy APM32F103RBT6** (an STM32F103 equivalent) with an 8 MHz crystal and an SWD test-point header. Reached over the K10's I²C (P19/P20) at **0x33** | Schematic p4; library default `addr = 0x33` |
| Motor drivers | 4 × **YX-75V18** single H-bridges (M1–M4). Outputs on 2-pin terminal blocks with direction LEDs. Rail is +VM. The current rating is unknown, so expect small motors only ⚠️ | Schematic p3 |
| Motor/servo rail (+VM) | Bypass capacitors rated 6.3 V and a 5.6 V TVS diode, so roughly **5 V** ⚠️. This board cannot drive 12 V N20 motors at full speed | Schematic p3, p5 |
| Servos | 6 ports (S0–S5), powered from +VM (the battery path). The board generates the PWM in hardware | Schematic p2, p4 |
| Battery | 1 × 18650 (3.7 V) in a holder. 2.5 A PTC fuse and SS34 diode | Schematic p5 |
| Charger | TP4056, about 550 mA charge current, from USB-C 5 V through a 1 A PTC fuse | Schematic p5 |
| 5 V boost | TPS61023 (FB 0.595 V → 5.00 V), **1.5 A rated output**. Shared by servos, motors and the 5 V rail when running on battery | Schematic p5 |
| 3.3 V buck | TLV62569 (FB 0.6 V → 3.25 V), 1.5 A rated | Schematic p5 |
| Battery gauge | 4 level LEDs (VD1–VD4). VD4 switches at 3.87/3.80 V, VD3 at 3.70/3.64 V, VD2 at 3.55/3.50 V, VD1 at 3.40/3.10 V (rising/falling). Readable as `getBattery()` | Schematic p5, library |
| I/O | 6 full-function GPIO C0–C5 (digital, ADC, DHT11/22, DS18B20, handled by the coprocessor). 9 edge pins passed through (P0, P1, P2, P3, P8, P12, P13, P14, P15). 3 × I²C at 3.3 V and 1 × I²C at 5 V (switched through BCM857BS/AO3401, for HUSKYLENS-type devices). 1 × ultrasonic (5 V Trig/Echo). HY2.0-4P output to power a UNIHIKER M10 | Schematic p2; wiki |
| On-board peripherals | 2 × WS2812, IR transmitter (NPN-driven LED), IR receiver (H638T), power switch, ESD protection (0402ESDA-05N) on every pin | Schematic p2, p6 |
| Size / weight | 88 × 65 mm PCB, 4 layers, 1.6 mm. 200 g. Acrylic base plate included | Dimension PDF, wiki |
| Mounting | 4 × M3 holes on an **80 × 48 mm** rectangle (10 × 6 LEGO Technic 8 mm pitch) | Dimension PDF |
| Price | $14.90 (K10-only version). The K10 + M10 version is DFR1220, product-2978, $16.50 | DFRobot |

### Register map (coprocessor at 0x33, from `DFRobot_UnihikerExpansion.h`)

| Register | Function |
|---|---|
| 0x00 / 0x02 | Motor 1–2 / 3–4 PWM period |
| 0x04–0x12 | Motor 1–4 forward/reverse duty (high bytes at 0x04, 0x06 … 0x12) |
| 0x14 / 0x16 | Servo 0–1 / 2–5 period |
| 0x18–0x22 | Servo 0–5 duty |
| 0x24 / 0x88 | IR send / IR receive |
| 0x29 | SR04 ultrasonic state (0x01 = collect, 0x02 = complete) |
| 0x2C / 0x39 / 0x3F | C0–C5 mode / write / read |
| 0x45 / 0x57 / 0x75 | C0 ADC / DHT / DS18B20 data |
| 0x87 | Battery level |
| 0x90 | WS2812 |
| 0xA0 | Reset sensors |

Arduino API: `DFRobot_UnihikerExpansion_I2C e(&Wire);`, then `setMotorPeriod(eMotor1_2, 255)`,
`setMotorDuty(eMotor1_A, 200)`, `setServoAngle(eServo1, 90)`, `setServo360(eServo0, eForward, 50)`,
`setMode(eC0, eReadGpio)`, `getBattery()`, `sendIR()` / `getIRData()`.

## Fit with the WAVE ROVER

- **Not a drivetrain replacement.** The DFR1216 motor rail is about 5 V with a 1.5 A boost and an unknown driver rating.
  The rover's 12 V N20 motors stay on the General Driver's TB6612FNG.
- **Separate I²C world.** The K10's bus (P19/P20) holds 0x19, 0x20, 0x29, 0x38, 0x15 and 0x33 when on the DFR1216. Never
  connect it to the ESP32 bus (32/33) or the host's header pins 3/5. Link to the robot over Wi-Fi, ESP-NOW or a UART on P0/P1, with
  a shared GND.
- **Address note:** the DFR1216 sits at 0x33, the same address as SEN0628 with A0 = A1 = 1. That only matters if both
  ever share one bus. On the rover the SEN0628 is at 0x30 on the ESP32's bus.
- **Architecture:** the K10's vision and voice models are small, on-device models. Under the
  [thin-robot / server rule](../../project/architecture.md), treat their output as cheap sensor events (face seen, voice
  command). Heavy perception stays on the server.

## Possible roles

**Undecided.** Ranked by fit:

| # | Role | How | Why |
|---|---|---|---|
| 1 | **Handheld ESP-NOW remote and e-stop** | K10 on the DFR1216 with its 18650 battery. Buttons A/B and the screen for control, tilt-to-drive from the accelerometer, ESP-NOW `T:300`–`T:305` straight to the General Driver | Fills item 7 of the [controller spare-capacity list](../controller/README.md#11-spare-capacity-and-upgrade-paths): an e-stop that works with Wi-Fi or the server down. Self-powered, with a status display |
| 2 | **Robot "face" / HMI** | K10 mounted on the rover's plate, powered from 5 V (USB-C from the host header 5 V rail), talking to the server over Wi-Fi/MQTT or to the Zero over a P0/P1 UART | Status screen, voice commands, speaker for alerts, a second camera with cheap on-device face/QR detection |
| 3 | **Bench test rig** | DFR1216 driving spare N20s or servos at low voltage | Motor and encoder experiments away from the rover |

Avoid mounting the DFR1216 on the rover as a power source. Its single 18650 and 1.5 A boost are unrelated to the 3S pack
and would add a second, unmonitored battery.

## Open questions

- YX-75V18 current rating, and the exact +VM source (boost output or battery) ⚠️
- Whether the K10 has a gyroscope (the wiki says yes, the schematic shows only the SC7A20H) ⚠️
- ES7243E I²C address (the schematic says "0x15 ?") ⚠️
- K10 current draw with the screen and camera on ⚠️
