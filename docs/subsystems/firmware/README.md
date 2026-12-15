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

## Flash the factory image (Windows)

1. Download https://files.waveshare.com/wiki/common/WAVE_ROVER_FACTORY-25.zip.
2. Open the rover and connect the driver board's **middle** USB-C to the PC. Install the CP210x driver if no COM port appears.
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

See [Arduino IDE setup](../../guides/arduino-ide-setup.md). Before building, edit `data/wifiConfig.json`: it ships with Waveshare's office STA credentials.

## Known firmware issues

- Older builds hard-coded home WiFi credentials. One reviewer hit a reboot loop on router connect.
- Uploading a tutorial sketch replaces the rover firmware (web UI gone). Re-flash the factory image.
- ESP32 core 3.x breaks the build (`ledcSetup` / `ledcAttachPin` removed). Pin core **2.0.11**.
- One community driver uses 1 000 000 baud. Stock firmware is 115200.
