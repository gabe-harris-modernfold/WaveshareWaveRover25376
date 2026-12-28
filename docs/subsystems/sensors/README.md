# Sensors

## Sensor inventory (this unit)

| Sensor | Status | Role | Interface on this robot | Details |
|---|---|---|---|---|
| QMI8658C + AK09918C 9-axis IMU | ✅ Stock, fitted | Attitude, gyro for heading fusion (server) | ESP32 I²C → `T:1002` | [below](#9-axis-imu-qmi8658c--ak09918c) |
| INA219 (driver board, 0x42) | ✅ Stock, fitted | Pack voltage | ESP32 I²C → `T:1001.v` | [power](../power/README.md#ina219-driver-board) |
| INA219 (UPS, 0x41) | ✅ Stock, fitted | True battery current | Zero add-on I²C bus (`pi-i2c2`, pins 27/28), optional | [power](../power/README.md) |
| INA219 × 4 (per-motor current) | ⏳ Planned upgrade | Motor load: stall, jam, slip | ESP32 bus on the [motor card](../drivetrain/motor-card.md): 0x48/0x41/0x44/0x45 (0x40 is the speech module) | [current-sensing](../drivetrain/current-sensing.md) |
| BMP280 barometer | ❌ Footprint only: **not fitted** (no ACK at 0x77, bus scan 2026-12-19) | n/a | ESP32 I²C 0x77 | [chips](../../../hardware/chips.md) |
| **DFRobot SEN0628 8×8 ToF matrix** | ✅ **Owned (2026-12-15), wired; first 8×8 frames read on the ESP32 (2026-12-19), not yet mounted** | **Front safety / near-field 3-D obstacle sensor** | **ESP32 I²C (P1 header, GPIO32/33), 0x30**; needs custom firmware | [below](#dfrobot-sen0628-88-matrix-tof-owned) |
| **AMG8833 Grid-EYE 8×8 thermal IR breakout** (Amazon, GY-AMG8833-style, 6-pin VIN/GND/SCL/SDA/INT/AD0) | ✅ **Owned (2026-12-15); wired, first frames read on the ESP32 bus (2026-12-19), not yet mounted** | People/heat detection, hot-spot check | **ESP32 I²C (P1 header)**, was planned for Zero 2 W I²C bus 3, **0x69** (AD0 → 3.3 V) | [below](#amg8833-grid-eye-88-thermal-ir-owned) |
| **AS7341 11-channel spectral breakout** (Amazon, generic 15 × 20 mm, Ø 3 mm hole, SDA/SCL/VCC/GND + GPIO/INT, 2 white LEDs) | ✅ **Owned (2026-12-15), wired; first readings on the ESP32 bus (2026-12-19), not yet mounted** | Light/colour spectrum: floor/surface colour, ambient light, 50/60 Hz flicker | **ESP32 I²C (P1 header), 0x39** (fixed); needs custom firmware | [below](#as7341-11-channel-spectral-sensor-owned) |
| **DFRobot SEN0609 C4001 24 GHz mmWave radar, 25 m** | ✅ **Available (2026-12-15), not yet mounted** | Human presence (incl. stationary people) and approach speed, mainly when parked | OUT → Zero GPIO (presence); UART config off-robot | [below](#dfrobot-c4001-24-ghz-mmwave-radars-sen0609--sen0610-available) |
| **DFRobot SEN0610 C4001 24 GHz mmWave radar, 12 m (Gravity I²C/UART)** | ✅ **Available (2026-12-15); wired, first readings on the ESP32 bus (2026-12-19), not yet mounted** | Same, wider 100° × 80° beam | **ESP32 I²C (P1 header), 0x2A** (0x2B alt); needs custom firmware | [below](#dfrobot-c4001-24-ghz-mmwave-radars-sen0609--sen0610-available) |
| **DFRobot HUSKYLENS 2 AI vision sensor** (K230, 6 TOPS) | ✅ **Owned (2026-12-15), part of the robot, not yet mounted** | Object/face/person/AprilTag/line detection, results only; optional RTSP video to the server | Zero add-on I²C bus (pins 27/28), **0x50**; powered from **5 V** | [below](#dfrobot-huskylens-2-ai-vision-sensor-owned-part-of-the-robot) |
| **D500 LiDAR kit (LDROBOT STL-19P)**, Amazon "Dxtvate" B0FZ8TZHV2 | 🛒 Planned (next purchase, 2026-12-16) | 360° mapping, localisation, scan odometry (server). 0.03–12 m, 5000 Hz, 10 Hz scan | Driver LiDAR port H7 (female Dupont on this unit: needs a ZH1.5 4P ↔ male Dupont cable) → USB-C #2 → Zero USB OTG, 230400 | [d500-lidar.md](d500-lidar.md) |
| Wheel encoders (DCGM-N20-EN) | 💤 Deferred (after LiDAR) | Odometry, closed-loop speed | Driver PH2.0 6P encoder ports (custom firmware) | [motors](../drivetrain/motors.md) |
| Camera (USB) | 💤 Optional | Video to server | Zero USB; no CSI on the Orange Pi | [Zero guide](../../guides/orange-pi-setup.md#8-camera-optional) |

## Onboard (driver board)

### 9-axis IMU: QMI8658C + AK09918C

| Item | Value |
|---|---|
| Accel / gyro | QMI8658C 6-axis (1.8 V domain via LSF0204 level shifter) |
| Axes on the rover | x **backwards**, y **right**, z up: yaw π from `base_link` (measured 2026-12-18; URDF `imu_joint` `rpy="0 0 pi"`). Accelerometer, gyro and magnetometer all share these axes. Fused `r`/`p` are about the IMU axes, so they have the opposite sign to `base_link` roll/pitch ([checks](../firmware/README.md#gyro-xy-magnetometer-axes-and-fused-rollpitch-from-the-six-face-log-2026-12-18)) |
| Magnetometer | AK09918C 3-axis |
| Fusion | Mahony AHRS on the ESP32 (Kp 4.5, Ki 1.0) gives roll / pitch / yaw in **degrees** |
| Fusion defects (source) | The integral accumulators are locals reset to 0 every call, so **Ki has no effect** (`IMU.cpp:130`). The sample period is hard-coded (`halfT = 0.024`, `IMU.cpp:131`) whatever the loop rate. `calibrateMagn()` is commented out at init (`IMU.cpp:59`), so the magnetometer uses fixed offsets. Together these explain the yaw drift reported by owners |
| Read | `{"T":126}` → `T:1002` {r,p,y,ax,ay,az,gx,gy,gz,mx,my,mz,temp}. r/p/y are also in `T:1001` |
| Units and rate (measured 2026-12-17) | Accel mg, gyro °/s (0.0625 step, counter-clockwise from above is +`gz`, as REP-103), mag µT (whole numbers). About 38 replies/s request/response; poll at 25 Hz with the stream off. Full results: [IMU test](../firmware/README.md#imu-streaming-and-raw-sensor-test-2026-12-17) |
| Measured quality (2026-12-17/18) | Boot calibration assumes a level, still board (a tilted boot left roll 21° when flat; a rover carried while it was switched on read `gx` −33.8 °/s parked for that whole boot and its fused roll 8° off, 2026-12-28: the gyro's zero is 50 samples taken about 1.5 s after power-on, `QMI8658.cpp` `autoOffsets`), and even a flat boot left `gz` 0.31 °/s off; after that `gz` bias is stable to 0.02 °/s, so estimate it on the server whenever the rover is still ([warm-up log](../firmware/README.md#gyro-warm-up-log-on-usb-power-2026-12-18)). Rare ±16 °/s spikes on `gy`/`gz` from torn register reads ⚠️. Magnetometer hard-iron centre on the current build (three floor spins, 2026-12-28): **(−11.7, −14.9) µT parked**, level field 20.2 µT; the 2026-12-18 centre (−4, −28) no longer fits, and the z centre has moved too. The running motors shift the reading along x: a counter-clockwise spin fits (−7.1, −14.1), a clockwise one (−17.0, −14.9), so calibrate from a spin each way and take the midpoint ([robot-spec](../../ai-context/robot-spec.md)). Magnetometer hard-iron offset is large and uncorrected, so fused yaw read +64° for a 180° turn while integrated `gz` gave 188°. Firmware defects F19–F22 |
| Calibrate | `{"T":127}` (keep still ~5 s); offsets `T:128` / `T:129` |
| Magnetometer on the floor (2026-12-18) | Hard-iron centre (−3.0 to −4.4, −26.7 to −28.6) µT in all five floor spin runs with the motors running, horizontal field 19–23 µT ([data](../../../data/chassis-baseline-2026-12-18/README.md)); the desk fit without motors was (−4.7, −24.8). With that centre removed, the heading atan2(−my, −mx) turned opposite to `gz` in all 139 spins over 60°, at 0.98 of the gyro's rate. Rover Deck shows it as a compass (`local/compass.py`). Absolute heading not checked against a real compass ⚠️ |
| Quality (community) | Roll and pitch a few degrees off on level ground but stable (roll usable to 90°, pitch ~80°). **Fused yaw drifts and swings badly**: don't trust it for heading |
| ROS advice | Publish raw gyro/accel, do a gyro-bias calibration, fuse with `robot_localization` or use LiDAR odometry |
| Vibration / floor sensing | Stock config: 6DOF at **896.8 Hz** (the "1000 Hz" code, gyro-locked), ±16 g, ±2048 dps, extra LPF off → **≈ 246.6 Hz** bandwidth; FIFO left in Bypass ⚠️. The host only sees ~20 Hz snapshots. Tread signature, carpet detection and every IMU setting option: [imu-vibration-sensing.md](imu-vibration-sensing.md) |
| Possible variants | Upstream firmware also supports ICM-20948, so check your board. **This unit has the QMI8658**: boot log `Qmi8658Register_WhoAmI = 0x5` (verified 2026-12-17, [firmware boot log](../firmware/README.md#serial-boot-log-of-the-shipped-unit)). The boot message "Position your ICM20948 flat" is a leftover string in the QMI8658 driver and does not mean an ICM-20948 is fitted. A BMP280 barometer footprint is on the schematic |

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
| Level shifting | 2N7002KD with **10k pull-ups to VIN** on the connector side → **power VIN from 3.3 V** (5 V would put 5 V on the host's I²C pins) | schematic |
| Data | 64 × uint16 distances, row-major (`buf[i*8+j]`), via `getAllData()`; units assumed mm ⚠️; 4000 = no target ⚠️ (seen on the unit) | wiki example, unit |
| Internal | VL53L7CX on the RP2040's own I²C (0x52 8-bit). Not visible to the host | VL53L7CX DS, schematic |
| In the box | PH2.0-4P cable, aluminium mounting + support brackets, M3 thumb screws ×4, M3 sensor screws ×2, M3 × 35 brass spacers ×2 | product page |
| Not published | Weight, bracket hole pattern, operating temperature | ⚠️ measure |
| Full transcription | [hardware/schematics/SEN0628_DFRobot.md](../../../hardware/schematics/SEN0628_DFRobot.md) | n/a |

### Integration on this robot (Orange Pi Zero 2W thin node)

| Decision | Choice | Why |
|---|---|---|
| Bus | **ESP32 I²C bus (GPIO32 SDA / GPIO33 SCL) via the driver board's P1 header**, on a Dupont splitter shared with the OLED and the JD RGB Eyes (owner, 2026-12-19). *Earlier plan, superseded: the Zero's software bus 3 on GPIO4/5* | Puts the safety ToF on the ESP32, next to the motors, as the [reflex safety layer](../controller/README.md) proposed. The Zero cannot read it: **never enable `pi-i2c1`** (pins 3/5) |
| Address | 0x30 | No clash on the ESP32 bus (0x0C, 0x3C, 0x42, 0x50, 0x6B, 0x77) |
| Power | 3.3 V and GND from P1 (board AMS1117 rail) | Its 10 k pull-ups go to VIN, so VIN must be 3.3 V: the ESP32 pins are not 5 V tolerant. ~80 mA is fine |
| Mount | Front of the chassis/plate, facing forward, tilted ~10–15° down so the lower zone rows see the floor ahead (drop-off and low obstacles) ⚠️ tune | 60° vertical FoV |
| Rate | 8×8 at 15 Hz (≈ 2 KB/s); 4×4 at 60 Hz if faster stopping is needed | Trivial load on Zero and Wi-Fi |
| Role on the ESP32 (local) | **Safety stop:** block forward motion if the nearest valid zone is < ~0.25 m (speed-scaled), **even if the server or the Zero is unreachable**. Needs custom firmware; the stock firmware never reads 0x30 | Architecture rule: safety stays on the robot |
| Role on the server | Forward the 64 zones as a `PointCloud2` / `Range` grid to Nav2's costmap (obstacles above or below the LiDAR plane). Which clouds the sensor can give (frame, stack, 360° spin) and how good: [point cloud spec](../../project/tof-point-cloud-spec.md); making them: [guide](../../guides/tof-point-clouds.md) (frame, stack and spin clouds run on the rover 2026-12-28: a spin's loop closes within 2.1°, the frame age fits as 69 to 96 ms ⚠️ two fits; sizes not checked against a tape ⚠️; `tof/points` written, not run under ROS ⚠️) | Complements a 2-D LiDAR |
| Driver | Raw `Wire` calls in the ESP32 sketch, `firmware/wave_rover/tof_eyes.h` (`{"T":146}` → one `T:1007` frame), reimplementing the DFRobot_MatrixLidar protocol (below); ROS driver: none known, write a thin publisher on the server side | Working on the unit since 2026-12-19. Watch `loop()` timing: see [controller § P1 header](../controller/README.md#p1-expansion-header-what-is-plugged-in-owner-2026-12-19) |

### I²C protocol (from DFRobot_MatrixLidar, MIT, read 2026-12-19)

No register address and no checksum. The library's default address is 0x33; this unit's DIP switch gives 0x30.

| Step | Bytes | Notes |
|---|---|---|
| Command | `55 <nH> <nL> <cmd> <args…>`, n = number of args + 1, big-endian | One write with a STOP |
| Reply | Read 1 byte until it is `0x53` (ok) or `0x63` (fail); `0xFF` means not ready, poll again (~27 ms in the library). Then `cmd` echo, `lenL`, `lenH`, then `len` payload bytes | Reads of at most 32 bytes, each a separate `requestFrom` with STOP; the module keeps its place between them. On fail, `payload[0]` is the error code |
| Set 8×8 | `55 00 05 01 00 00 00 08` (4×4: last byte `04`) | After an ok reply the library waits **5 s** |
| All zones | `55 00 01 02` → 128-byte payload = 64 × uint16 little-endian, row-major `Y0X0 … Y7X7` | |

**Which way up (2026-12-20, owner):** on the hood the SEN0628 is mounted **upside down** (probe edge at the bottom,
`cad/wave_rover_cad/hood_sensors.py`), a half turn in its own plane, so its rows and its columns both arrive reversed.
Rover Deck turns the frame back by default (`TOF_FLIP = "hv"` in `deck/perception.py`; `deck.json` `"tof_flip"`
overrides it). **Checked on the rover 2026-12-23:** with `"hv"` a box standing 0.3 m ahead on the rover's left showed
in column 0 (the left) of the turned frame, rows 4 to 6, at 384 to 393 mm, and the floor in the bottom row
(`python local/tof_cal.py side left --pitch 15`, leaned hood). Up-down and left-right are both right ✅.

**Which way it looks (2026-12-20, owner: "picking up too much floor").** Mounted level 96 mm up, the lower four rows
(0 to 30° down) all meet the floor, from 0.2 m out to the horizon: half the frame is floor. The hood model now leans
the board back **15°** (`sensors.tof_tilt` in `cad/wave_rover_cad/params.py`, turning about the bottom hole row, so
the chip stays 96.3 mm up): two rows meet the floor, from 0.36 m out, and the top row looks 41° up. The AMG8833 beside
it leans back 15° too (`sensors.amg_tilt`). Rover Deck must be told: `"tof_pitch_deg": 15` in `deck.json` once the
new hood is printed and on (the code's default is still 0, the level hood). Fit-checked in CAD with the driver plate
only. **The leaned hood is on the rover (owner, 2026-12-23).** Its real lean is not measured yet ⚠️: one recording
that day had the floor only in the bottom row at 360 to 404 mm, which fits about 14° (the rover was being moved, so
that is a hint, not a result); the calibration below measured 11.0 to 13.5°. **The Deck's `deck.json` had no ToF
keys, so it ran at 0°; `"tof_pitch_deg": 13.0` and `"tof_height_m": 0.100` were written to it on 2026-12-23**
(backup `deck.json.bak-20261223` beside it; the app reads the file when it starts).
| One zone | cmd 3, args `x y` → uint16 little-endian | Not used yet |

### First frames on the unit (2026-12-19)

Board on USB power, sensor on the bench (not mounted, pose not recorded). Four frames in a row, `{"T":146}`:

- Every frame came back ok, 64 zones each. Readings repeat within about ±5 mm (`Y7X0` read 72 in all four; `Y6X2` read
  257–268), so the frame is stable.
- 17 zones (the left two columns and the lower-left corner) saw something at **72–268**. The other **47 read exactly
  4000** in every frame. That is above the 3500 mm range, so it is very likely the firmware's "no target" value ⚠️
  inferred, not documented.
- **Units: assumed mm**, consistent with the near values, but not yet checked against a target at a known distance ⚠️.
  Also not checked yet: which side is X0 (wave a hand across), and the frame rate.
- Setting 8×8 mode takes about 3.8 s in the module, then the library's 5 s settle: the first reading came 8.8 s after
  `T:152` (2026-12-20). **The module keeps its mode while it stays powered**, so after an ESP32 reset or reflash it is
  still in 8×8. Since 2026-12-20 the firmware asks for a frame first and sets the mode only if that frame is not
  128 bytes, and it runs that check in the background right after boot. Measured after a reflash: first reading 0.17 s
  after `T:152`, then one every 0.21 s at a 200 ms interval. After a full power cycle the 9 s mode change still happens
  once, in the background from boot ⚠️ (that path is not yet seen on hardware). `{"T":146}` stops the motors first,
  because the heartbeat does not run while it waits.

### Calibration (tooling 2026-12-23)

`python local/tof_cal.py record --wall 1.0` records the rover parked square to a wall and fits the wall and the floor
as flat surfaces. The report gives the scale against a tape, whether a zone reads along the sensor's axis or its line
of sight, the sensor's height, pitch and roll, each zone's noise, and the zones that read the rover itself, with the
`deck.json` values that follow. See [ToF calibration](../../guides/tof-calibration.md). Checked on made-up frames; one
transport check on the rover (frames every 200 ms, none repeated; the nose zone read 9 to 38 mm, half of them under
the 20 mm minimum). **No wall recording yet**, so units, scale and mounting are still unverified ⚠️.

**Still baseline, leaned hood, nothing in view (rover, 2026-12-23, 103 frames over 20 s, gyro within 0.7 °/s):**

| Finding | Value |
|---|---|
| Frame rate | One fresh frame every 200 ms at a 200 ms interval (longest gap 244 ms), none repeated |
| Floor | Only the bottom row reads it: 352, 369, 390, 394, 393, 369 mm across columns 0 to 5, 335 mm in column 7. The outer zones read 6 to 10 % shorter than the middle ones, which neither a reading along the axis nor one along the line of sight explains on a flat floor ⚠️ |
| Lean or height | One row cannot give both: the middle zones fit **13.5° lean at 96 mm**, or **85 mm at 15°** ⚠️ (the wall recording will say which) |
| Noise on the floor row | **11 to 18 mm (1 σ), about 3.6 %** of the 390 mm reading; single readings range ±40 mm. The Deck's jitter band there is 20 mm, 1.4 σ |
| The rover itself | Zone r7c6 (bottom row, second from the right) reads the nose: 6 to 49 mm, middle 24. The nose also shows in the zones beside it: r7c5 in 19 % of frames, r7c7 in 38 % |
| Far returns | 24 of the upper zones read something in 1 to 14 % of frames, mostly at 2.5 to 4.0 m: the room at the edge of the sensor's reach |

The floor type and the room were not recorded.

**Wall recording, 0.800 m by tape from the sensor's face, leaned hood (rover, 2026-12-23, 101 frames, gyro within
0.5 °/s; `out/tof_cal/20261223-073559.json`).** One distance, one wall, one tape reading: good to about ±1 % ⚠️.

| Finding | Value |
|---|---|
| Units and scale | **Millimetres ✅.** The wall fitted as a flat surface lies 0.817 m away: the sensor reads **about 2 % long** (0.81 to 0.82 m depending on which zones are fitted), inside the module's ±5 to 6 % |
| What a reading is | **The distance along the sensor's axis ✅**, as `deck/perception.py` takes it. Fitted that way the 48 wall zones miss a flat wall by 10.7 mm rms; taken along each zone's line of sight, by 32.5 mm (still 19 mm with the field of view left free) |
| Sensor lean | **13.5° above level** from all 48 wall zones, but **11.6° from the 30 inner zones alone**: the answer rests on the outer zones (see the second distance below). Not the 15° of the CAD either way. At 13.5° the still baseline's middle floor zones give 96 to 97 mm of height, the CAD's 96 mm; at 11.3° they give 113 mm |
| Zone errors | What is left after the fit is a pattern, not noise: the middle zones read 5 to 13 mm long, a ring round them 4 to 16 mm short, the top corners 20 to 36 mm long (2.5 to 4 %). Changing the field of view from 60° does not remove it. It grows with range (second distance, below) |
| Noise on the wall | **6.7 mm (1 σ), 0.78 %** at 870 mm; the Deck's 20 mm jitter band is 3 σ there. The top-left corner zone spreads 28 mm |
| Floor row near a wall | The left three floor zones read the floor (360 to 408 mm). The middle three flip between the floor (about 420 mm) and the foot of the wall (about 750 mm) from frame to frame |
| Yaw | The wall lies 5.4° off square, nearer on the right. At the second distance, the rover set down again, it was 0.9°: it was mostly how the rover stood |

**Second wall distance, 0.500 m by tape, same wall (rover, 2026-12-23, 101 frames, gyro within 0.6 °/s;
`out/tof_cal/20261223-073948.json`):**

| Finding | 0.500 m | 0.800 m |
|---|---|---|
| Wall fitted, all 48 zones | 0.508 m (**1.6 % long**), 4.5 mm rms | 0.817 m (**2.2 % long**), 10.7 mm rms |
| Wall fitted, 30 inner zones | 0.511 m (2.3 % long), 3.1 mm rms | 0.824 m (3.0 % long), 4.4 mm rms |
| Lean, all zones / inner zones | 12.3° / 11.0° | 13.5° / 11.6° |
| Read along the axis / the line of sight | 4.5 / 22.4 mm rms: the axis ✅ | 10.7 / 32.5 mm rms: the axis ✅ |
| Noise on the wall (1 σ) | 3.7 mm at 535 mm (0.68 %) | 6.7 mm at 870 mm (0.78 %) |
| Bottom row | All of it reads the foot of the wall (444 to 449 mm), not the floor | Left three zones the floor, middle three flipping |

**Third wall distance, 1.200 m by tape, same wall (rover, 2026-12-23, 101 frames, gyro within 0.6 °/s;
`out/tof_cal/20261223-074320.json`).** At this distance the cone is wider than the clear wall: the right column read
past it (1.25 to 1.44 m, nothing at the top), the top of the left column read something nearer, and the fit left
those out (38 zones used). Wall fitted at **1.209 m** (30 inner zones: 1.212 m), lean 13.1° (inner 12.5°), noise
10.8 mm at 1268 mm (0.85 %), along the axis 29.2 mm rms against 45.5 mm along the line of sight (no zones left out).
The bottom row read the open floor again: 358, 375, 391, 395, 398, 384 mm, as in the still baseline.

What the three distances say together:

- **Scale: right to about 1 %, with a fixed 12 mm on top.** Tape 0.500 / 0.800 / 1.200 m read as 0.508 / 0.817 /
  1.209 m: `reading = 0.9996 × distance + 11.7 mm`, the three points within 6 mm of that line (inner zones:
  `0.9996 × distance + 16.3 mm`, within 8 mm). So the "1.6 to 2.2 % long" of the first two distances was mostly a
  constant, not a gain. A constant of 12 to 16 mm is also what a tape started a little in front of the chip would
  give: where the module's zero is against its face was not measured ⚠️.
- **Lean: 11.0 to 13.5°, about 12.5° ⚠️.** All wall zones: 12.3, 13.5, 13.1°. Inner zones: 11.0, 11.6, 12.5°. Not
  the CAD's 15°. With the open-floor reading (391 to 398 mm in the middle zones) the height is 96 mm at 13.5°, 100 mm
  at 13.0°, 113 mm at 11.3°. For the Deck's floor sorting any lean from 11 to 15° puts that reading inside the floor
  band; 0° (the code's default) puts it in the "drop" band.
- **The zone errors are a share of the range, about 0.8 % rms.** Over the 38 zones fitted at all three distances the
  misfit is 0.77, 0.94 and 0.85 % of the range (3.9, 7.7, 10.3 mm). The pattern repeats (correlation 0.81 between
  0.5 and 0.8 m, 0.64 and 0.39 with the cut-off 1.2 m frame): the lower middle zones read 0.6 to 1.4 % long, the ring
  round them 0.3 to 1.4 % short. Taking the mean pattern out leaves 0.3 to 0.55 %. A per-zone gain table would
  therefore gain about half a percent of range: less than one frame's noise. Not worth building yet.
- **Noise on a matt wall is 0.7 to 0.85 % of the range (1 σ)** at all three distances (3.7, 6.7, 10.8 mm). The
  Deck's 2 % band (`TOF_SAME_PART`) is 2.3 to 3 σ there. On the floor row it is 11 to 19 mm at 0.39 m, where the
  band is the fixed 20 mm (`TOF_SAY_M`): about 1.4 σ, too tight.
- **What the lean setting changes** (the recorded frames run through `perception.tof_zones` on the PC): at 0° the
  open floor's bottom row sorts as a drop and the path "ends" 0.17 m ahead, with or without a wall. At 13° and
  100 mm the open floor is floor and the path is open, and the wall taped at 0.800 m shows as a wall 0.797 m ahead.
- **The Deck's sorting was fixed against these recordings (2026-12-23, `deck/perception.py`,
  [guide](../../guides/rover-deck.md)).** Replayed through `Steady` at 13° and 0.100 m, 20 s each, before → after:
  frames with a wall in the bottom row that is not there, 24 / 3 / 32 / 15 → 0 (open floor / wall at 0.5 / 0.8 /
  1.2 m); changes of what ends the path, 12 / 0 / 14 / 0 → 0; changes of the printed distance, 12 / 2 / 19 / 9 → 0.
  The path's end now reads 0.497, 0.797 and 1.180 to 1.203 m against the tape's 0.500, 0.800 and 1.200 m. Replayed on
  the PC from recordings. The file was put on the Deck the same day (that file only, the old one kept beside it as
  `perception.py.bak-20261223`) and gave the same answers there on two of these frames. After a restart the owner looked
  at SCOPE with the rover on the open floor: no bar in front of it ("looks right", 2026-12-23) ✅. In `--demo` the Deck now draws a wall 0.21 m ahead: the demo room is made for a level
  sensor (`TOF_PITCH_DEG` 0) and sorted with the Deck's 13°. Demo only; real frames are not affected.
- **The nose** (zone r7c6) shows in the zones beside it in 5 to 38 % of frames, and a floor zone that reaches the
  foot of a wall flips between floor and wall.
- **A real edge reads as "no target"; the Deck took that for an open path (2026-12-23, fixed the same day).** Rover
  parked with its nose about 0.2 m back from an edge (owner's set-up; what edge and how high was not noted ⚠️),
  28 s, 142 frames (`out/tof_cal/20261223-084038.json`). Bottom-row columns 1 to 4 read nothing in 87 to 100 % of
  frames; the few readings they gave were 2.08 to 2.84 m. Column 0 read 0.317 m throughout, so the edge probably
  did not span the whole view ⚠️. On the open floor and at the three walls the same row read in every frame once
  the middle of three is taken (0 % missing over 446 frames). `tof_zones` sorts a zone that read nothing as
  nothing, not as a drop, so the path's end came out "open" in 103 of 142 frames and "drop" in 38 (through
  `Steady`: open 110, drop 32). SCOPE and the tracking creep's "no drop in its path" check did not see the edge.
  **Fix (`deck/perception.py`, `TOF_FLOOR_SURE_M` 0.45 m):** a zone whose floor begins that near and that reads
  nothing is a drop; where single frames are sorted (tracking creep, scan spin) it has to read nothing in two
  frames running, since 6 of 3648 bottom-row readings on the floor and wall recordings were missing, never two
  running. Replayed at 13° and 0.100 m, before → after: the edge a drop in 38 → 142 of 142 single frames and
  32 → 142 through `Steady`; the open floor and the three walls unchanged (no drop in 406 frames either way; path
  ends 0.497, 0.797, 1.180 to 1.203 m as before). Replayed on the PC only: not yet on the Deck, not seen on SCOPE
  at an edge, and no creep has been run toward one ⚠️. Whether a dark or shiny floor also reads nothing there is not
  known ⚠️ (`"tof_floor_sure_m": 0` in `deck.json` switches the rule off).

## AMG8833 Grid-EYE 8×8 thermal IR (owned)

Generic breakout bought on Amazon: a **"GY-AMG8833"-style** board (the owned one is black; the listing shows blue), **not** the Adafruit layout.
[Listing photo](../../images/amg8833/owned-board-amazon-listing.webp) (from the user, 2026-12-15) ·
owner photos 2026-12-19: [sensor face](../../images/amg8833/owned-board-front.jpg), [back](../../images/amg8833/owned-board-back.png).

**Owned board (from the listing photo):**

| Item | Value |
|---|---|
| Header | **6 pins, 2.54 mm**, single row (loose header supplied): **VIN, GND, SCL, SDA, INT, AD0** (in that order along the edge) |
| vs Adafruit | No 3Vo output pin. **AD0 (address select) is broken out** instead of a solder jumper |
| Silkscreen | "AMG8831 ☐ / AMG8833 ☐" variant tick-boxes (neither visibly ticked). The sensor can marking reads "P 33…", consistent with AMG8833 ⚠️ |
| Size | **18 × 17.5 mm** (18 along the header edge; owner measurement, 2026-12-19) |
| Mounting | **2 holes, Ø 3 mm** (owner measurement, 2026-12-19): an M2.5 screw passes; an M3 needs Ø 3.2. Both on the **corners opposite the header** (owner back photo; the listing photo agrees, an earlier note said diagonal corners), the can centred between them. **1 mm of board between each hole and the side and top edges** (owner measurement, 2026-12-19), so hole centres 2.5 mm in and **13 mm apart** |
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

### AMG8833 on the ESP32: firmware and first frames (2026-12-19)

`firmware/wave_rover/amg8833.h`: `{"T":151}` → one `T:1011` with the board thermistor (`th`, °C) and 64 pixel
temperatures (`t`, °C, row-major, pixel 0 first). Raw registers from the Panasonic Grid-EYE spec: normal mode
(PCTL 0x00 = 0x00), initial reset (RST 0x01 = 0x3F), interrupts off, 10 fps; thermistor at 0x0E (12-bit
sign-magnitude, 0.0625 °C), pixels at 0x80–0xFF (12-bit two's complement, 0.25 °C), read as four 32-byte blocks.

- **First frame after start-up:** with Adafruit's 100 ms wait after the reset, the first frame came back partly 0 °C
  (mean 11 °C). With **300 ms** it is complete. The driver waits 300 ms once, on the first call.
- **Two runs on the bench** (board on USB power, sensor loose, pointing at the room): pixels 18–28 °C, thermistor
  24.2–24.4 °C. A warm patch (24–28 °C) showed against a 19–22 °C background; what it was was not recorded.
- **Noise:** per-pixel standard deviation over five frames about **0.2 °C** (max 0.46 °C).
- **Speed:** about 50–60 ms per command on the serial link (about 13 ms of I²C, the rest is the 64-value JSON line).
- **Pixel orientation:** the Grid-EYE spec's pixel map (section 4-7) has pixel 1 (`t[0]`) in the bottom row and
  pixel 64 in the top row, so drawing `t` row-major from the top shows the scene upside down. Rover Deck turns it
  (`AMG_FLIP = "v"` in `deck/perception.py`). Not checked yet on the mounted sensor: left-right (whether pixel 1 is
  the rover's left or right) ⚠️, and absolute accuracy against a known temperature ⚠️.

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
| Illumination | **2 × white LEDs**, one each side of the AS7341 on the sensor edge (owner confirmed 2026-12-19 from the board: the two light rectangles beside the black chip). Adafruit's board has 1. Drive method (AS7341 LDR pin vs always-on) ⚠️ unverified |
| Size | **15 × 20 mm** (owner measurement, 2026-12-19; the listing drawing says 15 × 19.7 mm) |
| Mounting | **1 hole, Ø 3 mm** (owner measurement, 2026-12-19): an M2.5 screw passes; an M3 is too tight without reaming. Centred left-right (7.5 mm from the side edges), **11.2 mm from the header edge** (from the listing drawing; ≈ 8.8 mm from the far edge) |
| Layout (owner photos, 2026-12-19) | Sensor face: AS7341 centred on the edge **opposite** the headers, one white LED each side of it, header labels **SDA SCL VCC GND** left to right along the bottom edge, and two more pins (GPIO/INT) stacked above SDA along the left edge. Back: two 4 × 10 k resistor arrays (marked 103, so the I²C pull-ups are 10 k), SOT-23 parts (regulator/level shifter ⚠️), and the header pins with the Dupont plug. [front](../../images/as7341/owned-board-front.webp) · [back](../../images/as7341/owned-board-back.jpg) |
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

### AS7341 on the ESP32: firmware and first readings (2026-12-19)

`firmware/wave_rover/as7341.h`: `{"T":149}` (or `{"T":149,"g":n}` to set the gain first, n = 0–10 for 0.5×…512×) →
one `T:1009` with raw counts for F1–F8, clear and NIR. It uses raw registers: two SMUX passes (F1–F4, then F5–F8,
each with clear and NIR), ATIME 29 / ASTEP 599 = **50 ms** per pass, default gain **128×**, and `"sat":1` if any
channel reaches the 18 000-count ceiling. At start-up it **switches the LED driver off** (CONFIG 0x70 bit 3 and LED 0x74
bit 7 cleared). Register map and SMUX tables are from Adafruit_AS7341 (BSD).

**LEDs (2026-12-20, built, not yet flashed or tried on the unit ⚠️).** `asLedSet(mA)` drives the chip's LED current
sink: off, or 4 to 20 mA in 2 mA steps (LED register 0x74: bit 7 on, bits 6:0 = (mA − 4) / 2; CONFIG 0x70 bit 3 hands
the LDR pin to that register; both are in the 0x60–0x74 bank behind CFG0 0xA9 bit 4;
[datasheet](../../../hardware/datasheets/AS7341_amsOSRAM.pdf) register tables). 20 mA is the firmware's limit
(`AS_LED_MAX_MA`). Two users: `{"T":149,"led":8}` lights the LEDs for that one reading (the floor-colour use), and the
eyes' auto emote plays short [light flashes](../payloads/jd-rgb-eyes.md#light-flashes-on-the-spectral-boards-leds-2026-12-20) on
them, only with its occasional *sparkle* moment. Readings without `"led"` are always taken with the LEDs off. Whether this board's two LEDs hang on the LDR pin
is still unverified ⚠️; a lit reading against a dark one will show it.

First readings on the bench (board on USB power, sensor facing the room, room lighting, nothing recorded about the
light source ⚠️):

| Gain | F1 415 | F2 445 | F3 480 | F4 515 | F5 555 | F6 590 | F7 630 | F8 680 | Clear | NIR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128× (4 reads) | 1367–1394 | 1812–1850 | 2423–2481 | 3222–3294 | 3257–3333 | 3911–3994 | 4304–4376 | 5334–5427 | 7156–7320 | 3308–3511 |
| 16× | 173 | 230 | 307 | 407 | 412 | 497 | 546 | 674 | 886 | 418 |
| 512× | 5385 | 6965 | 9395 | 12373 | 12934 | 15102 | 16819 | **18000** | **18000** | 12786 |

- Repeatable within about 2 % (6 % on NIR). 16× reads one eighth of 128×, as expected, so the gain setting works.
- 512× saturates F8 and clear (`sat:1`) in this light: use 128× or lower indoors.
- A read takes about 0.17 s on the serial link (two 50 ms integrations plus SMUX and I²C). It blocks `loop()` that long,
  but does not stop the motors (well inside the heartbeat).
- These are raw counts, not calibrated irradiance. Counts rise towards red partly because of each filter's own
  responsivity, so don't read the row as the light's spectrum without the datasheet's correction ⚠️.

### Integration of both (both on the ESP32 bus since 2026-12-19)

| Item | Choice |
|---|---|
| **AS7341 bus (owner, 2026-12-19)** | **ESP32 I²C bus via the P1 header**, on the Dupont splitter with the OLED, SEN0628 and JD eyes, VCC from P1's 3.3 V. Answers at **0x39** in the `{"T":145}` scan (three identical scans). Only the ESP32 can read it now: the stock firmware doesn't; the project firmware does with `{"T":149}` (above) |
| **AMG8833 bus (owner, 2026-12-19)** | **ESP32 I²C bus via the P1 header**, same splitter, VIN from P1's 3.3 V. Answers at **0x69** (AD0 tied high, the project choice) in the `{"T":145}` scan, three identical scans. The first scan after wiring found nothing; it answered after the owner rechecked the wiring. Only the ESP32 can read it; the stock firmware doesn't, the project firmware does with `{"T":151}` (above) |
| **AS7341 LEDs on P1** ⚠️ | The AS7341's LED driver (LDR pin) can sink up to 258 mA, and on this generic board the LEDs may run from the same 3.3 V that P1 takes from the driver board's AMS1117 (shared with the ESP32). Keep the LED current low (≤ 20 mA) until the board's LED wiring and the 3.3 V current are measured | datasheet |
| *Earlier plan, superseded 2026-12-19* | Both on the Zero's software I²C bus 3 (GPIO4/5) with Pi 3.3 V. The host's add-on bus, now `pi-i2c2` on the Orange Pi (pins 27/28), is for the UPS INA219 (0x41) and the HUSKYLENS 2 (0x50) only. **Never `pi-i2c1`** |
| Bus load | AMG8833 full frame = 128 bytes, about 13 ms at the ESP32's 100 kHz; at 10 fps that is about 13 % of the bus on its own. Read it at ≤ 10 fps and not in the same `loop()` pass as a ToF frame or an OLED refresh ([controller § P1 header](../controller/README.md#p1-expansion-header-what-is-plugged-in-owner-2026-12-19)) |
| Pull-ups | Each breakout adds its own pull-ups (the AMG8833 board has a 10 k array on both sides). Total on the ESP32 bus: see the controller doc |
| Processing | ESP32 reads, the Zero forwards raw frames with timestamps. Thermal blob detection and spectral classification run on the **server** |
| AMG8833 mount | Front, facing forward, near the SEN0628 (same 60° FoV: zones roughly overlap for fusion). CAD of the board for designing the mount: `python cad/amg8833.py` (STEP/STL in `cad/out/amg8833/`; [preview](../../../cad/docs/render_amg8833_iso.png)). Frame origin midway between the holes on the sensor face: x ±9, y −15.0..+2.5, can 4.3 proud of the sensor face, 18.1 behind it with the Dupont housings on; lens 2.2 below the hole line ⚠️ |
| AS7341 mount | CAD of the board for designing the mount: `python cad/as7341.py` (STEP/STL in `cad/out/as7341/`; [preview](../../../cad/docs/render_as7341_iso.png)). Envelope from the hole: x ±7.5, y −11.2..+8.8, 1.0 proud of the sensor face, 18.1 behind it with the Dupont plug on (10.1 to the bare pin tips, 4.1 to the header bodies) ⚠️. Single centre hole (Ø3, 11.2 mm from the header edge). **Downward under the front edge** with its two white LEDs on: floor/surface colour and line following. Or upward for ambient light. ⚠️ choose |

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
| **SEN0610 wiring (owner, 2026-12-19)** | On the **ESP32 I²C bus via the P1 header** (Dupont splitter with the OLED, SEN0628, AS7341 and JD eyes), VIN from P1's **3.3 V**. Answers at **0x2A** in the `{"T":145}` scan (three identical scans), so it is in I²C mode. Only the ESP32 can read it; the stock firmware doesn't, the project firmware does with `{"T":150}` (below). Supply current is not published ⚠️: measure the 3.3 V lead before adding more to P1. *Earlier plan, superseded: the Zero's I²C bus 3* |
| **SEN0609 wiring** | The header UART is taken by the ESP32. Configure it once from a PC (USB-UART, settings saved in flash), then use only **OUT → Zero pin 11 (PH2)** as a presence bit. VIN 3.3 V so OUT stays at 3.3 V logic ⚠️ verify level. Full UART data could use the Orange Pi's UART5 (`ph-uart5`, pin 11 TX / 13 RX) instead ⚠️ untested; pin 11 then cannot take OUT |
| Two radars together | Both are 24 GHz FMCW. Mounting them side by side facing the same way may cause mutual interference ⚠️. Point them in different directions (e.g. SEN0610 forward, SEN0609 rear) or run one |
| Processing | ESP32 reads it (`{"T":150}`), the Zero forwards presence, distance and speed. Logic (alerts, fusion with thermal) on the server |

### SEN0610 on the ESP32: firmware and first readings (2026-12-19)

`firmware/wave_rover/c4001.h`: `{"T":150}` reads once in the radar's current mode; `{"T":150,"m":0}` switches to
presence mode first and `{"T":150,"m":1}` to speed-and-range mode. It replies with `T:1010`. Register protocol from
DFRobot_C4001 (MIT):

| Register | Use |
|---|---|
| 0x00 STATUS | bit 0 running, bit 1 mode (0 presence, 1 speed and range), bit 7 initialised |
| 0x01 CTRL0 | write 0x55 start (wait 200 ms), 0x33 stop (200 ms), 0xCC reset (1500 ms) |
| 0x02 CTRL1 | write 0x3B change mode (toggles, wait 1500 ms), 0x5C save config (500 ms), 0xAA factory reset (800 ms) |
| 0x10 RESULT | presence mode: bit 0 = someone present. Speed mode: 7 bytes = target count, range (int16 LE, cm), speed (int16 LE, cm/s), energy (uint16 LE) |

Reads use a repeated start. A reading takes about 10–20 ms on the serial link. A mode change blocks about 1.5 s and a
start 0.2 s, so the command stops the motors first in those cases. The driver never sends save or reset.

First readings (board on USB power, radar loose on the bench, someone moving in front of it):

- **As found, the radar was already in speed-and-range mode (mode 1), running and initialised.** It was left in mode 1.
- Speed mode tracked one target: 1.22 → 0.59 m with speed −0.52 to −0.11 m/s, then 0.59 → 1.39 m at +0.17 to
  +0.42 m/s. **Negative speed = approaching**, and the range changes agree with the speeds. Energy jumps around
  (490–63 184) and is not useful as a distance cue yet.
- Presence mode read `pres` 0 for the ~3 s after the switch. Not enough to judge: presence mode may need a settling
  or trigger delay after a mode change ⚠️ test again with someone standing still in front of it.
- Not yet checked: range accuracy against a tape, the beam edges, and whether a mode change persists over a power
  cycle ⚠️.

### SEN0610 settings and the noisy speed (2026-12-20, mounted in the hood)

With the radar mounted, rover parked on the desk and the owner seated nearby, speed mode reported one target in
97 % of readings at 10 Hz. Range 0.1–2.4 m (median 1.2–1.3 m), speed spread over −3.8…+3.8 m/s (median |v| 0.8–2.1 m/s).
**The speed did not agree with how the range changed**: correlation between the range change per reading and the
reported speed was +0.28 at 10 Hz and −0.15 at 1 Hz, so polling speed is not the cause. Earlier, on the bench with
someone walking, speed and range did agree (above). Don't use the speed for tracking until it is checked against a
known motion (open question 41).

Detection settings (`{"T":150,"cfg":1}`, registers 0x20–0x26 in speed mode, from DFRobot_C4001 `setDetectThres` and
`setFrettingDetection`):

| Setting | As found | Meaning |
|---|---|---|
| `thr` (0x20–21) | 10 | CFAR threshold, raw, 0.1 units, so 1.0. Library allows 0–65535 |
| `min` / `max` (0x22–25) | 0 / 1200 cm | Detection window; library max 2500 |
| `micro` (0x26) | 1 | Micro-motion ("fretting") detection on |

- Writing them without saving changes nothing: thresholds of 10, 100, 300 and 1000 with micro-motion off gave the same
  97 % detection rate and the same speed spread, though the registers read back the new values.
- A stop/start (`"restart":1`) reloads the module's saved settings (readback back to 10 / 0 / 1200 / 1), so the module
  runs on what is in its own flash. Every DFRobot setter saves (0x02 ← 0x5C) after writing; the firmware does the same
  with `"save":1`. **Saving is persistent**; the as-found values above are the ones to write back to undo it.

Saved sweep, same scene (owner seated nearby, 8 s at 10 Hz per setting, each saved and restarted; readback confirmed
after the restart):

| `thr` | `micro` | Target reported | Median \|speed\| | Range (median) |
|---|---|---|---|---|
| 10 | 1 (as found) | 96 % | 1.65 m/s | 0.2–2.0 m (1.2) |
| 100 / 300 / 1000 | 1 | 62–78 % | 2.8–3.3 m/s | up to 9.7 m (1.5–1.9) |
| 10 / 30 / 45 | 0 | 84–87 % | 0.7–0.9 m/s | 1.1–10.2 m (1.7–3.4) |
| 60 | 0 | 27 % | 1.5 m/s | 3.0–6.0 m (4.3) |
| 80 | 0 | 5 % | 1.0 m/s | 3.0–4.3 m (3.8) |
| 100 / 300 / 1000 / 3000 | 0 | 0 % | – | – |

With micro-motion on, a higher threshold cuts the detections but makes the speeds worse. With it off, the near target
at ~1.2 m goes first (by `thr` 60) and everything goes by 100.

Walk tests (owner walking back and forth about 1–4 m in front of the rover, 10 Hz, micro-motion off; the walk path
was not measured):

| `thr` | Target reported | Median \|speed\| | Notes |
|---|---|---|---|
| 100 | 0 % (0 of 387, 40 s) | – | Deaf to a walker, although it gave 0 false targets in the still scene |
| 80 | 3 % (5 of 193, 20 s) | 0.6 m/s | Two short glimpses at 3.5–4.1 m |
| 60 | 20 % (39 of 193) | 1.5 m/s | Patchy; speeds up to ±3 m/s |
| **40** | **75 % (146 of 194)** | **0.60 m/s** | Walking-pace speeds, only 6 of 146 above 2.5 m/s. The speed sign holds for runs of about 0.45 s on average (longest 21 readings), as when walking toward and then away. Range jumps 1–2 m between readings (median 3.0 m), so range change and speed still do not correlate (+0.08) |

Compared with the as-found setting (`thr` 10, micro-motion on: median |speed| 1.65 m/s, spread evenly to ±3.8 m/s),
**threshold 40 with micro-motion off is saved on the unit (2026-12-20, owner's go-ahead): `thr` 40 (4.0), `min` 0,
`max` 1200 cm, `micro` 0** (confirmed by readback after the walk). It still reports a target most of the time when a
person is nearby (85 % with the owner seated, at `thr` 45), so it does not tell walking from sitting. Speed is now
plausible but range is noisy: smooth both on the server (for example over 0.5–1 s) before using them for tracking.
Not checked: an empty room, range against a tape, the walk path.
After a save, two `restart`s in a row left the module silent on I²C (`err` −1) for about 3–5 s; it then came
back with the saved settings. Leave a few seconds after a save before the next radar command.

## Human sensing: how the sensors are combined (2026-12-20)

The radar gives presence, range and speed. The thermal array gives a bearing and tells a warm body from other heat. The
ToF gives an accurate range, a width and what moved. The gyro says when the rover turns. `deck/person_track.py`
follows one person over time from all four:

- The thermal background is learned while parked.
- The radar is smoothed over 1 s and ignored while driving.
- The range is the ToF's when it agrees.
- Motion comes from the range trend.
- The level is held, so it does not flicker.

The Deck's SCOPE page runs it. `deck/human_trials.py` records trials and replays, scores and tunes them offline. The
trial protocol, which sensor capability is used and which is not (the HUSKYLENS 2 is the largest unused one), and the
results: [human-sensing-trials.md](../../guides/human-sensing-trials.md). Thresholds are unverified ⚠️ (open
question 42).

## P1 sensors in T:1001: background reads (project firmware, 2026-12-19)

`firmware/wave_rover/sensor_poll.h`: `{"T":152,"tof":200,"amg":200,"as":1000,"rad":100}` sets a read interval per P1
sensor (ms, 0 = off, the boot default). The ESP32 then reads them in the background, and each new reading rides once
in the next `T:1001` under its key (`tof`, `amg`, `as`, `rad`) with the same fields as that sensor's own reply. Each
sensor is a small state machine stepped once per `loop()` pass, so nothing blocks: the ToF's 9 s mode change, the
AMG8833's 300 ms start-up and the AS7341's two 50 ms integrations all run while the loop carries on, and the motors are
never stopped. The poller reads the radar in its current mode and never changes it.

Bench run (board on USB, 15 s, flow on with no extra delay): ToF and AMG8833 every 207 ms, AS7341 every 1.04 s, radar
every 104 ms, against intervals of 200 / 200 / 1000 / 100 ms. No read failed and every line parsed. `T:1001` dropped from
124 to 55 frames/s because the link was full (longest frame 457 bytes), so a client streaming sensors should set an extra
delay with `T:142` (open question 20). The per-sensor commands (`T:146`, `T:149`, `T:150`, `T:151`) still work while
the poller runs. An 8×8 ToF frame took 86 ms round trip once the mode was set (the first `T:146` after boot took 8.7 s
including the mode change; since 2026-12-20 that only happens after a power cycle, see the SEN0628 notes above).
Over HTTP, `T:152` returns its `T:1012` reply as the body (2026-12-20).

## Switching sensors off (project firmware, 2026-12-20)

`firmware/wave_rover/sensor_sleep.h`: `{"T":156,"amg":0,"as":0,"rad":0,"oled":0,"imu":0,"ina":0}` puts each chip on
the ESP32 bus into its own low-power mode (any subset; 1 switches it back on, `{"T":156}` only reports) → `T:1015`.
**Sleep mode:** `{"T":156,"all":0}` switches every key below off at once, the JD eyes included (`"all":1` wakes them
all; a key given with it wins, e.g. `"ina":1` keeps the battery voltage coming). Only the ToF keeps running.
From Python: `commands.sensor_power(amg=False, as7341=False)` (`None` keeps a chip's state, no arguments only
reports) and `commands.sleep_mode()` / `sleep_mode(False)` / `sleep_mode(ina=True)` (`core/wave_rover/commands.py`).
None of them has its own power switch: everything on P1 shares the driver board's 3.3 V through the passive splitter,
and the IMU and INA219 are on the board. So "off" is the chip's sleep mode, not zero current; to cut a P1 sensor
completely, unplug its lead.

| Key | Chip | Off | Current, on → off (datasheet) |
|---|---|---|---|
| `amg` | AMG8833 | Sleep mode (PCTL 0x10); on again: normal mode, 50 ms, then the full start-up on the next read | 4.5 mA → 0.2 mA |
| `as` | AS7341 | White LEDs off, ENABLE = 0 (PON clear); no emote light flashes while off | 300 µA max → < 5 µA |
| `rad` | SEN0610 C4001 | Stop (CTRL0 0x33), not saved to the module | not published ⚠️ |
| `oled` | SSD1306 | Display off + charge pump off; the firmware keeps drawing into its RAM. **Also goes off by itself 1 min after boot** (owner, 2026-12-23; `OLED_BLANK_MS` in `oled_ctrl.h`), and then reads 0 in `T:1015` and is listed in `off`. `{"T":3}` or `{"T":-3}` lights it for another minute, `"oled":1` until a reset. **Picking the rover up** lights it too: it stays lit while held and goes dark 1 min after it is set down (tried on the rover 2026-12-27: dark 60 s after set-down) | module not measured ⚠️ |
| `imu` | QMI8658C + AK09918C | Accel + gyro disabled, magnetometer power-down; all IMU values freeze (fused angles, the Deck's gyro, auto emote's picked-up detection) | not measured ⚠️ |
| `ina` | INA219 (0x42) | Power-down mode; `v` freezes | ≈ 1 mA → 6 µA |
| `eyes` | JD eyes (0x50) | A wind-down first (owner: "an emote a few times indicating it is tired"): *tired*, *sleepy*, *tired*, *sleepy*, *asleep*, about 12 s, the reply's `wind` counting it down; then the emote engine off and all 18 LEDs dark, as `T:154` `"on":0`. A `T:154` emote or switch or a raw eyes command stops the wind-down and leaves them on. On: a wake-up, *sleepy*, *surprised*, *curious*, *happy*, about 9 s (the reply's `wake`), then auto emote with its idle clock restarted (it dozes after 2 min and sleeps after 5 min without driving, so after a long sleep it would otherwise go straight back to *asleep*). `"eyes":1` plays it also mid wind-down or with the eyes already lit. With the engine already off (a raw `T:147`/`148`/`153` picture) they go dark at once. The chip has no sleep mode; any eyes command lights them again. Not in the `off` lists: `T:1013` `on` says it | the LEDs' share, not measured ⚠️ |
| `tof` | SEN0628 | **Refused**: no low-power command is known in the DFRobot protocol. It ranges all the time (< 80 mA, the largest load on P1) | n/a |

While off, a sensor is never read: its own command replies `err` −7, the `T:152` poller skips it but keeps its interval
(switching it on resumes the reads), and `T:1001` and `T:1012` carry `off` with its key. The state is RAM only; a reset
switches everything on again (the OLED for its first minute).

**Tried on the unit (2026-12-20, ESP32 on USB power, test script over COM3).** With all six switched off at once
(`ok` 1) and back on (`ok` 1):
- `T:149`, `T:150` and `T:151` replied `"ok":0,"err":-7`, and the poller's read counts for amg, as and rad stayed put
  for 3 s at 200–1000 ms intervals. The ToF kept going.
- In `T:1001`, `r`/`p`/`y` and `v` stayed exactly the same, and `off` listed all six.
- `"tof":0` was refused (`fail:["tof"]`). Switching a sensor off again when it is already off answered `ok` 1.
- After switching on, the AMG8833 sent a full frame (thermistor 78.2 °F), the AS7341 read as before, the radar was
  running with a target, the IMU angles moved again and `v` changed. The poller counts rose again within 1 s.
- All 9 chips (0x0C, 0x2A, 0x30, 0x39, 0x3C, 0x42, 0x50, 0x69, 0x6B) answered the bus scan before, while off and after.

Not checked: the current each switch saves ⚠️ (nothing measured; the figures above are datasheet values), whether
the OLED goes dark (nobody was watching it) ⚠️, and a switch-on after a long sleep ⚠️ (this one lasted about 10 s).

**Eyes and sleep mode, tried on the unit (2026-12-20).** `"all":0` answered `ok` 1 with all seven at 0 and `T:1013`
`on` 0; `"eyes":0` again answered `ok`; `"all":1` brought all seven back (`T:1013` `on` 1, the AS7341 read again);
`"all":0,"ina":1` left only the INA219 on. The rover was left asleep and still was 8 s later (the Deck was
connected and did not relight the eyes). That the LEDs really went dark was seen by the owner only before this build,
with `T:154` `"on":0`, the same steps ⚠️.

**Wind-down, tried on the unit (2026-12-20).** Read back from `T:1013` every 0.3 s: *tired* at 0.1 s, *sleepy* 2.7 s,
*tired* 4.9 s, *sleepy* 7.4 s, *asleep* 9.6 s, dark (`on` 0) by 12.5 s; the `T:1015` reply said `wind` 12400. Woken
after: back to auto emote (*calm*, idle). `"eyes":1` at 3 s and a `T:154` *happy* at 2 s each stopped it, and the eyes
were still on 12–13 s later. How the emotes look while winding down was not watched ⚠️.

**Wake-up, tried on the unit (2026-12-20).** From dark: *sleepy* 0.1 s, *surprised* 2.2 s, *curious* 3.6 s, *happy*
6.2 s, then auto emote (*calm*, idle) at 9.0 s; the reply said `wake` 8900. The same with the eyes already lit and
mid wind-down; `"eyes":0` mid wake-up wound down to dark. That the restarted idle clock keeps it awake after a sleep
longer than 5 min was not tried ⚠️ (the tests ran soon after a reset).

## DFRobot HUSKYLENS 2 AI vision sensor (owned, part of the robot)

![HUSKYLENS 2](../../images/huskylens2/front-render.jpg)

**Complete capability reference (all 22 algorithms, the protocol, MCP/LLM, streaming, custom models, settings, and how each works at 20 cm): [huskylens2.md](huskylens2.md).**

A self-contained AI camera. All inference runs on its own 6 TOPS NPU, so it fits the thin-robot rule: the Zero only reads
small result packets (boxes, IDs, keypoints) and forwards them. Nothing heavy runs on the Zero.

Sources: [DFRobot product-2995](https://www.dfrobot.com/product-2995.html), [wiki SEN0638](https://wiki.dfrobot.com/sen0638/),
[DFRobot_HuskylensV2](https://github.com/DFRobot/DFRobot_HuskylensV2) (MIT; Arduino, PinPong and Raspberry Pi `smbus2`/pyserial libraries).
Protocol: [HUSKYLENS2_Protocol_V0.4.md](../../../hardware/datasheets/HUSKYLENS2_Protocol_V0.4.md).
CAD: `geometry/huskylens2/` (STEP and the bracket guide). Renders: `docs/images/huskylens2/`.

| Item | Value | Source |
|---|---|---|
| SKU / price | **SEN0638** (eMMC version), $89.90. SEN0638-TF is the TF-card version; KIT0222 is the Plus kit with a Wi-Fi 6 module and wide-angle camera | DFRobot |
| SoC | **Kendryte K230**, dual-core 1.6 GHz RISC-V, **6 TOPS** NPU | Product page |
| Memory | 1 GB LPDDR4, 8 GB eMMC, plus a microSD slot | Product page |
| Camera | **GalaxyCore GC2093**, 2 MP, 1/2.9", 60 fps. Swappable modules: microscope (SEN0683), manual focus 1–150 cm (SEN0728), 850 nm IR night vision (SEN0729). FOV is not published ⚠️ | Product page |
| Screen | 2.4" IPS capacitive touch, 640 × 480, fully laminated | Product page |
| Other I/O | Function button "A", RGB LED, 2 × fill LEDs, MEMS microphone, 1 W speaker | Product page, renders |
| Wireless | None built in. Optional slot-in 2.4 GHz Wi-Fi 6 module **TEL0191** ($7.90) | Product page |
| Algorithms | 22 built in (IDs 1–22), plus custom models at IDs 128–255. See [huskylens2.md](huskylens2.md). Built in: face recognition, object recognition (80 classes), object tracking, colour, classification (1000 classes), self-learning classifier, instance segmentation, hand (21 keypoints), pose (17 keypoints), licence plate, OCR, **line tracking**, emotion, eye gaze, orientation, **AprilTag**, QR, barcode, fall detection. The protocol also lists depth detection (ID 20) and auto-drive (21, 22). Up to 3 algorithms combined | Wiki, protocol |
| Custom models | YOLO (detection, classification, segmentation) → ONNX → DFRobot package generator (Windows) → install on the device | Wiki |
| LLM / MCP | MCP server for LLM clients; "Xiaozhi" voice agent with wake phrase "Hi Husky" (**needs online binding, so a cloud dependency**) | Product page, wiki, protocol 0x33–0x36 |
| Video out | USB-C (RNDIS network) or Wi-Fi module: **RTSP / WebRTC stream** | Wiki |
| Data interface | **Gravity PH2.0-4P, I²C or UART**, selected in System Settings → Protocol Type: **I²C (default)**, UART 9600 or 115200. Interface LED: blue = I²C, green = UART. Pinout from the silkscreen: **+, −, SCL/RX, SDA/TX** | Renders (`bottom-ports-render.jpg`) |
| I²C address | **0x50** (fixed, factory default). The host writes and reads 32-byte blocks at register 0 | Library `ProtocolV2.h`, `smbus2/dfrobot_huskylensv2.py` |
| UART | **115200** baud (library default) | Library |
| Protocol | Frame `0x55 0xAA CMD LEN DATA CHK`. KNOCK 0x00, GET_RESULT 0x01, SET_ALGORITHM 0x0A, LEARN 0x22, PHOTO 0x20, RECORD 0x2E. Firmware **≥ 1.4.2** needed by the library | Protocol V0.4 |
| Supply | 3.3–5 V, **1.5–3 W** (0.3–0.6 A at 5 V; about 0.9 A at 3.3 V) | Product page |
| Size / weight | **70 × 58 × 19 mm**, 90 g. Bottom tab with 2 holes; mounting bracket, raising bracket and M3 × 6 screws and nuts in the box | Product page, bracket guide |
| In the box | Power adapter board (PWR IN USB-C + Gravity), Gravity-4P 30 cm cable, dual PH2.0-4P 20 cm cable, brackets, screws | Bracket guide |
| Not published | Schematic, current profile, FOV, hole spacing, I²C logic level when powered at 5 V | ⚠️ measure |

### Integration on this robot (Orange Pi Zero 2W thin node)

| Decision | Choice | Why |
|---|---|---|
| Bus | **Zero add-on I²C bus `pi-i2c2`** (pin 27 SDA / pin 28 SCL) at **0x50** | No clash with 0x2A, 0x30, 0x39, 0x41 or 0x69. I²C keeps the Zero's UARTs and USB free. **Never `pi-i2c1`** (pins 3/5), and look up the `/dev/i2c-N` number first ([why](../../guides/orange-pi-setup.md#9-i²c-important-bus-conflict)) |
| Power | **5 V, not the Zero's 3.3 V rail** (up to 3 W). Feed the adapter board's USB-C PWR IN, or Gravity +, from the 5 V rail (header pin 2/4, General Driver MP8759, 5 A) | The 3.3 V rail can't supply about 0.9 A |
| Logic level ⚠️ | Before connecting SDA/SCL to the Zero (3.3 V logic), power the HUSKYLENS 2 at 5 V and **measure the idle SDA/SCL voltage**. 3.3 V: connect directly (GND, SCL, SDA only). Close to 5 V: fit a BSS138 level shifter | The K230 is a 3.3 V part, but the pull-up rail on the Gravity side isn't published |
| Mount | Front of the expansion plate on the included bracket, facing forward. Height and tilt TBD ⚠️. Alternative: on the pan-tilt for look-around | Line tracking and AprilTag want a downward tilt; people/object tracking wants level |
| Bus load | Poll results at 5–10 Hz. The bus is shared only with the UPS INA219, if that is wired to the Zero | It is a hardware bus on the Orange Pi; speed not tested ⚠️ |
| Role on the Zero | Read results, timestamp them, forward to the server. **No safety decisions** (the ToF does that) | Vision is not a safety sensor |
| Role on the server | Detections → ROS topics (e.g. `vision_msgs/Detection2DArray`). AprilTags for docking and relocalisation; person following; line following | Planning stays on the server |
| Video | Optional: the TEL0191 Wi-Fi module streams RTSP **straight to the server**, bypassing the Zero. The Orange Pi has no CSI camera input, so this is the first choice for video. Budget about 2–4 Mbit/s of 2.4 GHz airtime | Keeps the Zero's CPU free |

## Optional (mount on the expansion plate)

| Sensor | Interface | Notes |
|---|---|---|
| **LDROBOT D500 / STL-19P (chosen)** | Same port and protocol as the LD19 | See [d500-lidar.md](d500-lidar.md): CAD mount on the roof or the plate |
| LDROBOT LD19 dTOF LiDAR | Driver-board LiDAR port (PH2.0 4P ↔ ZH1.5 4P cable), host reads via the LiDAR USB-C at **230400** | ROS 2: `ldlidar_stl_ros2`, `ros2 launch ldlidar_stl_ros2 ld19.launch.py`, topic `/scan` |
| STL-27L LiDAR | Same | Higher range |
| RPLidar C1 | Host USB | Used by `waver_ros` |
| USB camera (IMX335 5 MP) | Host USB | Vendor recommendation |
| Pi CSI camera (IMX219) | Pi | `waver_ros` |
| Pan-tilt camera | Bus servos (IDs 1 tilt / 2 pan) + host camera | `T:133` |

## Not present

- **Wheel encoders**: none. See the [BOM upgrades](../../bom.md#5-upgrade-suggestions).
