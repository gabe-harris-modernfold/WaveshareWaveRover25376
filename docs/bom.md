# Bill of materials

This is the full breakdown of the stock WAVE ROVER, every connector and cable, what you must buy separately,
and upgrade options. Sources: product page, wiki, General Driver and UPS 3S wikis, firmware source, the schematics
(`hardware/schematics/*.md`), and the [community field review](references/community-field-review.md).

**Legend:** ✅ confirmed · ⚠️ inferred or unverified, check on your unit · ❓ unknown.

## 1. Stock assemblies (in the box)

| # | Assembly | Qty | Part / spec | Notes | Status |
|---|---|---|---|---|---|
| 1 | Chassis body | 1 | 2 mm 5052 aluminium, 194 × 168 × 100 mm, ground clearance 33.7 mm | Drawings in `geometry/chassis/` | ✅ |
| 2 | Top window | 1 | Tinted acrylic, 2 mm, flush in the deck opening over the driver board; 6 countersunk M2.5 holes and the 40-pin header slot. Outline in `cad/wave_rover_cad/outlines.py` | Reported breakable | ✅ size (STL); ⚠️ fragile |
| 3 | Expansion mounting plate (EP) | 1 | Aluminium plate with Pi / Jetson / LiDAR / pan-tilt holes | `geometry/mounting-plate/` | ✅ |
| 4 | Gear motors | 4 | GF12-N20 12 V "200 rpm" (66 rpm in spec table), no encoder, N20 frame 12 × 10 mm, 34 mm long, Ø3 mm D-shaft × 10 | Stall 0.45 A / 0.7 kg·cm. No Waveshare product page | ✅ |
| 5 | Wheels | 4 | 80.0 mm × 43.3 mm (measured; PP 42.5), rim Ø51.17, nylon hub, soft hollow rubber tyre, 46 g | Mounted on a brass **12 mm hex** coupler (1/10 RC standard, measured) grub-screwed to the D-shaft, held by a cap screw into the coupler's end. Not press-fit (verified 2026-12-18, see [robot-spec](ai-context/robot-spec.md#mechanical)). Any rim with a matching hex socket fits | ✅ |
| 6 | Suspension | 4 | Shock-absorbing motor mounts (type unpublished) | n/a | ❓ |
| 7 | Driver board | 1 | Waveshare **General Driver for Robots**, ESP32-WROOM-32UE, 65 × 65 mm | See [controller](subsystems/controller/README.md) | ✅ |
| 8 | WiFi antenna | 1 | External antenna on IPEX1 (U.FL) | -32UE module has no PCB antenna | ✅ |
| 9 | OLED | 1 | 0.91" SSD1306 128 × 32, I²C 0x3C | On the I²C expansion header | ✅ |
| 10 | UPS power board | 1 | Waveshare **UPS Module 3S**, 60 × 93 mm, 3 × 18650 holders | See [power](subsystems/power/README.md) | ✅ |
| 11 | Insulating board | 1 | Acrylic sheet under the UPS module | Vendor: must be installed | ✅ |
| 12 | Charger | 1 | 12.6 V 2 A, DC5521 plug, EU/UK/US option | Use only this charger | ✅ |
| 13 | Standoffs and screws | set | Copper standoffs, M2.5 / M3 screws (quantities unpublished) | Pi 4B standoffs reported missing | ⚠️ |
| 14 | Internal harnesses | set | See section 3 | n/a | ✅ |

## 2. Key ICs (by board)

### General Driver for Robots

| Ref | Part | Function | Key values |
|---|---|---|---|
| MCU | ESP32-WROOM-32UE | WiFi / BT / ESP-NOW controller | 240 MHz dual-core, 4 MB flash, IPEX antenna |
| Motor | Toshiba TB6612FNG | Dual H-bridge (A = left, B = right) | VM ≤ 15 V; 1.2 A avg / 3.2 A peak per channel |
| IMU | QMI8658C | 6-axis accelerometer + gyro | I²C via LSF0204 level shifter (1.8 V domain) |
| Mag | AK09918C | 3-axis magnetometer | 1.8 V domain |
| Baro | BMP280 | Pressure (footprint on schematic) | 0x77; **not fitted on this unit** (bus scan 2026-12-19) |
| Level shift | LSF0204 | 3.3 V ↔ 1.8 V I²C | n/a |
| LDO | RT9193-1.8 | 1.8 V for the IMU domain | n/a |
| USB-UART ×2 | CP2102N | ESP32 UART0 and LiDAR (RX-only) passthrough | (ROS Driver board uses CH343P) |
| Buck | MP8759 | 5 V 5 A host supply (40-pin) | Input 6–12 V |
| Reverse protection | AO4407 P-MOSFET | Input reverse polarity / load switch | n/a |
| TVS | LTVS16H5.0 | 5 V rail transient protection | n/a |
| Power monitor | INA219 | Pack voltage; current of the 5 V-buck branch only | 0x42, 0.01 Ω shunt |
| Servo bus | SN74LVC1G126 + SN74LVC1G125 + PNP TX-enable | ST3215 half-duplex TTL bus | UART1 1 Mbaud |
| USB back-feed | MBR230 ×2 | USB VBUS → 5 V rail | n/a |

