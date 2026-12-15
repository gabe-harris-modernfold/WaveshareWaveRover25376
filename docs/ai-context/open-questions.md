# Open questions

Facts still unknown or contradictory. Resolve by measurement or experiment, update [robot-spec.md](robot-spec.md) and the
subsystem doc, then delete the row.

| # | Question | Why it matters | How to resolve |
|---|---|---|---|
| 1 | Motor no-load rpm on this unit (66 vs 200) and gear ratio | Speed model | Elevate, `T:1` 0.5, measure rpm |
| 2 | Real `max_wheel_speed` and deadband on target floors | Kinematics params | Timed runs ([drivetrain calibration](../subsystems/drivetrain/README.md#calibration-procedure-to-do-on-your-unit)) |
| 3 | Effective skid-steer track width | Accurate turning | Spin test with IMU `gz`. Candidates: 0.125 m (firmware), 0.1307 m (CAD-derived in [waver](https://github.com/GGomezMorales/waver) `util.xacro:67`, unverified), 0.1299 m (wheel centres in the vendor STL, see [`cad/`](../../cad/README.md)) |
| 4 | Expansion-plate height; IMU pose in `base_link` (ground clearance is 33.7 mm, vendor drawing + STL) | URDF, Nav2 footprint | Measure |
| 5 | `T:1002` accel/gyro units (mg? m/s²? °/s? rad/s?) | ROS IMU scaling | Log at rest (az ≈ 1 g) and during a known rotation |
| 6 | Is the BMP280 populated on this board? | Extra sensor | `i2cdetect` / inspect |
| 7 | USB bridge on your revision (schematic: CP2102N; one community report says CH340) | udev rules | `lsusb` |
| 8 | Connector housings not printed on the General Driver schematic (power H1, motors, servo H5/H6, I²C, P3) | BOM / cables | Inspect board (ROS Driver prints PH2.0 / 5264 2.5 mm / XH2.54) |
| 9 | Which motor port(s) carry the second motor of each pair (2P + 6P, or a Y-harness) | Rewiring / encoder upgrade | Inspect harness |
| 11 | Firmware version actually on the unit (v0.9 vs newer upstream) | Command differences | OLED at boot; `{"T":600}` boot text |
| 12 | What `T:1001` `L`/`R` actually report while driving (source says ≈ 0) | Feedback parsing in `core` / ROS driver | Stream `T:131 cmd:1` while sending `T:1` 0.3; log |
| 13 | Does `{"T":136,"cmd":-1}` really disable the stop (firmware defect F1)? | Safety | On stands only: set -1, send one `T:1` 0.1, wait 5 s; then restore 3000 |
| 14 | Does the board accept 1 000 000 baud (used by antlassagne/ros2-wave-rover) or only 115200? | Driver compatibility | Try both with `{"T":130}` |
| 15 | HUSKYLENS 2 SDA/SCL idle voltage when powered at 5 V (3.3 V or 5 V?) | Safe direct connection to the Pi's GPIO4/5 | Power at 5 V, measure SDA/SCL to GND with nothing connected |
| 16 | HUSKYLENS 2 mount pose (height, tilt) and camera FOV | URDF `camera` frame, tracking geometry | Measure after mounting; FOV from a known-width target |
| 17 | Bus 3 throughput with SEN0628 + HUSKYLENS 2 + AMG8833 + AS7341 + SEN0610 polled together | Safety ToF latency | Time each read on the Zero; drop poll rates if the ToF misses 15 Hz |
| 18 | Are inline INA219 motor-lead readings clean at the stock 100 kHz PWM and in short brake? Rated/stall current per motor on this unit | Per-motor current sensing thresholds ([current-sensing](../subsystems/drivetrain/current-sensing.md)) | Fit one INA219 in a motor lead; compare against a bench meter at `T:1` 0.1–0.5 and with the wheel held |
