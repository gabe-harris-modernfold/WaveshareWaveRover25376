# Known issues and fixes

Consolidated from the [community field review](references/community-field-review.md) §10, the firmware source, and the vendor wikis.

| Issue | Cause | Fix / workaround |
|---|---|---|
| Can't find the WiFi password | No printed docs | AP `UGV` / `12345678`, http://192.168.4.1 |
| Motion stops after 3 s | Firmware heartbeat | Stream `T:1` at ≥ 2–5 Hz, or change `T:136` |
| Won't rotate at small commands (Nav2 stuck) | Skid-steer scrub plus deadband (~0.18) | Higher angular minimums. RPP: `max_angular_accel 200`, `rotate_to_heading_angular_vel 10` |
| Won't turn with payload | Stall torque 0.7 kg·cm | Reduce mass, lower the CG, fit higher-torque or encoder motors |
| Stalls on carpet / below full throttle with a Jetson | Same | Lighter host; smooth floors |
| Robot veers | Motor mismatch | `{"T":138,"L":0.98,"R":1}` then `{"T":140}` |
| Gyro `gz` shows lone ±16 dps spikes while parked (about 1 sample in 20 at 10 Hz polling, 2026-12-20) | ±16 dps = 256 LSB at ±2048 dps: a high byte changing between the two bytes of `readWord_reg` ⚠️ not proved; the fused yaw takes them in | The Rover Deck's link filters them near rest (`deck/gyro_filter.py`, also used by the trial replay; the tracker also needs two distinct gyro samples before it counts a turn); the trial scorer uses `human_trials.despike_gz`. **Fixed in the project build of 2026-12-22** (sample locking, one read per sample): 0 spikes in 400 parked reads, was 16 (`gy`) and 10 (`gz`); see [diagnostics](subsystems/firmware/diagnostics.md#imu-sample-locking). The Deck filters stay in place and are harmless |
| OLED stuck on "starting...", `T:145` finds 0 devices, IMU `null`, `v` 0; the rover still boots (about 17 s) and answers on Wi-Fi | The DFR0760 speech module's I2C/UART switch got knocked to UART (owner, 2026-12-22). One module in UART mode silences the whole ESP32 I²C bus, on-board chips included; probably its TX holds a bus line high ⚠️ not measured. The OLED just keeps its last frame | Set the switch to I2C and power-cycle the rover (a reset alone does not cut the modules' power). It gets knocked easily: fix it in place, e.g. with tape |
| 40-pin UART garbled or one-way | Host console on UART (on by default on the Orange Pi Zero 2W and Raspberry Pi), baud / framing, shared UART0 | Disable the console; use USB-C CP2102; Jetson: enable RTS/CTS or use USB |
| UPS squeal / 5 V latches off with a Jetson | SY8286 5 V overload | Power the Jetson from the battery rail; pull the cells to reset |
| Rover only runs while charging | Protection tripped / dead cell | Measure the cells; press BOOT; replace the cell |
| No output after inserting cells | Protection IC asleep | Press BOOT on the UPS |
| Cells are hard to reach | The UPS hangs in the tub with the cells facing the bottom plate, and the motors are clamped to that plate | Take off the bottom plate; it comes away with the motors and wheels and swings aside on the motor leads. Charge in place through the DC jack ([power](subsystems/power/README.md#mounting-in-the-chassis)) |
| No CP210x port on Windows | Driver | Install the Silicon Labs VCP driver |
| Web UI gone after a custom upload | Firmware overwritten | Flash the factory image |
| `ledcSetup` compile error | ESP32 core 3.x | Use core 2.0.11 |
| INA219 voltage low | ~0.65 V input drop | Offset the thresholds |
| A gyro axis reads tens of °/s while parked, and the fused roll or pitch is several degrees off, until the next restart (seen 2026-12-28: `gx` −33.8 °/s, roll 8° off) | The firmware takes the gyro and accelerometer offsets once, in the first 1.5 s after power-on (`QMI8658.cpp` `autoOffsets`); the rover was being moved then | Switch it on standing still and level, or restart it there. Rover Console's FUSION page flags it (GYRO AT REST) and still finds the offset. Confirmed 2026-12-28: after a restart standing still the gyro read 0.00 / 0.21 / 0.03 °/s and roll 0.05° |
| Yaw drift | Mahony yaw with uncalibrated gyro / mag | `T:127` calibration; fuse raw IMU externally; LiDAR odometry |
| Wheels driven backwards in linorobot2 | Pin order | Motor 1 = 17/21, motor 2 = 23/22, IN-A forward |
| Cells don't fit | Protected cells are too long | Flat-top unprotected ~65 mm cells |
| Wheels loose / motor DOA | QC | Blue thread-locker on the hex coupler's grub screw and the hub screw; RMA |
| Wheel hard to remove | The hub cap screw and the coupler grub screw are very tight from the factory (thread-locker likely ⚠️) | Hold the wheel or coupler with pliers, use a well-fitting hex key, and turn slowly so the small sockets don't strip. Re-lock with blue thread-locker, not red |
| Gimbal not responding | Wrong module code | `{"T":4,"cmd":2}` (not 3 as on the WR wiki) |
| Wiki errors | Vendor | Serial demo usage line repeats the HTTP command; motor table contradicts itself; FAQ runtime blank |
