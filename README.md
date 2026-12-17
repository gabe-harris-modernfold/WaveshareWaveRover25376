# Waveshare WAVE ROVER

Software, documentation, schematics and CAD for the [Waveshare WAVE ROVER](https://www.waveshare.com/wiki/WAVE_ROVER):
a full-metal 4WD skid-steer robot chassis driven by an ESP32 "General Driver for Robots" board.

The repository has two goals:

1. **Run the robot** in two operating modes that share one protocol library:
   - **Local mode**: Python on a laptop or host talks to the ESP32 directly over USB/UART or WiFi (HTTP). No ROS.
   - **ROS mode**: a ROS 2 workspace (driver, URDF, bringup) exposing `/cmd_vel`, `/imu/data`, `/battery_state`.
2. **Be a complete AI context** for the machine: every subsystem is documented from vendor wikis, schematics,
   firmware source, CAD and community field reports, so an AI assistant (start at [CLAUDE.md](CLAUDE.md)) can reason about it accurately.

![WAVE ROVER](docs/images/wave-rover/WAVE-ROVER-details-1.jpg)

## Layout

```
.
├── CLAUDE.md                 # AI entry point: reading order and gotchas
├── docs/
│   ├── ai-context/           # overview, master spec (sourced), open questions
│   ├── subsystems/           # chassis, drivetrain, power, controller, sensors, communication, host, firmware, payloads
│   ├── modes/                # local mode vs ROS mode
│   ├── guides/               # first power-on checklist, Arduino IDE setup, ...
│   ├── related-products/     # RaspRover (same chassis + Pi + encoders)
│   ├── references/           # all links, community field review
│   ├── images/               # vendor product photos (indexed)
│   ├── bom.md                # bill of materials, connectors, upgrades
│   └── known-issues.md
├── hardware/schematics/      # vendor schematic PDFs + Markdown transcriptions
├── geometry/                 # DXF/PDF drawings, STL/STEP/F3Z models (LFS), dimensions.md
├── reference/vendor-code/    # pristine vendor firmware v0.9 + demos
├── core/wave_rover/          # shared Python library: JSON commands, transports, kinematics
├── local/                    # local-mode apps (CLI, keyboard teleop)
├── ros/src/                  # ROS 2: wave_rover_driver, wave_rover_description, wave_rover_bringup
├── firmware/                 # custom ESP32 firmware work
└── tools/                    # helper scripts
```

## Quick start

> Clone with LFS: `git lfs install`, then `git clone ...`

**Local mode** (see [docs/modes/local-mode.md](docs/modes/local-mode.md)):

```powershell
pip install -e core
python local/cli.py --serial COM5 '{"T":130}'
python local/teleop_keyboard.py --serial COM5          # or --http 192.168.4.1
```

**Architecture:** Pi Zero 2 W thin node on the robot, deep processing on an off-robot server ([docs/project/architecture.md](docs/project/architecture.md)).

**ROS mode**, ROS 2 Jazzy on the server (see [docs/modes/ros-mode.md](docs/modes/ros-mode.md)):

```bash
cd ros && pip install -e ../core && colcon build --symlink-install && source install/setup.bash
ros2 launch wave_rover_bringup bringup.launch.py port:=/dev/ttyUSB0
```

## Key specs

| | |
|---|---|
| Size / mass | 194 × 168 × 100 mm, 860 g, 2 mm 5052 Al |
| Drive | 4 × N20 12 V (no encoders), skid steer, wheel Ø 80 mm, track 125 mm, wheelbase 97 mm |
| Speed / payload | ~0.85 m/s real (1.25 claimed) / 0.8 kg |
| Power | 3S 18650 UPS, 12.6 V 2 A charger |
| Controller | ESP32-WROOM-32UE, TB6612FNG, QMI8658C + AK09918C, INA219, OLED |
| Interfaces | JSON over USB/UART 115200, HTTP, ESP-NOW; 40-pin host header; LiDAR passthrough |

Full table: [docs/ai-context/robot-spec.md](docs/ai-context/robot-spec.md).

## License note

Code in `core/`, `local/`, `ros/` is project code. `reference/vendor-code/` is Waveshare's (firmware GPL-3.0). Images,
schematics and CAD are © Waveshare, kept for private reference.
