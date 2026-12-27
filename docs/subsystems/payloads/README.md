# Payloads and accessories

| Payload | Connect | Enable / control |
|---|---|---|
| 2-DOF pan-tilt (bus servos ID 2 pan, ID 1 tilt) | ST3215 bus port | `{"T":4,"cmd":2}` then `{"T":133,"X":pan,"Y":tilt,"SPD":0,"ACC":0}`. X −180..180, Y −30..90. Steady mode `T:137` |
| RoArm-M2-S arm (servo IDs 11–15) | ST3215 bus port | `{"T":4,"cmd":1}` then arm commands `T:100–125`. Top-heavy: limit acceleration |
| ST3215 servos | Bus port, daisy-chained | 1 Mbaud. ID with `T:501`, middle with `T:502` |
| Small PWM servo | GPIO 4 header | WP90-class only |
| Lights | GPIO 4 / 5 (raw 3.3 V PWM on the General Driver; 12 V MOSFET outputs only on the ROS Driver board) | `{"T":132,"IO4":0-255,"IO5":0-255}` (ignored by the project firmware from 2026-12-22: the [motor card](../drivetrain/motor-card.md) uses both pins) |
| LD19 / STL-27L LiDAR | LiDAR port → LiDAR USB-C → host | See [sensors](../sensors/README.md) |
| Camera | Host USB / CSI | n/a |
| 4G/5G module | Host | Mentioned for RaspRover |
| UNIHIKER K10 + DFR1216 (owned) | Wi-Fi / ESP-NOW, or UART on K10 P0/P1 (never the rover's I²C) | Role undecided. See [unihiker-k10.md](unihiker-k10.md) |
| DFRobot DFR0760 speech synthesis module (owned) | ESP32 I²C (P1), 0x40, I²C mode, 3.3 V | On the bus since 2026-12-21, not mounted. Project firmware: `{"T":159,"say":"…"}`. See [bom](../../bom.md) |
| EZ-Robot JD RGB Eyes (planned, not owned) | I²C, 3.3 V, default 0x50 (clashes with HUSKYLENS 2 on the Zero's add-on bus) | Emote face. See [jd-rgb-eyes.md](jd-rgb-eyes.md) |

The WAVE ROVER wiki gives `T:4` gimbal as `cmd:3`. Firmware source and the RaspRover docs use **2**. Trust the source.
