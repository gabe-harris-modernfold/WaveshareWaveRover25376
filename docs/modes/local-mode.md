# Local mode

Control the rover directly from Python, without ROS. Runs on a laptop (USB-C or WiFi) or on the
mounted host computer (40-pin UART).

```
 local/*.py ──► core/wave_rover (Rover) ──► SerialTransport (115200) ─┐
                                        └─► HttpTransport (/js?json=) ─┴─► ESP32
```

## Setup

```powershell
pip install -e core            # installs wave_rover + pyserial
```

## Tools

| Script | Purpose |
|---|---|
| `local/cli.py` | Send one JSON command, or `--listen` to print all feedback |
| `local/teleop_keyboard.py` | WASD driving with keep-alive; space = stop |
| `local/teleop_gamepad.py` | Gamepad driving with a deadman button, for the Steam Deck: [guide](../guides/steam-deck-teleop.md) |
| `local/tof_spin.py` | `--spin`: **turns the rover** once on the spot (gyro-held, 40 °/s) and builds the all-round cloud: [guide](../guides/tof-point-clouds.md#making-a-spin-cloud) |
| `local/tof_cloud.py` | Point clouds from the front ToF (`frame`, `stack`, `grab` after a scan spin, `replay`); reads only: [guide](../guides/tof-point-clouds.md) |

```powershell
python local/cli.py --serial COM5 '{"T":126}'
python local/cli.py --serial COM5 --listen
python local/teleop_keyboard.py --http 192.168.4.1
```

Defaults live in `local/config/rover.yaml` (port, rates, kinematics calibration).

## Behavior

- `Rover` sends motion commands at `keepalive_hz` (default 5 Hz) to beat the 3 s firmware watchdog.
- `Rover.stop()` and exiting the context manager always send `{"T":1,"L":0,"R":0}`.
