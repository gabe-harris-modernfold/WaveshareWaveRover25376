# Project decisions

| Date | Decision | Rationale | Implications |
|---|---|---|---|
| 2026-12-15 | **Host computer: Raspberry Pi only (no Jetson for now).** Pi model (4B vs 5) TBD | Simpler power (the driver board's 5 V/5 A buck can carry a Pi), lower mass for the weak N20 drivetrain, vendor-tested hosts | Docs, configs and ROS defaults target the Pi. Jetson notes stay as reference only. See [Raspberry Pi setup](../guides/raspberry-pi-setup.md) |
