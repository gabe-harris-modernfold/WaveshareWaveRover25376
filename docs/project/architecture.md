# System architecture: thin robot, heavy server

> **Key design decision (2026-12-15):** the robot carries only a **Raspberry Pi Zero 2 W**. It does I/O,
> safety and streaming. **All deep processing runs on an off-robot server.** See [decisions](decisions.md).

## Split of responsibilities

```
┌──────────────────────── ROBOT (battery) ────────────────────────┐      Wi-Fi 2.4 GHz      ┌──────────── SERVER (mains) ────────────┐
│ ESP32 General Driver (firmware v0.9)                            │                         │ ROS 2 Jazzy (or plain Python)          │
│  • motor PWM, IMU fusion, INA219, OLED, 3 s heartbeat failsafe  │                         │  • wave_rover_driver (via bridge)      │
│  • P1 I²C: SEN0628 8×8 ToF safety stop, JD RGB eyes (custom FW) │                         │                                        │
│        ▲ UART0 115200 JSON (40-pin GPIO14/15)                   │                         │  • slam_toolbox / Nav2 / AMCL          │
│ Pi Zero 2 W  "rover node"                                       │  commands, cmd_vel  ◀── │  • robot_localization (IMU + scan)     │
│  • serial ↔ network bridge                                      │  telemetry, IMU     ──▶ │  • vision / ML, mapping, planning      │
│  • LD19 LiDAR reader (USB OTG → CP2102N #2, 230400)             │  LiDAR scans        ──▶ │  • RViz / Foxglove / web UI, logging   │
│  • camera H.264 hardware encode (CSI)                           │
│  • AMG8833 thermal + AS7341 spectral: read & forward (bus 3)    │
│  • C4001 radars: SEN0610 (bus 3) / SEN0609 OUT → GPIO17         │  video (H.264)      ──▶ │                                        │
│  • HUSKYLENS 2: on-device AI results (I²C bus 3, 0x50)          │  detections         ──▶ │                                        │
│  • link-loss watchdog → stop motors                             │                         │                                        │
│  • low-battery shutdown                                         │                         │                                        │
└─────────────────────────────────────────────────────────────────┘                         └────────────────────────────────────────┘
```

| Layer | Runs on | Must keep working if Wi-Fi drops? |
|---|---|---|
| Motor PWM, IMU fusion, heartbeat stop | ESP32 | ✅ (already in firmware: stops 3 s after the last motion command; set `T:136` to ~1000 ms) |
| Link watchdog, battery shutdown, sensor reading, encoding | Zero 2 W | ✅ (stop motors within ~0.5 s of losing the server) |
| Odometry/SLAM, navigation, perception, UI | Server | ❌ (robot stops safely) |

## On-robot node (Zero 2 W): design rules

1. **Small:** 512 MB RAM total. Raspberry Pi OS Lite 64-bit (Bookworm). No desktop, no ROS build on the robot.
2. **Forward, don't process:** pass sensor data through with timestamps. No mapping, filtering or ML.
3. **Safety is local:** the watchdog and the ESP32 heartbeat stop the robot without the server.
4. **Stateless:** the server can restart without reconfiguring the robot. On reconnect the node re-sends the start-up sequence (`T:143`, `T:605`, `T:131`, `T:142`, `T:136`).

## Link options (decide during implementation)

| Option | How | Pros | Cons |
|---|---|---|---|
| **A. Thin bridge, no ROS on the robot (recommended default)** | Zero runs a small Python service built on `core/` (serial JSON ↔ TCP/WebSocket, LiDAR packets ↔ UDP, video ↔ RTSP/WebRTC). Server-side ROS 2 node turns it into topics | Lowest RAM/CPU. No DDS over Wi-Fi. Robot and server ROS versions are independent | Custom protocol to maintain |
| B. ROS 2 on the robot | Zero runs `wave_rover_driver` + `ldlidar` nodes on Ubuntu 24.04 / Jazzy, using `rmw_zenoh` (Wi-Fi-friendly) or Cyclone DDS with unicast peers | Standard ROS graph end to end | ROS 2 + DDS uses ~200–300 MB of 512 MB. DDS discovery over Wi-Fi is fragile |
| C. ESP32 Wi-Fi direct | Server sends HTTP `/js?json=` straight to the ESP32 (no Pi) | No Pi at all for motion | No LiDAR or camera (they need a host). HTTP polling latency |

## Bandwidth budget (2.4 GHz 802.11n, 1 stream: plan for ~10–20 Mbit/s real)

| Stream | Rate |
|---|---|
| Commands + `T:1001`/`T:1002` telemetry @ 20–50 Hz | < 0.1 Mbit/s |
| LD19 raw packets (230400 baud) | ≈ 0.2 Mbit/s |
| Camera 640×480 H.264 @ 15–30 fps (hardware encoder) | 1–3 Mbit/s |
| **Total** | **≈ 2–4 Mbit/s** (comfortable) |

## Latency and control

- Server control loops (Nav2 controller) at 10–20 Hz tolerate typical Wi-Fi jitter (5–50 ms). Expect occasional 100–300 ms spikes, so cap speed for autonomy (e.g. 0.3–0.4 m/s).
- Timestamp sensor data on the Zero (chrony synced to the server), not on arrival at the server.
- No wheel encoders, so odometry comes from LiDAR scan matching (server) fused with the IMU. Nav2 must not assume wheel odometry.

## Open items

| Item | Status |
|---|---|
| Server hardware / OS / GPU | TBD |
| Link option A vs B | Default A. Confirm when implementing |
| Wi-Fi infrastructure (AP vs ESP32's own AP) | TBD. Zero and server on the same LAN. The ESP32 AP is not suitable for the server |
| Measured link latency / dropout behaviour | ⚠️ **unmeasured. Wi-Fi range from inside the house and on the patio is UNKNOWN** ([open question 24](../ai-context/open-questions.md)) |
| Role of the owned UNIHIKER K10 + DFR1216 | TBD. Recommended: handheld ESP-NOW remote and e-stop (link-independent). Alternative: robot HMI/face. See [K10](../subsystems/payloads/unihiker-k10.md) |
