# Sensors

## Sensor inventory (this unit)

| Sensor | Status | Role | Interface on this robot | Details |
|---|---|---|---|---|
| QMI8658C + AK09918C 9-axis IMU | ✅ Stock, fitted | Attitude, gyro for heading fusion (server) | ESP32 I²C → `T:1002` | [below](#9-axis-imu-qmi8658c--ak09918c) |
| INA219 (driver board, 0x42) | ✅ Stock, fitted | Pack voltage | ESP32 I²C → `T:1001.v` | [power](../power/README.md#ina219-driver-board) |
| INA219 (UPS, 0x41) | ✅ Stock, fitted | True battery current | Zero software I²C bus 3 (GPIO4/5), optional | [power](../power/README.md) |
| BMP280 barometer | ⚠️ Footprint; fitted status unknown | n/a | ESP32 I²C 0x77 | [chips](../../hardware/chips.md) |
| **DFRobot SEN0628 8×8 ToF matrix** | ✅ **Owned (2026-12-15), not yet mounted** | **Front safety / near-field 3-D obstacle sensor** | Zero 2 W software I²C bus 3 (GPIO4/5), 0x30 | [below](#dfrobot-sen0628-88-matrix-tof-owned) |
| **AMG8833 Grid-EYE 8×8 thermal IR breakout** (Amazon, GY-AMG8833-style, 6-pin VIN/GND/SCL/SDA/INT/AD0) | ✅ **Owned (2026-12-15), not yet mounted** | People/heat detection, hot-spot check | Zero 2 W I²C bus 3, **0x69** (AD0 → 3.3 V) | [below](#amg8833-grid-eye-88-thermal-ir-owned) |
| **AS7341 11-channel spectral breakout** (Amazon, generic 15 × 19.7 mm, SDA/SCL/VCC/GND + GPIO/INT, 2 white LEDs) | ✅ **Owned (2026-12-15), not yet mounted** | Light/colour spectrum: floor/surface colour, ambient light, 50/60 Hz flicker | Zero 2 W I²C bus 3, **0x39** (fixed) | [below](#as7341-11-channel-spectral-sensor-owned) |
| **DFRobot SEN0609 C4001 24 GHz mmWave radar, 25 m** | ✅ **Available (2026-12-15), not yet mounted** | Human presence (incl. stationary people) and approach speed, mainly when parked | OUT → Zero GPIO (presence); UART config off-robot | [below](#dfrobot-c4001-24-ghz-mmwave-radars-sen0609--sen0610-available) |
| **DFRobot SEN0610 C4001 24 GHz mmWave radar, 12 m (Gravity I²C/UART)** | ✅ **Available (2026-12-15), not yet mounted** | Same, wider 100° × 80° beam | Zero I²C bus 3, **0x2A** (0x2B alt) | [below](#dfrobot-c4001-24-ghz-mmwave-radars-sen0609--sen0610-available) |
| 360° LiDAR (LD19 or similar) | 🛒 Planned (next purchase) | Mapping, localisation, scan odometry (server) | Driver LiDAR port → USB-C #2 → Zero USB OTG | [optional table](#optional-mount-on-the-expansion-plate) |
| Wheel encoders (DCGM-N20-EN) | 💤 Deferred (after LiDAR) | Odometry, closed-loop speed | Driver PH2.0 6P encoder ports (custom firmware) | [motors](../drivetrain/motors.md) |
| Camera (Pi CSI) | 💤 Optional | Video to server | Zero CSI (22-pin mini) | [Zero guide](../../guides/raspberry-pi-setup.md#8-camera-optional) |

## Onboard (driver board)

### 9-axis IMU: QMI8658C + AK09918C

| Item | Value |
|---|---|
| Accel / gyro | QMI8658C 6-axis (1.8 V domain via LSF0204 level shifter) |
| Magnetometer | AK09918C 3-axis |
| Fusion | Mahony AHRS on the ESP32 (Kp 4.5, Ki 1.0) gives roll / pitch / yaw in **degrees** |
| Fusion defects (source) | The integral accumulators are locals reset to 0 every call, so **Ki has no effect** (`IMU.cpp:130`). The sample period is hard-coded (`halfT = 0.024`, `IMU.cpp:131`) whatever the loop rate. `calibrateMagn()` is commented out at init (`IMU.cpp:59`), so the magnetometer uses fixed offsets. Together these explain the yaw drift reported by owners |
| Read | `{"T":126}` → `T:1002` {r,p,y,ax,ay,az,gx,gy,gz,mx,my,mz,temp}. r/p/y are also in `T:1001` |
| Calibrate | `{"T":127}` (keep still ~5 s); offsets `T:128` / `T:129` |
| Quality (community) | Roll and pitch a few degrees off on level ground but stable (roll usable to 90°, pitch ~80°). **Fused yaw drifts and swings badly**: don't trust it for heading |
| ROS advice | Publish raw gyro/accel, do a gyro-bias calibration, fuse with `robot_localization` or use LiDAR odometry |
| Possible variants | Upstream firmware also supports ICM-20948, so check your board. A BMP280 barometer footprint is on the schematic |

### INA219: see [power](../power/README.md#ina219-driver-board).

## DFRobot SEN0628: 8×8 matrix ToF (owned)

Gravity: 8×8 Matrix 3D ToF Distance Sensor, **SKU SEN0628**, $22.
[Product page](https://www.dfrobot.com/product-2999.html) · [wiki](https://wiki.dfrobot.com/sen0628/) ·
library [DFRobot_MatrixLidar](https://github.com/DFRobot/DFRobot_MatrixLidar) ·
[schematic](../../../hardware/datasheets/SEN0628_DFRobot_schematic.pdf) ·
[VL53L7CX datasheet](../../../hardware/datasheets/VL53L7CX_ST.pdf) · [RP2040 datasheet](../../../hardware/datasheets/RP2040_RaspberryPi.pdf)

> It is **not a scanning LiDAR**: it gives one forward 60° cone of 64 depth zones. It can't replace a 360° LiDAR for SLAM.

| Item | Value | Source |
|---|---|---|
| Sensor / MCU | ST **VL53L7CX** (940 nm VCSEL, SPAD array, Class 1) + **RP2040** running DFRobot firmware | product page, schematic |
| Zones | 8 × 8 = 64 (4 × 4 mode also available) | product page |
| FoV | 60° H × 60° V, 90° diagonal | product page, VL53L7CX DS |
| Range | 20 – 3500 mm (wiki says 4000 mm; VL53L7CX DS says up to 350 cm) | product page / wiki |
| Accuracy | ±11–12 mm at 20–200 mm; ±5–6 % at 200–3500 mm (white–gray targets) | product page |
| Rate | 15 – 60 Hz, continuous | product page |
| Supply | 3.3 – 5 V (onboard TLV62569 buck → 3V3), **< 80 mA** (≈ 0.3–0.4 W) | product page, schematic |
| Interfaces | I²C (**0x30 / 0x31 / 0x32 / 0x33**, selectable), UART 115200 fixed, USB-C (firmware update, "USB flash drive" mode) | product page |
| Mode / address switch | 3-way DIP K2: **1 = I2C/UART, 2 = A0, 3 = A1**. A0/A1: 00 → 0x30, 01 → 0x31, 10 → 0x32, 11 → 0x33. **Power-cycle after changing** | board drawing, wiki |
| Connector | **PH2.0-4P Gravity**: 1 = D/T (SDA/TX), 2 = C/R (SCL/RX), 3 = GND, 4 = VCC | schematic J1, silkscreen |
| Size / mounting | **42 × 27.5 × 11.5 mm**; **6 × Ø3.1 (M3)** holes: 35 mm apart (2 pairs, 15 mm vertical spacing) + 2 tab holes 15 mm apart | DFRobot drawing |
| Level shifting | 2N7002KD with **10k pull-ups to VIN** on the connector side → **power VIN from 3.3 V on the Pi** (5 V would put 5 V on Pi GPIO) | schematic |
| Data | 64 × uint16 distances, row-major (`buf[i*8+j]`), via `getAllData()`; units assumed mm ⚠️ | wiki example |
| Internal | VL53L7CX on the RP2040's own I²C (0x52 8-bit). Not visible to the host | VL53L7CX DS, schematic |
| In the box | PH2.0-4P cable, aluminium mounting + support brackets, M3 thumb screws ×4, M3 sensor screws ×2, M3 × 35 brass spacers ×2 | product page |
| Not published | Weight, bracket hole pattern, operating temperature | ⚠️ measure |
| Full transcription | [hardware/schematics/SEN0628_DFRobot.md](../../../hardware/schematics/SEN0628_DFRobot.md) | n/a |

### Integration on this robot (Zero 2 W thin node)

| Decision | Choice | Why |
|---|---|---|
| Bus | **I²C on a software bus 3, GPIO4 (SDA, pin 7) / GPIO5 (SCL, pin 29)**: `dtoverlay=i2c-gpio,bus=3,i2c_gpio_sda=4,i2c_gpio_scl=5` | The Zero's USB port is taken by the LiDAR and its header UART by the ESP32. **Never `i2c-1`**: it's wired onto the ESP32's I²C bus |
| Address | 0x30 | No clash with the UPS INA219 (0x41) on the same bus |
| Power | 3.3 V (pin 1 or 17) and GND from the Pi header | Keeps I²C levels at 3.3 V. ~80 mA is fine |
| Mount | Front of the chassis/plate, facing forward, tilted ~10–15° down so the lower zone rows see the floor ahead (drop-off and low obstacles) ⚠️ tune | 60° vertical FoV |
| Rate | 8×8 at 15 Hz (≈ 2 KB/s); 4×4 at 60 Hz if faster stopping is needed | Trivial load on Zero and Wi-Fi |
| Role on the Zero (local) | **Safety stop:** block forward motion if the nearest valid zone is < ~0.25 m (speed-scaled), **even if the server is unreachable** | Architecture rule: safety stays on the robot |
| Role on the server | Forward the 64 zones as a `PointCloud2` / `Range` grid to Nav2's costmap (obstacles above or below the LiDAR plane) | Complements a 2-D LiDAR |
| Driver | DFRobot_MatrixLidar (Python, I²C) on the Zero; ROS driver: none known, write a thin publisher on the server side | Library on GitHub |

## AMG8833 Grid-EYE 8×8 thermal IR (owned)

Generic breakout bought on Amazon: the common blue **"GY-AMG8833"-style** board, **not** the Adafruit layout.
[Listing photo](../../images/amg8833/owned-board-amazon-listing.webp) (from the user, 2026-12-15).

**Owned board (from the listing photo):**

| Item | Value |
|---|---|
| Header | **6 pins, 2.54 mm**, single row (loose header supplied): **VIN, GND, SCL, SDA, INT, AD0** (in that order along the edge) |
| vs Adafruit | No 3Vo output pin. **AD0 (address select) is broken out** instead of a solder jumper |
| Silkscreen | "AMG8831 ☐ / AMG8833 ☐" variant tick-boxes (neither visibly ticked). The sensor can marking reads "P 33…", consistent with AMG8833 ⚠️ |
| Mounting | 2 × plated holes (diagonal corners), ~M3 ⚠️ measure |
| Brand / listing | **Teyleten Robot** "AMG8833 8*8 IR Infrared Temperature Thermal Imager Array … Module I2C 3-5V" (Amazon) |
| Back side (listing photo) | **SOT-23-5 regulator** (marking not legible), **SOT-23-6 dual MOSFET** (I²C level shifter, BSS138/2N7002-type ⚠️), **"103" 4 × 10k resistor array** (I²C pull-ups, both sides), 2 × "103" 10k, 1 × "220" 22 Ω, ceramic caps. So it's regulated and level-shifted, **3–5 V supply**. Powering at 3.3 V keeps the host-side pull-ups at 3.3 V |
| AD0 default | ⚠️ Unknown (floating or pulled). **Tie AD0 to 3.3 V → 0x69** (project choice), or to GND → 0x68. Don't leave it floating |

Reference design (for the parts this board likely shares), the **Adafruit AMG8833 breakout**:
[schematic](../../images/amg8833/adafruit-amg8833-schematic.png) ·
[dimensions](../../images/amg8833/adafruit-amg8833-dimensions.png) ·
[STEMMA schematic](../../images/amg8833/adafruit-amg8833-stemma-schematic.png) /
[fab print](../../images/amg8833/adafruit-amg8833-stemma-fab-print.png) ·
[Grid-EYE spec](../../../hardware/datasheets/AMG8833_GridEYE_Panasonic.pdf) ·
[Adafruit guide](https://learn.adafruit.com/adafruit-amg8833-8x8-thermal-camera-sensor) ·
libraries [Adafruit_CircuitPython_AMG88xx](https://github.com/adafruit/Adafruit_CircuitPython_AMG88xx) (runs on the Pi via Blinka) /
[Adafruit_AMG88xx](https://github.com/adafruit/Adafruit_AMG88xx) · PCB files [Adafruit-AMG8833-Breakout-PCB](https://github.com/adafruit/Adafruit-AMG8833-Breakout-PCB)

| Item | Value | Source |
|---|---|---|
| Sensor | Panasonic **AMG8833** Grid-EYE (thermopile array, 3.3 V, high-gain) | Grid-EYE spec |
| Pixels / FoV | 8 × 8 = 64; 60° H × 60° V | spec |
| Object temperature range / accuracy | 0 – 80 °C, typ. ±2.5 °C (high gain) | spec |
| Resolution | 0.25 °C per pixel LSB; thermistor 0.0625 °C | spec |
| Human detection distance | up to ~5 m (rated) | spec |
| Frame rate | 10 fps or 1 fps | spec |
| Sensor supply / current | 3.3 V ± 0.3 V; typ. 4.5 mA normal, 0.2 mA sleep | spec |
| SCL/SDA/AD_SELECT abs max | −0.3 to 6.5 V (sensor pins) | spec |
| I²C address | **0x69** with AD_SELECT high (Adafruit default), **0x68** with AD_SELECT low | spec / Adafruit |
| Breakout (Adafruit ref.) | MIC5225-3.3 LDO (VIN 3–5 V → 3.3 V, 3Vo out ≤ 100 mA); BSS138 I²C level shifters; 10 k pull-ups; ADDR solder jumper | schematic |
| Pins (Adafruit ref.) | VIN, 3Vo, GND, SCL, SDA, INT (3 V logic, open-drain). **Owned board differs: VIN, GND, SCL, SDA, INT, AD0** | Adafruit pinouts / listing photo |
| Data | 64 × 12-bit pixels (128 bytes/frame) + thermistor | spec |

## AS7341 11-channel spectral sensor (owned)

Generic breakout bought on Amazon: a compact blue board, **not** the Adafruit layout.
[Listing photo](../../images/as7341/owned-board-amazon-listing.webp) ·
[specs + dimension drawing](../../images/as7341/owned-board-amazon-specs-dimensions.webp) (from the user, 2026-12-15).

**Owned board (from the listing images):**

| Item | Value |
|---|---|
| Main header | **4 pins, 2.54 mm: SDA, SCL, VCC, GND** (in that order) |
| Side header | **2 pins: GPIO, INT** (separate 2-pin strip supplied) |
| Supply | **"Work Voltage DC 3.3–5 V"**, so an onboard regulator (1.8 V) and I²C level shifting are implied. Parts ⚠️ not visible |
| Illumination | **2 × white LEDs** flanking the sensor (Adafruit has 1). Drive method (AS7341 LDR pin vs always-on) ⚠️ unverified |
| Size | **15 × 19.7 mm** |
| Mounting | **1 hole**, centred left-right (7.5 mm from the side edges), **11.2 mm from the header edge** (≈ 8.5 mm from the far edge, derived from the drawing). Diameter ⚠️ measure (≈ M2–M2.5 by eye) |
| Filter bands (listing) | F1 405–425, F2 435–455, F3 470–490, F4 505–525, F5 545–565, F6 580–600, F7 620–640, F8 670–690 nm, + Clear, NIR (~910 nm peak), Flicker |
| Listing demo | A PC tool reading spectra over a serial port at 115200. That's a vendor demo through an MCU, **not** a UART on this board (the board is I²C only) |

Reference design for the likely-shared parts, the **Adafruit AS7341 breakout (#4698)**: [schematic](../../images/as7341/adafruit-as7341-schematic.png) ·
[fab print](../../images/as7341/adafruit-as7341-fab-print.png) ·
[datasheet](../../../hardware/datasheets/AS7341_amsOSRAM.pdf) ·
[Adafruit guide](https://learn.adafruit.com/adafruit-as7341-10-channel-light-color-sensor-breakout) ·
library [Adafruit_CircuitPython_AS7341](https://github.com/adafruit/Adafruit_CircuitPython_AS7341) · PCB files [Adafruit-AS7341-PCB](https://github.com/adafruit/Adafruit-AS7341-PCB)

| Item | Value | Source |
|---|---|---|
| Sensor | ams-OSRAM **AS7341** multi-spectral sensor | datasheet |
| Channels | 8 visible (F1–F8, ≈ 415 – 680 nm) + Clear + NIR + flicker = 11 | datasheet |
| Features | 50/60 Hz flicker detection flags; flicker buffer up to 2 kHz; LED driver pin (LDR); GPIO trigger | datasheet |
| Sensor supply | **1.8 V** (VDD abs max 2.2 V), max 300 µA active, < 5 µA sleep | datasheet |
| Operating temperature | −30 to 85 °C | datasheet |
| I²C address | **0x39** (fixed) | datasheet |
| Breakout (Adafruit ref.) | **AP7312** dual LDO (3.3 V + 1.8 V); BSS138 shifting to the 1.8 V bus; 10 k pull-ups; green power LED; **onboard white illumination LED** (EAHC2835WD6) driven by the AS7341 LDR pin | schematic |
| Pins (Adafruit ref.) | VIN (3–5 V), GND, SCL, SDA, GPIO, INT + 2 × STEMMA QT. **Owned board: SDA, SCL, VCC, GND + GPIO, INT; no STEMMA QT** | Adafruit pinouts / listing |

### Integration of both (Zero 2 W thin node)

| Item | Choice |
|---|---|
| Bus | Zero 2 W **software I²C bus 3** (GPIO4 SDA pin 7 / GPIO5 SCL pin 29), shared with SEN0628 (0x30) and UPS INA219 (0x41). Addresses 0x30 / 0x39 / 0x41 / 0x69 don't clash. **Never `i2c-1`** |
| Power | VIN from Pi **3.3 V** (pin 1/17) so the boards' pull-ups and shifters sit at 3.3 V. Total < 100 mA for all add-ons |
| Bus load | SEN0628 ≈ 2 KB/s + AMG8833 ≈ 1.3 KB/s (10 fps) + AS7341 small: fits a 100 kHz bit-banged bus (~10 KB/s), but run the AMG8833 at ≤ 10 fps and don't raise the ToF to 60 Hz on the same bus. If it gets tight, add a second `i2c-gpio` bus on two other free pins |
| Pull-ups | Each breakout adds 10 k pull-ups; 3 boards in parallel ≈ 3.3 k: fine |
| Processing | Zero reads and forwards raw frames with timestamps. Thermal blob detection and spectral classification run on the **server** |
| AMG8833 mount | Front, facing forward, near the SEN0628 (same 60° FoV: zones roughly overlap for fusion) |
| AS7341 mount | Single centre hole (11.2 mm from the header edge). **Downward under the front edge** with its two white LEDs on: floor/surface colour and line following. Or upward for ambient light. ⚠️ choose |

## DFRobot C4001 24 GHz mmWave radars: SEN0609 / SEN0610 (available)

Two variants of the same C4001 FMCW presence radar. Radar SoC not named by DFRobot ⚠️. No schematic is published.
Library: [DFRobot_C4001](https://github.com/dfrobot/DFRobot_C4001).

| Item | **SEN0609** (25 m, UART) | **SEN0610** (12 m, Gravity I²C & UART) | Source |
|---|---|---|---|
| Links | [product](https://www.dfrobot.com/product-2793.html) · [wiki](https://wiki.dfrobot.com/sen0609/) · [datasheet + protocol](../../../hardware/datasheets/SEN0609_C4001_25m_DFRobot_datasheet.pdf) · [dimensions](../../../hardware/datasheets/SEN0609_C4001_25m_DFRobot_dimension.pdf) | [product](https://www.dfrobot.com/product-2795.html) · [wiki](https://wiki.dfrobot.com/sen0610/) (no PDFs published) | DFRobot |
| Price | $13.90 | $12.90 | product pages |
| Radar | 24 GHz FMCW | 24 GHz FMCW | product pages |
| Presence (incl. stationary person) | **16 m** | **8 m** | product / datasheet |
| Motion detection | 25 m | 12 m | product pages |
| Distance measurement | 1.2 – 25 m | 1.2 – 12 m | product pages |
| Speed measurement | 0.1 – 10 m/s (product page) / **0.1 – 3 m/s (datasheet)** ⚠️ conflict | 0.1 – 10 m/s | product / datasheet |
| Beam | **100° × 40°** | **100° × 80°** | product pages |
| Supply | 3.3 / 5 V; current ⚠️ not published | 3.3 / 5 V; current ⚠️ not published | product pages |
| Interfaces | **UART + OUT** (presence level output). The wiki "Reference" page also claims I²C 0x2A/0x2B, but the header has no I²C pins ⚠️ | **I²C (0x2A / 0x2B) + UART** on one Gravity port (select method ⚠️ not documented) | wiki |
| UART | ASCII commands (`setRange`, `setSensitivity`, `setLatency`, `setInhibit`, `sensorStart`/`sensorStop`, `saveConfig`, `resetSystem`), responses start with `Response`. Baud: spec says **9600**, protocol text says **115200** ⚠️ conflict, so try both | 9600 | datasheet / wiki |
| Connector | **5-pin 2.54 mm header: VIN, GND, RX, TX, OUT** (left → right, front view) | **PH2.0-4P Gravity: + , − , C/R (SCL/RX), D/T (SDA/TX)** | dimension drawing / wiki |
| Size | **26 × 30 mm**; 2 mounting holes at the bottom corners, **22 mm apart**, ~2 mm above the bottom edge (diameter ⚠️ not given). Header centred, 2.54 mm pitch, 5.92 mm from each hole | 22 × 30 mm (no drawing) | dimension PDF / product |
| LEDs | RUN, OUT | n/a | drawing |
| Mounting | Top, bottom, horizontal or tilted-down (datasheet). Radome-friendly: sees through plastic, glass, fabric | same | datasheet |
| Temperature | −40 – 85 °C | −40 – 85 °C | product pages |
| Config persistence | Parameters saved to module flash; read/write ≥ 3 s after power-on | same library | datasheet |

### Fit on this robot

| Point | Detail |
|---|---|
| **Moving platform caveat** | Presence radars assume a fixed mount. While the rover drives, the whole scene moves relative to it, so expect false "presence/motion". **Use them when the rover is parked** (guard/monitoring mode) or gate their output on "wheels stopped" ⚠️ to be tested |
| What they add | Detect **stationary people** (breathing-level micro-motion) that the AMG8833 may miss at range, through thin plastic covers, unaffected by light or heat. Range and approach speed |
| **SEN0610 wiring** | Gravity PH2.0-4P on the Zero's **I²C bus 3** at **0x2A** (no clash with 0x30/0x39/0x41/0x69). VIN from **3.3 V** |
| **SEN0609 wiring** | No free UART on the Zero (header UART = ESP32, USB = LiDAR). Configure it once from a PC (USB-UART, settings saved in flash), then use only **OUT → Zero GPIO17 (pin 11)** as a presence bit. VIN 3.3 V so OUT stays at 3.3 V logic ⚠️ verify level. Full UART data would need a USB hub + USB-UART adapter |
| Two radars together | Both are 24 GHz FMCW. Mounting them side by side facing the same way may cause mutual interference ⚠️. Point them in different directions (e.g. SEN0610 forward, SEN0609 rear) or run one |
| Processing | Zero forwards presence, distance and speed. Logic (alerts, fusion with thermal) on the server |

## Optional (mount on the expansion plate)

| Sensor | Interface | Notes |
|---|---|---|
| LDROBOT LD19 dTOF LiDAR | Driver-board LiDAR port (PH2.0 4P ↔ ZH1.5 4P cable), host reads via the LiDAR USB-C at **230400** | ROS 2: `ldlidar_stl_ros2`, `ros2 launch ldlidar_stl_ros2 ld19.launch.py`, topic `/scan` |
| STL-27L LiDAR | Same | Higher range |
| RPLidar C1 | Host USB | Used by `waver_ros` |
| USB camera (IMX335 5 MP) | Host USB | Vendor recommendation |
| Pi CSI camera (IMX219) | Pi | `waver_ros` |
| Pan-tilt camera | Bus servos (IDs 1 tilt / 2 pan) + host camera | `T:133` |

## Not present

- **Wheel encoders**: none. See the [BOM upgrades](../../bom.md#5-upgrade-suggestions).
