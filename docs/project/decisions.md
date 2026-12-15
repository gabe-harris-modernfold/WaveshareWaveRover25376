# Project decisions

| Date | Decision | Rationale | Implications |
|---|---|---|---|
| 2026-12-15 | **Host computer: Raspberry Pi only (no Jetson for now).** | Simpler power (the driver board's 5 V/5 A buck can carry a Pi), lower mass for the weak N20 drivetrain, vendor-tested hosts | Docs, configs and ROS defaults target the Pi. Jetson notes stay as reference only. See [Raspberry Pi setup](../guides/raspberry-pi-setup.md) |
| 2026-12-15 | **Pi model: Raspberry Pi 5** (4 GB+) | Headroom for ROS 2 + LiDAR SLAM / Nav2; vendor-tested | Ubuntu 24.04 + ROS 2 Jazzy; GPIO UART `/dev/ttyAMA0`; Pi 5 power settings in the [Pi guide](../guides/raspberry-pi-setup.md) §3 |
