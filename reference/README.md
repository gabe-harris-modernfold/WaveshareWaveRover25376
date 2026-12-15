# reference/

Unmodified vendor code, kept for AI context and as a baseline. Do not edit it: copy it into `firmware/` to modify.

| Path | Origin | What |
|---|---|---|
| `vendor-code/WAVE_ROVER_V0.9_firmware/` | `WAVE_ROVER_demo.zip` | **Stock ESP32 firmware v0.9** (Arduino) + prebuilt `.bin` (elf/map removed). GPL-3.0 (Waveshare `ugv_base_general` lineage) |
| `vendor-code/DCGM-N20_SpeedLoopCtrl/` | `SpeedLoopCtrl.rar` | Encoder N20 PID speed-loop demo |
| `vendor-code/9DOF_IMU_demo/` | `9DOF_Demo.zip` | QMI8658 / AK09918 driver + Mahony demo |
| `vendor-code/INA219_demo/` | `INA219.zip` | INA219 demo sketch |
| `vendor-code/python_demos/` | `Serial_simple_ctrl.zip`, `Http_simple_ctrl.zip` | Minimal JSON control over serial / HTTP |
| `vendor-code/UPS_Module_3S_demos/` | `UPS_Module_3S_Code.zip` | INA219 battery-monitor demos (Arduino, Raspberry Pi). The STM32/CMSIS tree is omitted (92 MB) |

Key files to read first: `WAVE_ROVER_V0.9_firmware/json_cmd.h`, `uart_ctrl.h`, `movtion_module.h`, `ugv_config.h`.
