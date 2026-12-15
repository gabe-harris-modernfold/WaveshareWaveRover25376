# Open questions

Facts still unknown or contradictory. Resolve by measurement or experiment, update [robot-spec.md](robot-spec.md) and the
subsystem doc, then delete the row.

| # | Question | Why it matters | How to resolve |
|---|---|---|---|
| 1 | Motor no-load rpm on this unit (66 vs 200) and gear ratio | Speed model | Elevate, `T:1` 0.5, measure rpm |
| 2 | Real `max_wheel_speed` and deadband on target floors | Kinematics params | Timed runs ([drivetrain calibration](../subsystems/drivetrain/README.md#calibration-procedure-to-do-on-your-unit)) |
| 3 | Effective skid-steer track width | Accurate turning | Spin test with IMU `gz` |
| 4 | Ground clearance; plate height; IMU pose in `base_link` | URDF, Nav2 footprint | Measure |
| 5 | `T:1002` accel/gyro units (mg? m/s²? °/s? rad/s?) | ROS IMU scaling | Log at rest (az ≈ 1 g) and during a known rotation |
| 6 | Is the BMP280 populated on this board? | Extra sensor | `i2cdetect` / inspect |
| 7 | USB bridge on your revision (schematic: CP2102N; one community report says CH340) | udev rules | `lsusb` |
| 8 | Connector housings not printed on the General Driver schematic (power H1, motors, servo H5/H6, I²C, P3) | BOM / cables | Inspect board (ROS Driver prints PH2.0 / 5264 2.5 mm / XH2.54) |
| 9 | Which motor port(s) carry the second motor of each pair (2P + 6P, or a Y-harness) | Rewiring / encoder upgrade | Inspect harness |
| 11 | Firmware version actually on the unit (v0.9 vs newer upstream) | Command differences | OLED at boot; `{"T":600}` boot text |
