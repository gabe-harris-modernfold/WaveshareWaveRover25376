# Sensors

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
