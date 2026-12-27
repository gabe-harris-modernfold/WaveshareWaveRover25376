# WAVE ROVER: one-page overview

**What it is:** Waveshare's $90, 860 g, 194 × 168 × 100 mm, 2 mm-aluminium **4WD skid-steer** chassis (SKU 25376).
Four GF12-N20 12 V gear motors (**no encoders**), driven open-loop by a TB6612FNG on an **ESP32 "General Driver for
Robots"** board, powered by a **3S 18650 UPS Module**. Controlled by JSON (`{"T":1,"L":0.3,"R":0.3}`) over USB / UART at
115200, HTTP over WiFi (AP `UGV` / `12345678` @ 192.168.4.1), or ESP-NOW. This project uses a **Orange Pi Zero 2W thin node + off-robot server** ([architecture](../project/architecture.md)). A Raspberry Pi or Jetson can sit on the
expansion plate and talk to the ESP32 over the 40-pin UART or USB.

## Subsystems

| Subsystem | Essentials | Doc |
|---|---|---|
| Chassis | 5052 Al 2 mm, 80 × 42.5 mm tyres, wheelbase 97 mm, track 125 mm, payload 0.8 kg | [chassis](../subsystems/chassis/README.md) |
| Drivetrain | 4 × N20 ("200 rpm"), stall 0.7 kg·cm, PWM = T:1 × 512, ~0.85 m/s real | [drivetrain](../subsystems/drivetrain/README.md) |
| Power | 3S 18650 (9–12.6 V), 12.6 V 2 A charge, SY8286 5 V 5 A, INA219 0x42 | [power](../subsystems/power/README.md) |
| Controller | ESP32-WROOM-32UE, TB6612FNG, 2 × CP2102, OLED, microSD, servo bus | [controller](../subsystems/controller/README.md) |
| Sensors | QMI8658C + AK09918C IMU (yaw poor), INA219; planned D500 (STL-19P) LiDAR, [d500](../subsystems/sensors/d500-lidar.md) | [sensors](../subsystems/sensors/README.md) |
| Communication | JSON `T` codes; feedback `T:1001` / `T:1002`; 3 s heartbeat | [communication](../subsystems/communication/README.md), [commands](../subsystems/communication/json-command-set.md) |
| Host | Project: Orange Pi Zero 2W on the 40-pin header (on order). Vendor-tested: Pi 4B / 5 upside down on it; Jetson needs care | [host-computer](../subsystems/host-computer/README.md) |
| Firmware | Arduino `ugv_base_general` v0.9, core 2.0.11, mainType 1 | [firmware](../subsystems/firmware/README.md) |
| Payloads | Pan-tilt, RoArm-M2, lights on IO4 / IO5 | [payloads](../subsystems/payloads/README.md) |

## Control data flow

```
 Local mode:  Python (core/wave_rover) ──USB/UART JSON or HTTP──► ESP32 ──LEDC PWM──► TB6612FNG ──► 4 × N20
 ROS mode:    Nav2/teleop ─/cmd_vel─► wave_rover_driver ─(core)─► ESP32 ...
              ESP32 ─T:1001 / T:1002─► driver ─► /imu/data, /battery_state, /wave_rover/raw
              LD19 ─LiDAR USB-C (CP2102 @230400)─► host ─► /scan ─► rf2o / slam_toolbox ─► odometry
```

## The ten facts that matter most

1. No encoders → no wheel odometry. Use LiDAR / visual odometry. Encoder N20 upgrade is possible (2 ports).
2. `T:1` ±0.5 = ±100 % PWM, not m/s. `T:13` works only as an open-loop approximation.
3. Firmware heartbeat stops the motors after 3 s without motion commands.
4. Real top speed ≈ 0.85 m/s. The 1.25 m/s claim is unsupported.
5. Weak motors: won't spin in place with heavy payloads; deadband ~0.05 straight / ~0.18 spin.
6. IMU yaw is unreliable. Roll and pitch are fine.
7. Use USB-C serial rather than the 40-pin UART if it misbehaves; disable the host's serial console.
8. UPS 5 V cannot carry a Jetson. Power big hosts from the battery rail.
9. "7800 mAh" is 3 cells summed; the pack is ~2600–3500 mAh at 11.1 V.
10. Gimbal module code is `T:4 cmd:2` (firmware), not 3 (wiki).

More: [robot-spec.md](robot-spec.md) · [bom.md](../bom.md) · [known-issues.md](../known-issues.md) · [community field review](../references/community-field-review.md).
