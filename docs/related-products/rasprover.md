# RaspRover (sibling product)

[RaspRover wiki](https://www.waveshare.com/wiki/RaspRover). An open-source 4WD AI robot built on the **same 2 mm aluminium
chassis** as the WAVE ROVER, with a Raspberry Pi 4B/5 host and **N20 encoder motors with closed-loop PID**. Its
documentation, software (`ugv_rpi`) and 3D models are the most complete reference for a "WAVE ROVER + Pi" build.

## Differences from the WAVE ROVER

| Item | WAVE ROVER | RaspRover |
|---|---|---|
| Motors | 4 × N20, no encoders | 4 × N20 **with encoders**, closed-loop |
| Max speed | 1.25 m/s claimed (~0.85 real) | **0.65 m/s** |
| Driver board | General Driver for Robots | **ROS Driver for Robots** (schematic in `hardware/schematics/`) |
| Firmware | `ugv_base_general` v0.9, mainType 1 | `ROS_Driver` / `ugv_base_ros`. `T:1` L/R are **m/s** (closed loop) |
| Host | Optional | Pi 4B (CSI camera) or Pi 5 (USB camera) |
| Firmware constants (mainType 1 in UGV code) | WHEEL_D 0.080, TRACK_WIDTH 0.125 | ONE_CIRCLE_PLUSES 2100 (encoder counts / wheel rev) |

## Host software (ugv_rpi / ugv_pt_rpi)

| Item | Value |
|---|---|
| OS image | Raspberry Pi OS Bookworm. Username and password **must be `ws`** |
| Web UI | Flask + SocketIO on **:5000** (`/send_command`, `/video_feed`, WebSocket `/json`, `/ctrl` at ~10 Hz) |
| JupyterLab | **:8888**, tutorials 01–30 (motion, OLED, feedback, OpenCV, MediaPipe, TTS, line following…) |
| Hotspot | AccessPopup, SSID `AccessPopup`, password `1234567890`, IP 192.168.50.5 |
| Serial | Pi 5 `/dev/ttyAMA0`, Pi 4 `/dev/serial0`, 115200 |
| Config | `config.yaml`: audio_config, base_config (module_type), sbc_config, args_config (max_speed, slow_speed…), cv, cmd_config, code, fb |
| Boot commands (`cmd_on_boot`) | `{"T":142,"cmd":50}` · `{"T":131,"cmd":1}` · `{"T":143,"cmd":0}` · `{"T":4,"cmd":2}` · `{"T":300,"mode":0,"mac":"EF:EF:EF:EF:EF:EF"}` · ESP-NOW broadcast peer |
| OLED (host-driven) | `E:` eth IP · `W:` WiFi IP · `F/J:5000/8888` · mode / uptime / RSSI |
| WiFi tools | `AccessPopup/installconfig.sh`, `sudo accesspopup -a` (AP) / `sudo accesspopup` (STA), `nmcli` |

## Notices (apply to the WAVE ROVER too)

- Not waterproof. Avoid severe impact.
- **Do not hand-rotate the wheels**: it can damage the high-reduction gearboxes.
- Elevate the rover before running motion code.
- Reversed-cell LED: do not charge.

## Resources (models in `geometry/rasprover-reference/`)

| Resource | URL |
|---|---|
| 3D (PI4B AI Kit), DXF / PDF / Fusion | https://files.waveshare.com/wiki/RaspRover/RaspRover_PI4B_AI_Kit_3D.zip |
| 3D (PT PI4B AI Kit) | https://files.waveshare.com/wiki/RaspRover/RaspRover_PT_PI4B_AI_Kit_3D.zip |
| STEP (PI4B / PT) | https://files.waveshare.com/wiki/RaspRover/RaspRover_PI4B_AI_Kit_step.zip · https://files.waveshare.com/wiki/RaspRover/RaspRover_PT_PI4B_AI_Kit_step.zip |
| ROS Driver schematic | https://files.waveshare.com/wiki/RaspRover/ROS_Driver_for_Robots.pdf |
| Sub-controller demo | https://files.waveshare.com/wiki/RaspRover/ROS_Driver.zip |
| Factory flash | https://files.waveshare.com/wiki/RaspRover/RaspRoverFACTORY-260706.zip |
| Pi image | Google Drive link on the wiki |
| Host code | https://github.com/waveshareteam/ugv_rpi |