### UPS Module 3S

| Part | Function | Notes |
|---|---|---|
| SY8286 | 5 V 5 A synchronous buck | CR (owner teardown) |
| S-8254AA | 3S Li-ion protection IC | CR |
| INA219 | Battery monitor, **0x41**, bidirectional; shunt 0.01 or 0.1 Ω ⚠️ ([sources disagree](subsystems/power/README.md#ups-monitor-shunt-001-or-01-ω)) | SCH ✅ |
| (no charger IC) | Input → 3 A PTC → SMAJ13A TVS → ideal diode → battery | The 12.6 V adapter is the CC/CV charger ✅ |
| HY2213-BB3A ×3 + SI2302 ×3 | Per-cell balancing (62 Ω bleed) | SCH |
| AO4407A ×2 | Back-to-back protection FETs | SCH |
| NDC7002N | I²C level shifter (3.3 / 5 V jumper) | SCH |
| RT9193 | 3.3 V LDO | SCH |

(Full chip list with datasheets: [hardware/chips.md](../hardware/chips.md). Designator-level lists: `hardware/schematics/*.md`.)

## 3. Connectors and cables (complete)

### Driver board (General Driver for Robots)

| Connector | Type / pitch | Pins | Function | Mates with |
|---|---|---|---|---|
| Power in | **JST XH2.54** male, 2P | 2 | DC 7–13 V in, feeds motors, servo bus, 5 V buck | XH2.54 2P cable from UPS 12.6 V output |
| Motor A (no encoder) | **JST PH2.0** 2P | 2 | Left motor pair, M+ / M− | N20 motor lead with PH2.0 2P housing |
| Motor B (no encoder) | **JST PH2.0** 2P | 2 | Right motor pair | Same |
| Motor A (encoder) | **JST PH2.0** 6P | 6 | M+, M−, Vcc, GND, Enc A (GPIO 34), Enc B (GPIO 35) | Encoder motor (DCGM-N20-EN). Unused on stock WAVE ROVER ⚠️ (may carry the 2nd motor of each pair) |
| Motor B (encoder) | **JST PH2.0** 6P | 6 | Same, encoder GPIO 27 / 16 | Same |
| ST3215 servo bus | 3-pin bus-servo connector (Waveshare / Feetech style, **5264-3P 2.5 mm** ⚠️) | 3 | V+ (battery), GND, half-duplex data | ST3215 daisy chain, pan-tilt, RoArm-M2 |
| PWM servo | 3-pin 2.54 mm header | 3 | Signal GPIO 4, 5 V, GND | Small servos only (WP90; not MG996R). On this unit IO4 is on the 1 × 6 signal housing and 5 V / GND on the 1 × 3 power housing (GND, 5 V, 3V3), both female Dupont (owner, 2026-12-19; 1 × 6 order ⚠️, [controller](subsystems/controller/README.md#dupont-breakouts-on-this-unit-owner-2026-12-19)) |
| I²C expansion | 4-pin (**PH2.0 4P** ⚠️) | 4 | 3V3, GND, SDA 32, SCL 33 | OLED cable |
| LiDAR | **JST PH2.0** 4P (printed on schematic) | 4 | 5 V, GND, LiDAR TX → CP2102N; RX unconnected | Stock: LD19 / D500 via **PH2.0 4P ↔ ZH1.5 4P** cable (ships with the LD19, **not** with the D500 kit). **This unit: H7 is on a female Dupont housing** (owner, 2026-12-19), so the LiDAR needs a **ZH1.5 4P ↔ male Dupont** cable instead |
| USB (ESP32) | **USB Type-C** | n/a | CP2102 to ESP32 UART0: flash and JSON | The USB-C nearest the TF slot (verified 2026-12-17). Reaching it requires removing the top panel |
| USB (LiDAR) | **USB Type-C** | n/a | CP2102 LiDAR passthrough to host | n/a |
| Antenna | **IPEX1 / U.FL** | 1 | 2.4 GHz WiFi / BT | External dipole / FPC |
| Host header | **2 × 20 2.54 mm** female (Raspberry Pi pinout) | 40 | 5 V out, GND, ESP32 UART0 TX/RX (Pi pins 10/8), I²C | Pi mounts upside down; Jetson via adapter |
| Header 2 | 2 × 20 2.54 mm (second footprint) | 40 | Alt host (Horizon Sunrise X3 Pi) / breakout | n/a |
| Expansion header P3 | 7-pin | 7 | GPIO5, GPIO16, GPIO27, LiDAR TX, power | Jumpers / custom IO (on the General Driver, IO4/IO5 are raw GPIO; the 12 V MOSFET switch outputs exist only on the ROS Driver board). **This unit:** broken out with the H2 pins onto a 1 × 6 signal housing (IO4, IO5, IO16, IO27, LiDAR TX, U0RX by elimination ⚠️, order not recorded) + a 1 × 3 power housing (GND, 5 V, 3V3), both female Dupont (owner, 2026-12-19) |
| microSD | Push-push TF slot | n/a | FAT32, HSPI | microSD card (not included) |
| Buttons | Tactile | n/a | RESET (EN), DOWNLOAD (GPIO 0) | n/a |
| Power switch | Slide | n/a | External power on/off | n/a |

### UPS Module 3S

| Connector | Type | Function | Mates with |
|---|---|---|---|
| Charge in | **DC5521** female (5.5 × 2.1 mm) | 12.6 V 2 A charging | Supplied charger |
| Battery out | **JST XH2.54** male 2P | Battery voltage (9–12.6 V) out | Driver board power in (XH2.54 2P ↔ XH2.54 2P cable) |
| 5 V out | **USB Type-C** (source) | 5 V up to 5 A | Peripherals (Jetson overload reported). The Orange Pi Zero 2W uses the driver board's header 5 V instead |
| Pin header | 4 × 2, 2.54 mm | 5 V, 3V3, GND, SDA, SCL (NDC7002N level-shifted, 3.3 / 5 V jumper) | Planned: ESP32 I²C bus, or the Zero's add-on bus (pins 27/28) → UPS INA219 @ 0x41 |
| Cells | 3 × 18650 holders | 3S pack | Flat-top unprotected cells, ~65 mm |
| Switch | Push / slide button | Output on/off | n/a |
| BOOT | Button | Wakes the protection IC on first insert | n/a |

### Harness summary (in the box)

| Cable | End A | End B | Qty |
|---|---|---|---|
| Battery-to-driver power | XH2.54 2P | XH2.54 2P | 1 |
| Motor leads | N20 solder tabs | PH2.0 2P (or 6P) | 4 |
| *(owned, wired 2026-12-19)* SEN0628 ToF, JD RGB Eyes, AS7341, OLED → driver P1 I²C header | PH2.0 4P (ToF), JST-PH 4P (eyes), 2.54 mm 4-pin (AS7341), OLED lead | Owner's Dupont I²C splitter on P1 (3V3, GND, SDA 32, SCL 33): passive "I2C Expansion Board", 21.21 × 40 mm, 10 × GND VCC SCL SDA rows + right-angle input, 4 × Ø3 holes; CAD `cad/i2c_hub.py` | 1 |
| *(owned, wired 2026-12-19)* AMG8833 → driver P1 I²C header | 2.54 mm pin header (AMG8833 6-pin: VIN, GND, **SCL, SDA**, INT, AD0; mind the SCL-first order) | Dupont to the P1 splitter (3V3, GND, SCL 33, SDA 32); AD0 → 3.3 V for 0x69. Was: Pi bus 3, with a small 4-way I²C splitter or a perfboard bus for the 3 add-ons | 1 set |
| *(available)* SEN0609 radar → Zero header | 2.54 mm header | Dupont female: VIN→pin 1 (3V3), GND→pin 14, OUT→pin 11 (PH2). RX/TX only for PC config | 1 |
| *(wired 2026-12-19)* SEN0610 radar → driver P1 I²C header | PH2.0 4P Gravity | Dupont to the P1 splitter (3V3, GND, SDA 32, SCL 33) | 1 |
| *(upgrade)* encoder motor cable | ZH1.5 6P (motor) | PH2.0 6P (driver) | 2–4 |
| *(upgrade, Pololu alternative)* encoder motor cable | JST SH 6P (Pololu back connector) | PH2.0 6P (driver H3/H4), **re-pinned, not 1:1** ([motors.md](subsystems/drivetrain/motors.md#alternative-pololu-1501-micro-metal-gearmotor-hpcb-12v)) | 2 |
| OLED cable | PH2.0 4P ⚠️ | OLED header | 1 |
| Antenna pigtail | IPEX1 | Antenna | 1 |

## 4. You must buy separately

| Item | Spec | Recommended |
|---|---|---|
| 18650 cells | 3 ×, flat-top, unprotected, high-drain, ~65 mm long, matched, genuine (nothing labelled above ~3600 mAh) | **Samsung 30Q** preferred (more capacity; the rover never needs more than about 5 A), Molicel P28A, Panasonic NCR18650GA. See [choosing cells](subsystems/power/README.md#choosing-cells-samsung-30q-vs-molicel-p28a) and [where to buy](subsystems/power/README.md#where-to-buy-cells) (buy 4, use the best-matched 3) |
| microSD | FAT32, ≥ 8 GB | Any A1 card |
| Host computer | **Orange Pi Zero 2W** (project decision 2026-12-26, thin node; on order, RAM variant and price ⚠️ record) | + **2 × 20 male header to solder** (supplied loose), 2 standoffs (measure; its holes are Ø3.0), 16–32 GB A1 microSD, **USB-C male → USB-A female OTG adapter + USB-A → USB-C data cable** (LiDAR), its external antenna |
| Offload server | TBD (any x86/ARM machine on the LAN; GPU if running vision/ML) | Runs ROS 2 Jazzy, SLAM, Nav2, perception. See [architecture](project/architecture.md) |
| LiDAR (planned) | **D500 kit (LDROBOT STL-19P)**, Amazon "Dxtvate" B0FZ8TZHV2; LD19-compatible, 230400 baud. Add a **PH2.0-4P ↔ ZH1.5-4P cable** (~150 mm, straight through: not in the kit), 3 × M2 × 6 screws + 3 M2 heat-set inserts. **Payload stack (sealed hood):** 4 × M3 × 10 socket screws into the roof's corner holes (replace the vendor deck screws ⚠️ length), ≈ 0.5 m of 6 × 3 mm closed-cell foam tape (gasket), 4 × M3 heat-set inserts + 4 × M3 × 6 screws (holder on the carrier), 4 × M3 × 8 + nuts (carrier to plate), 4 × M2.5 × 10 (LiDAR mount legs into the plate's standoffs, replacing the plate's own top screws ⚠️ length), and the printed parts: carrier, LiDAR mount and the two hood pieces (`cad/lidar.py --config cad/config/payload_stack.yaml`) | [d500-lidar](subsystems/sensors/d500-lidar.md) |
| Camera (optional) | USB, with its own MJPEG or H.264 output (IMX335 5 MP); the Orange Pi has no CSI | n/a |
| USB-C data cable | For flashing / USB serial | Short USB-A ↔ USB-C ×2 for host → ESP32 and host → LiDAR |

## 4a. Owned add-ons (this unit)

| Item | SKU | Qty | Price | Connector / cable | Mounted? | Notes |
|---|---|---|---|---|---|---|
| DFRobot Gravity 8×8 Matrix 3D ToF sensor (VL53L7CX + RP2040), 42 × 27.5 mm, 6 × M3 holes | SEN0628 | 1 | $22 | **PH2.0-4P Gravity** (SDA/TX, SCL/RX, GND, VCC) cable in the box; Dupont adapter to the splitter | No | Front safety sensor on the **ESP32 I²C bus** (P1 header, 0x30), wired 2026-12-19; needs custom firmware. See [sensors](subsystems/sensors/README.md#dfrobot-sen0628-88-matrix-tof-owned) |
| DFRobot 2-way 18650 battery holder with 5 V / 3.3 V outputs, micro-USB and USB-C charging | DFR0969 | 1 | ⚠️ record (list $9.90) | 2 × 18650 spring holder (**cells not included**); outputs: 1 × USB, 5 × 5 V ports, 5 × 3.3 V ports; HOLD/NORMAL DIP switch, button, 4 level LEDs. **103.5 × 48 mm, 4 holes on 95.5 × 33 mm** (drawing); height unpublished ⚠️ | No | Planned: independent 5 V supply for the host (Orange Pi Zero 2W) and sensors. **Isolate the host's header 5 V pins 2/4 first.** See [power](subsystems/power/README.md#dfrobot-dfr0969-2-way-18650-holder-with-5-v-and-33-v-outputs-owned-not-yet-mounted) and upgrade #18 |
| AMG8833 Grid-EYE 8×8 thermal IR breakout (**Teyleten Robot**, GY-AMG8833-style, Amazon; 18 × 17.5 mm measured, 2 × Ø 3 mm holes) | n/a | 1 | ⚠️ record | **6-pin 2.54 mm header: VIN, GND, SCL, SDA, INT, AD0** (from listing photo) → Dupont to the driver's P1 splitter: VIN→3V3, GND, SCL→SCL 33, SDA→SDA 32, AD0→3V3 (0x69), INT optional | No | **ESP32 I²C bus via P1, 0x69** (wired 2026-12-19, answers in the bus scan; earlier plan was Zero bus 3). See [sensors](subsystems/sensors/README.md#amg8833-grid-eye-88-thermal-ir-owned) |
| AS7341 11-channel spectral breakout (generic, Amazon; 15 × 20 mm measured, Ø 3 mm hole, 2 white LEDs, 3.3–5 V) | n/a | 1 | ⚠️ record | **4-pin 2.54 mm: SDA, SCL, VCC, GND** + **2-pin: GPIO, INT** (from listing) → Dupont to Pi: VCC→pin 1 (3V3), GND→9, SCL→29, SDA→7; GPIO/INT optional | No | **ESP32 I²C bus via P1, 0x39** (wired 2026-12-19, answers in the bus scan; earlier plan was Zero bus 3). See [sensors](subsystems/sensors/README.md#as7341-11-channel-spectral-sensor-owned) |
| DFRobot C4001 24 GHz mmWave presence radar, 25 m | SEN0609 | 1 | $13.90 | **5-pin 2.54 mm header (VIN, GND, RX, TX, OUT)**, header strip supplied | No | Presence bit via OUT → Zero pin 11 (PH2); UART config from a PC. See [sensors](subsystems/sensors/README.md#dfrobot-c4001-24-ghz-mmwave-radars-sen0609--sen0610-available) |
| DFRobot Gravity C4001 24 GHz mmWave presence radar, 12 m | SEN0610 | 1 | $12.90 | **PH2.0-4P Gravity (+, −, C/R, D/T)**, Gravity cable supplied | No | **ESP32 I²C bus via P1, 0x2A** (wired 2026-12-19, answers in the bus scan; earlier plan was Zero bus 3) |
| DFRobot Fermion C4002 24 GHz FMCW mmWave presence sensor (motion and static), 22 × 26 mm. Motion to 11 m, micro-motion or stationary to 10 m; 120° × 120° detection angle (product page; a DFRobot selection guide says 100° × 100° ⚠️); light sensing 0–50 lux; −20 to 85 °C | SEN0691 | 1 | list $8.90 | **5-pin header (VIN, GND, RX, TX, OUT)**, header strip supplied, no cable. VIN 3.6–5.5 V. **UART only, no I²C**: it cannot go on the P1 splitter or any I²C bus (unlike the SEN0610). UART at 115200 baud (DFRobot's Arduino example) carries data and settings; OUT is a configurable level output | No | Added 2026-12-20. Role not decided. Two ways to connect it: (1) OUT only, to a Zero GPIO for a presence bit, like the SEN0609 (set it up once over UART from a PC); (2) full UART data (distance and energy) through the Orange Pi's UART5 (pins 11/13) ⚠️ or a USB-serial adapter, or a spare ESP32 UART with a firmware change. The Zero's header UART is taken by the ESP32 link. **Supply is 3.6 V minimum, so the Zero's 3V3 pin is out of spec: use 5 V.** Check OUT and TX levels before wiring to a 3.3 V pin ⚠️. Current draw is unpublished ⚠️. No dimension drawing either: from DFRobot's to-scale render, 2 × Ø2.0 holes (M2 ⚠️) 18.0 apart at the header edge, 2.0 in from the edges, and the header at 2.54 mm pitch. CAD: `cad/c4002.py` ([cad README](../cad/README.md)). ESPHome YAML and the `DFRobot_C4002` Arduino library (serial only) are available. Specs: [DFRobot wiki](https://wiki.dfrobot.com/SKU_SEN0691_C4002_mmWave_Motion_and_Static_Presence_Module), [product page](https://www.dfrobot.com/product-3081.html), [Arduino example](https://wiki.dfrobot.com/sen0691/docs/23398) |
| **DFRobot HUSKYLENS 2** AI vision sensor (K230 6 TOPS, GC2093 2 MP, 2.4" touch screen), 70 × 58 × 19 mm, 90 g | SEN0638 | 1 | $89.90 | **PH2.0-4P Gravity (+, −, SCL/RX, SDA/TX)**; USB-C power (adapter board); Gravity-4P 30 cm + dual PH2.0-4P 20 cm cables in the box. Zero side needs PH2.0-4P → Dupont (GND, SCL→pin 28, SDA→pin 27) | No (**part of the robot**) | Zero add-on I²C bus, 0x50. **Power from 5 V** (1.5–3 W). Check SDA/SCL level first. Optional TEL0191 Wi-Fi module ($7.90) for RTSP. See [sensors](subsystems/sensors/README.md#dfrobot-huskylens-2-ai-vision-sensor-owned-part-of-the-robot) and the [capability reference](subsystems/sensors/huskylens2.md) |
| DFRobot UNIHIKER K10 (ESP32-S3 N16R8, 2.8" LCD, GC2145 camera, 2 mics, speaker, AHT20/LTR-303/SC7A20H) | DFR0992 | 1 | ⚠️ record | USB-C 5 V; PH2.0-2P battery (3.0–6.0 V); PH2.0-3P GPIO ×2 (P0, P1); PH2.0-4P Gravity I²C; micro:bit-style edge connector | No | Role undecided (handheld ESP-NOW e-stop recommended). Own I²C bus; never join the rover's buses. See [K10](subsystems/payloads/unihiker-k10.md) |
| TB6612FNG dual H-bridge motor driver module (generic red "TB6612FNG Breakout", SparkFun-style clone; ordered 2026-12-16, seller/listing not recorded) | n/a | 3 | ⚠️ record | **20 × 20 mm**, 2 × 8 holes, 2.54 mm, rows 1.8 mm from the edges, tallest part 3.45 mm above the PCB, 1.6 mm PCB (owner calipers 2026-12-21), **no header fitted** (owner photos 2026-12-21): **J2 VM, VCC, GND, AO1, AO2, BO2, BO1, GND; J1 PWMA, AIN2, AIN1, STBY, BIN1, BIN2, PWMB, GND**. No STBY pull-up, no input pull-downs, no VM reverse-polarity FET; VM cap is a 47 µF 16 V tantalum ⚠️ (marking `476C`). See [rear-h-bridge](subsystems/drivetrain/rear-h-bridge.md#part-on-hand-3--generic-tb6612fng-modules-ordered-2026-12-16) | No | Candidate for the [rear H-bridge](subsystems/drivetrain/rear-h-bridge.md). **Owner checked the listing: VM max 15 V** (covers the 12.6 V pack; the Adafruit page says 13.5 V). One for the rear motors, two spare |
| INA219 current-sensor breakout (generic **CJMCU**, Adafruit 904 layout; added 2026-12-16, seller/listing not recorded) | n/a | 5 | ⚠️ record | **25 × 22 mm**, 4 × Ø2.6 corner holes 1 mm from the edges, tallest part 3.2 mm above the PCB, 1.6 mm PCB (owner calipers 2026-12-21). 6 × 2.54 mm header along the 25 mm side, not fitted (owner photos 2026-12-21): **Vcc, Gnd, Scl, Sda, Vin−, Vin+**; unfitted 2-hole screw-terminal footprint for Vin−/Vin+; `R100` 0.1 Ω shunt; two 10 kΩ I²C pull-ups (keep unless the bus measures under about 1.5 kΩ, see current-sensing); A0/A1 solder pads to Vcc | No | Per-motor current sensing: 4 in the motor leads, 1 spare. **Owner confirmed the listing gives a 0–26 V measuring range** (matches the TI datasheet; the chip's own supply is 3–5.5 V, power it from 3.3 V). Set a different address on each ([address table](subsystems/drivetrain/current-sensing.md#addresses)). See [current-sensing](subsystems/drivetrain/current-sensing.md) |
| INA219 current-sensor breakout (**Adafruit**, found 2026-12-16; product 904 per memory, not checked ⚠️) | n/a | 1 | ⚠️ record | I²C (VCC, GND, SDA, SCL) plus a screw terminal for the shunt (VIN+, VIN−); A0/A1 solder pads. Same chip and 0.1 Ω shunt as the generic boards. Details from memory, so confirm on the board ⚠️ | No | **Known-good reference:** bring up the INA219 code and wiring on this one first, then compare the generic boards against it. Brings the INA219 total to 6 (4 for the motors, 2 spare). Same address pads as the others, so it adds no new address options. Use the shunt/current register only on the Zero's add-on bus. See [current-sensing](subsystems/drivetrain/current-sensing.md) |
| InvenSense MPU-9150 9-axis IMU (MPU-6050 accel and gyro + AK8975 magnetometer; owned, breakout/seller not recorded) | n/a | ⚠️ record | ⚠️ record | I²C (VCC, GND, SDA, SCL, AD0) on most breakouts ⚠️ confirm on yours; chip VDD 2.4–3.6 V, so check whether the breakout has a regulator before using 5 V | No | Spare second IMU, role not decided. Address **0x68** with AD0 low (0x69 is the AMG8833 on the ESP32 bus). Its magnetometer shows up at **0x0C** in pass-through mode, which clashes with the AK09918C on the ESP32 bus: use the Zero's add-on bus (pins 27/28) instead. Mount it away from the motors and 12 V wiring. Part is discontinued ⚠️ (from memory). The board's own IMU yaw problem is firmware, not hardware (see [sensors](subsystems/sensors/README.md)) |
| DFRobot Multi Function Expansion Board for K10 (APM32F103 coprocessor at I²C 0x33, 4 × DC motor, 6 × servo, 18650 + TP4056) | DFR1216 | 1 | $14.90 | K10 edge-connector slot; USB-C 5 V charge; 4 × 2-pin motor terminal blocks; 6 × 3-pin servo; 6 × 3-pin GPIO C0–C5; 3 × I²C 3.3 V + 1 × I²C 5 V (PH2.0-4P); ultrasonic Trig/Echo; HY2.0-4P out | No | About 5 V motor/servo rail with a 1.5 A boost: not for the rover's 12 V drivetrain. 4 × M3 on 80 × 48 mm. See [K10](subsystems/payloads/unihiker-k10.md) |
| DFRobot Gravity: Text to Speech Voice Synthesizer Module (English and Chinese, built-in Ø23 mm speaker), **32 × 37 × 1.6 mm PCB, 4 × Ø3.1 holes on 25 × 30 mm** (DFRobot dimension drawing; the product page's 42 × 32 is wrong). Owner calls it v2.2 ⚠️; DFRobot's wiki documents only V2.0 and a legacy V1.0, and the drawing itself is labelled V1.0 | DFR0760 | 1 | ⚠️ record | **Gravity 6-pin: D/T (SDA/TX), C/R (SCL/RX), GND, VCC, AOP, AON** (AOP/AON = audio out +/−). An on-board switch picks I²C or UART. 3.3–5 V, up to 160 mA (some resellers say < 50 mA). **I²C 0x40**; whether it can be changed is not documented ⚠️. UART baud rate and speaker rating are not on the wiki ⚠️. Socket: 4-pin 2.0 mm side-entry at the short edge. Model: `cad/speech_synth.py` ([drawing](https://dfimg.dfrobot.com/wiki/18673/DFR0760_gravity-speech-synthesis-module_dimension_V2.0.pdf)) | No | **On the ESP32 I²C bus (P1), I²C mode, 0x40** (owner 2026-12-21; answered four identical `T:145` full scans the same day). Mounted on the hood front piece's right side wall, over the I²C board's input plug, speaker out through a grille, socket to the rear (owner 2026-12-21; [hood README](../cad/print/hood/README.md)). Project firmware drives it: `{"T":159,"say":"…"}` ([command](subsystems/communication/json-command-set.md)). It took the address the [motor card](subsystems/drivetrain/motor-card.md) had for its `FL` INA219, which moves to 0x48 (A1 wired to SDA). Up to 160 mA ⚠️ from P1's 3.3 V, the AMS1117 that also feeds the ESP32 ([supply note](subsystems/controller/README.md#p1-expansion-header-what-is-plugged-in-owner-2026-12-19)). Specs: [DFRobot wiki](https://wiki.dfrobot.com/Gravity_Speech_Synthesis_Module_V2_SKU_DFR0760), [product page](https://www.dfrobot.com/product-2234.html) |

## 5. Upgrade suggestions

Ranked by impact for ROS / autonomy use.

| Priority | Upgrade | Why | Parts / notes |
|---|---|---|---|
| 1 | **Wheel encoders** | No odometry is the #1 community complaint | Waveshare **DCGM-N20-12V-EN-200RPM** (SKU 26377, $6.99): 1:150, 1050 PPR, stall ≥ 1.2 kg·cm, **ZH1.5-6P** connector, so you need a **ZH1.5-6P ↔ PH2.0-6P** cable for the driver's encoder ports. Only 2 encoder inputs. Firmware: PID mode or linorobot2. **Alternative:** Pololu 150:1 HPCB 12V with 12 CPR encoder (see #2). See [motors.md](subsystems/drivetrain/motors.md) |
| 2 | **Higher-torque motors** | Stall torque (0.7 kg·cm) limits turning under payload | **Pololu 150:1 Micro Metal Gearmotor HPCB 12V**, same N20 frame: 220 rpm, **1.8 kg·cm stall**, 150.58:1, Ø3 × 9 mm D-shaft. Buy 2 × with the 12 CPR back-connector encoder (≈ 1807 counts/wheel rev, JST SH 6P, needs a re-pinned PH2.0-6P cable) + 2 × plain, same ratio. Roughly $100+ for four ⚠️; encoder runs at 2.7–18 V, so the driver's 3V3 is fine ([Pololu #5217](https://www.pololu.com/product/5217)); stall current unconfirmed ⚠️. Keep TB6612 stall current ≤ 1.2 A avg per channel (2 motors). See [motors.md](subsystems/drivetrain/motors.md#alternative-pololu-1501-micro-metal-gearmotor-hpcb-12v) |
| 3 | **Separate host power** | UPS 5 V rail latches off with Jetson | Feed the host from the BAT rail through a dedicated buck: Pololu D36V50F5 (5 V 5.5 A) or a Jetson 9–20 V input directly |
| 4 | **LiDAR odometry / SLAM** | Replaces missing wheel odometry | LD19 + rf2o_laser_odometry + slam_toolbox, Cyclone DDS |
| 5 | **Better IMU heading** | Onboard fused yaw is poor | External BNO085 / ICM-20948 on I²C 32/33, or use raw gyro + robot_localization with bias calibration |
| 6 | **Optical-flow odometry** | Cheap planar odometry without encoders | PMW3901 / PAA5100 flow sensor + VL53L1X ToF |
| 7 | **High-drain cells** | Voltage sag under motor stall | 18650 ≥ 10 A continuous (Molicel P28A, Samsung 30Q) |
| 8 | **Custom firmware** | Real velocity control, faster feedback | linorobot2 micro-ROS (1.5 Mbaud, /odom 46 Hz) or vexown/wave_rover_driver (ESP-IDF) |
| 9 | **USB serial over 40-pin UART** | 40-pin link is unreliable for many owners | Use the CP2102 USB-C with a udev symlink `/dev/rover` |
| 10 | **Bumpers / ToF ring** | Safety near people | VL53L1X × 4 via an I²C mux (TCA9548A) |
| 11 | **E-stop** | Field safety | Inline latching switch on the XH2.54 battery lead |
| 12 | **Wheel retention** | Wheels loosen if the coupler's grub screw or the hub screw backs off | Medium (blue) thread-locker on both screws. The stock hub is already a set-screw hex coupler |
| 13 | **Low CG mounting** | RoArm-M2 / tall masts tip the rover | Mount heavy items low and central; limit acceleration |
| 14 | **Move up a platform** | For Jetson + depth camera + Nav2 | UGV02 / UGV Rover (DCGM-370 encoder motors, ROS Driver board) |
| 15 | **Per-motor current sensing** | No encoders, so motor current is the only wheel-load signal (stall, jam, slip) | 4 × INA219 breakout (0.1 Ω shunt, ~$3–5 each) in each motor's M+ lead via PH2.0 2P pass-through pigtails; the Zero's add-on I²C bus (0x40/0x44/0x45 by pads, the 4th needs an A1-to-SDA wire for 0x48) or the ESP32 bus (0x41/0x44/0x45 by pads, the 4th 0x48: 0x40 is the speech module there). See [current-sensing.md](subsystems/drivetrain/current-sensing.md) |
| 16 | **Motor shrouds** | The stock N20 gear train is open, right beside the tyre: dust and hair get into the gears | Printed PETG hood (also the motor bracket, replaces the stock clamp) + belly clip per motor, 4 × M2 × 8 screws each. See [motor-shroud.md](subsystems/drivetrain/motor-shroud.md) |
| 17 | **Second (rear) H-bridge** | Four independent wheel channels: 2WD modes, per-wheel diagnostics, more current headroom, optional mecanum. Needs custom firmware | **Adafruit TB6612 breakout, product 2448** ($6.95, 1.2 A/channel, VM 4.5–13.5 V, 2.7–5 V logic, header not soldered). Same chip as the onboard driver. 3S full is 12.6 V, so the VM margin is only 0.9 V. Drive it from four reclaimed ESP32 pins (16, 27, 4, 5) in two-pin mode with PWMx/STBY tied high, plus 4 × 10 kΩ pull-downs; an I²C PWM/GPIO expander is the fallback. See [rear-h-bridge.md](subsystems/drivetrain/rear-h-bridge.md) |
| 18 | **Separate 5 V supply for the host and sensors** (owner's chosen role) | Motor sag or a UPS trip would not reset the host. Independent of the 3S pack. **Needs the host's header 5 V pins 2 and 4 isolated from the driver board's 5 V rail** ⚠️ | **DFRobot DFR0969 2-way 18650 holder** (product 2578, $9.90, 5 V 2 A / 3.3 V 1 A, micro-USB and USB-C charging, HOLD mode). Cells not included. Size and mounting holes unpublished ⚠️. See [power](subsystems/power/README.md#dfrobot-dfr0969-2-way-18650-holder-with-5-v-and-33-v-outputs-owned-not-yet-mounted) |
| 19 | **RGB eyes (emote display)** | The rover has no expressive face. The 0.91" OLED only shows text and the two LED outputs are single colour, so the [emotes](project/goals.md#emotes-owner-confirmed-2026-12-16) have little to show with | **EZ-Robot JD RGB Eyes** (reference board 65.8 × 33.0 × 9.4 mm, 8 g; the housed 18 RGB LED Block is 80 × 45 × 23 mm, 36 g): two 3 × 3 RGB matrices (18 LEDs) on a PIC16F1937, 3.2–3.4 V supply, 6–14.6 mA, I²C write-only. Per-LED write is two bytes, `(index << 3) | red` then `(green << 4) | blue`, 0–7 per colour. **Owned and wired on the ESP32 I²C bus at 0x50 (P1 header, owner 2026-12-19)**, which avoids the HUSKYLENS 2 clash on the Zero's add-on bus. Drawing faces needs a firmware change. Never write index 30 (it changes the address in non-volatile memory). Power it from 3.3 V. Figures are from Synthiam's published documentation, not from a unit ⚠️. Mounting holes, PCB thickness and eye spacing are unpublished, so measure before drawing a CAD mount. See [JD RGB Eyes](subsystems/payloads/jd-rgb-eyes.md) |
