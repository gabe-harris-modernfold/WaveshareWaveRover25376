# Sensors

## Sensor inventory (this unit)

| Sensor | Status | Role | Interface on this robot | Details |
|---|---|---|---|---|
| QMI8658C + AK09918C 9-axis IMU | ✅ Stock, fitted | Attitude, gyro for heading fusion (server) | ESP32 I²C → `T:1002` | [below](#9-axis-imu-qmi8658c--ak09918c) |
| INA219 (driver board, 0x42) | ✅ Stock, fitted | Pack voltage | ESP32 I²C → `T:1001.v` | [power](../power/README.md#ina219-driver-board) |
| INA219 (UPS, 0x41) | ✅ Stock, fitted | True battery current | Zero software I²C bus 3 (GPIO4/5), optional | [power](../power/README.md) |
| BMP280 barometer | ⚠️ Footprint; fitted status unknown | n/a | ESP32 I²C 0x77 | [chips](../../hardware/chips.md) |
| **DFRobot SEN0628 8×8 ToF matrix** | ✅ **Owned (2026-12-15), not yet mounted** | **Front safety / near-field 3-D obstacle sensor** | Zero 2 W software I²C bus 3 (GPIO4/5), 0x30 | [below](#dfrobot-sen0628-88-matrix-tof-owned) |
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
| Mode switch | Physical I²C/UART switch. **Power-cycle after changing it** | wiki |
| Connector | **PH2.0-4P Gravity**: 1 = SDA/TX, 2 = SCL/RX, 3 = GND, 4 = VCC | schematic J1 |
| Data | 64 × uint16 distances, row-major (`buf[i*8+j]`), via `getAllData()`; units assumed mm ⚠️ | wiki example |
| Internal | VL53L7CX on the RP2040's own I²C (0x52 8-bit). Not visible to the host | VL53L7CX DS, schematic |
| In the box | PH2.0-4P cable, aluminium mounting + support brackets, M3 thumb screws ×4, M3 sensor screws ×2, M3 × 35 brass spacers ×2 | product page |
| Not published | Dimensions, weight, bracket hole pattern, operating temperature | ⚠️ measure |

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
