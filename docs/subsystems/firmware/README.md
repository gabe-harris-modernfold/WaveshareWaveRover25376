# Firmware (ESP32 driver board)

| Item | Value |
|---|---|
| Stock firmware | Waveshare `ugv_base_general` lineage. WAVE ROVER build **v0.9** (OLED shows "Version: 0.9") |
| Source in repo | `reference/vendor-code/WAVE_ROVER_V0.9_firmware/` (from `WAVE_ROVER_demo.zip`, includes a prebuilt `.bin`) |
| Upstream | [waveshareteam/ugv_base_general](https://github.com/waveshareteam/ugv_base_general) (GPL-3.0; adds ICM-20948 support) |
| Language | Arduino C++ on ESP32 Arduino core **2.0.11** |
| Robot type | `mainType = 1` (WAVE ROVER). Set with `{"T":900,"main":1,"module":0}` |
| Alternatives | [vexown/wave_rover_driver](https://github.com/vexown/wave_rover_driver) (ESP-IDF), [linorobot2 micro-ROS](https://github.com/hippo5329/linorobot2-cockpit/wiki/Reference-Design-Waveshare-General-Driver) |

Architecture walkthrough: [controller §6](../controller/README.md#6-firmware-architecture-v09-arduino).

## Serial boot log of the shipped unit

Captured on 2026-12-17 over the ESP32 USB-C at 115200. Every line matches a string in the v0.9
source in `reference/`, so the unit runs v0.9 or a build that prints the same boot text. The OLED version line was not checked.

| Boot line | Source / meaning |
|---|---|
| `rst:0x1 (POWERON_RESET),boot:0x13 (SPI_FAST_FLASH_BOOT)` | ESP32 ROM, normal flash boot |
| `Qmi8658Register_WhoAmI = 0x5` | `QMI8658.cpp:416`. ID 0x05 is the QMI8658, so this unit has the QMI8658 IMU, not an ICM-20948 |
| `Position your ICM20948 flat and don't move it - calibrating...` | `QMI8658.cpp:469`. A leftover message in the QMI8658 driver. It does **not** mean an ICM-20948 is fitted |
| `{"T":1005,"id":11,"status":0}`, `Init failed, skip moveInit.` | RoArm-M2 bus-servo probe (`RoArm-M2_module.h`). Normal with no arm attached |
| `cound not found wifiConfig.json.`, `wifi mode on boot: AP` | No saved Wi-Fi config, so the default `WIFI_MODE_ON_BOOT = 1` (AP only) applies (`wifi_ctrl.h:19,105`). AP `UGV` / `12345678`, 192.168.4.1 |
| `UGV started.`, then the `boot` mission file is printed | End of `setup()` |

JSON sent during the IMU calibration at boot gets no reply: a `{"T":130}` about 1.5 s after power-on was ignored. A later one returned
`{"T":1001,"L":0,"R":0,"r":0.10,"p":-0.15,"y":-52.3,"temp":67.8,"v":12.39}` (pack voltage reading 12.39 V).

## Flash the factory image (Windows)

1. Download https://files.waveshare.com/wiki/common/WAVE_ROVER_FACTORY-25.zip.
2. Open the rover and connect the driver board's ESP32 USB-C (the one nearest the TF slot) to the PC. Install the CP210x driver if no COM port appears.
3. Run `flash_download_tool_3.9.5.exe`. Chip Type **ESP32**, WorkMode **Factory**.
4. Keep **LockSettings** checked, select the COM port, baud up to 921600 (up to 8 boards at once).
5. **START** → *FINISH*. Unplug, power on. The OLED shows the version.

## Flash the in-repo prebuilt image (any OS)

```bash
pip install esptool
cd reference/vendor-code/WAVE_ROVER_V0.9_firmware/build/esp32.esp32.esp32
esptool.py --chip esp32 --port /dev/ttyUSB0 --baud 921600 write_flash \
  0x1000 WAVE_ROVER_V0.9.ino.bootloader.bin 0x8000 WAVE_ROVER_V0.9.ino.partitions.bin 0x10000 WAVE_ROVER_V0.9.ino.bin
```

(The offsets are the Arduino-ESP32 defaults. `boot_app0.bin` at 0xE000 comes from the Arduino core. This route is unverified on hardware: the factory tool is the safe path.)

## Build from source

Scripted toolchain (build, flash, backup, monitor): [`firmware/README.md`](../../../firmware/README.md).
Manual route: [Arduino IDE setup](../../guides/arduino-ide-setup.md). Before building, edit `data/wifiConfig.json`: it ships with Waveshare's office STA credentials.

## Known firmware issues

- Older builds hard-coded home WiFi credentials. One reviewer hit a reboot loop on router connect.
- Uploading a tutorial sketch replaces the rover firmware (web UI gone). Re-flash the factory image.
- ESP32 core 3.x breaks the build (`ledcSetup` / `ledcAttachPin` removed). Pin core **2.0.11**.
- One community driver uses 1 000 000 baud. Stock firmware is 115200.

## Defects found by source review (v0.9 and upstream)

Found by reading `reference/vendor-code/WAVE_ROVER_V0.9_firmware/` and cross-checked against upstream
`ugv_base_general` on 2026-12-15. Line numbers below are for v0.9. None of these has been reproduced
on hardware yet. Context and upstream status: [contribution plan §4](../../plans/open-source-contribution-plan.md#4-defects-found-that-are-worth-fixing-in-public).

| # | Defect | Where (v0.9) | Effect | Host-side mitigation |
|---|---|---|---|---|
| F1 | `T:136` value not validated; signed `int` compared with unsigned elapsed time | `movtion_module.h:394,405` | Negative value disables the motion failsafe; `0` stops between commands | Only send 200..3000 |
| F2 | Heartbeat checked only in `loop()` | `movtion_module.h:393` | Blocking missions or `delay()` postpone the stop | Avoid missions while driving |
| F3 | Serial receive `String` has no length cap; parse errors are silent | `uart_ctrl.h:493-515` | Heap growth without a newline; no error reply | Always terminate with `\n`; keep lines < 256 B |
| F4 | ESP-NOW mode 1 parses into the shared `jsonCmdReceive` from the WiFi task | `esp_now_ctrl.h:159-161` | Race with serial commands (*inferred*) | Don't drive over serial and ESP-NOW at once |
| F5 | `T:1` not clamped before `×512` into the 8-bit LEDC | `movtion_module.h:319-320` | Values > 0.5 exceed full duty | Clamp to ±0.5 on the host (`core` does) |
| F6 | `T:1001` `L`/`R` overwritten every loop from unattached encoders | `WAVE_ROVER_V0.9.ino:248,252`, `movtion_module.h:432` | Feedback speed is meaningless | Ignore `L`/`R` |
| F7 | Mahony integral reset each call; fixed dt; mag calibration disabled | `IMU.cpp:59,130-131` | Yaw drift | Fuse raw gyro on the host |
| F8 | Committed WiFi credentials | `data/wifiConfig.json` | Leaks vendor network | Edit before building |
| F9 | Boot screen adds `bool` servo statuses to a `const char*` (pointer arithmetic, not concatenation) | `WAVE_ROVER_V0.9.ino:176` | Cosmetic: without an arm the OLED shows just `Bus servos: ` (found 2026-12-16 while building the [OLED simulator](../../guides/oled-simulator.md)) | None needed |
