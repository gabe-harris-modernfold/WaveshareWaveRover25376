# firmware/

Custom ESP32 firmware for the General Driver for Robots, with a self-contained build and flash toolchain (Windows, PowerShell).
Vendor procedure and the factory image: [docs/subsystems/firmware/README.md](../docs/subsystems/firmware/README.md).

| Path | What |
|---|---|
| `wave_rover/` | Working copy of the vendor v0.9 sketch (`wave_rover.ino`). **Edit this one.** `reference/vendor-code/` stays pristine |
| `tools/` | `setup`, `build`, `flash`, `monitor`, `backup`, `restore` scripts (PowerShell) |
| `libraries.txt` | Library Manager libraries and versions |
| `.arduino/` | Local ESP32 core 2.0.11 and libraries (git-ignored, created by `setup.ps1`) |
| `build/`, `backups/` | Compile output and full-flash dumps (git-ignored) |
| `oled_sim/` | PC simulator for the OLED: real Adafruit GFX/SSD1306 code + firmware `oled_ctrl.h` on an emulated SSD1306. See [oled-simulator.md](../docs/guides/oled-simulator.md) |

The toolchain is `arduino-cli` with everything kept in `firmware/.arduino`, so it does not touch a global Arduino IDE
install and cannot pick up ESP32 core 3.x (which breaks the vendor code). Target: **ESP32 Dev Module**, 4 MB, default partition scheme.

## Status (2026-12-16)

- ✅ `setup.ps1` and `build.ps1` verified: the unmodified vendor sketch compiles on core 2.0.11 (992 KB, 75 % of flash; 48 KB RAM, 14 %).
  Expect deprecation warnings from ArduinoJson 7 (`StaticJsonDocument`, `containsKey`); they are harmless.
- ✅ 2026-12-17: `backup.ps1` and `flash.ps1` verified on hardware (COM3). The 4 MB backup matched the chip under `esptool verify_flash`. **The unit now runs this build** (v0.9 plus the temperature fix in [CHANGES.md](wave_rover/CHANGES.md)).
  API parity against the shipped firmware: 13 of 13 probes pass. `T:1002` adds `imu_temp`, and the `T:131` stream runs at 108 Hz instead of 79 (shorter floats).
  Details: [firmware parity](../docs/subsystems/firmware/README.md#api-parity-project-build-vs-shipped-firmware-2026-12-17).
- ⚠️ `restore.ps1` and `monitor.ps1` are not tested on hardware yet.

## Workflow

Run from the repo root. Connect the driver board's **middle USB-C** (CP2102) to the PC. Install the
[CP210x driver](https://files.waveshare.com/wiki/common/CP210x_USB_TO_UART.zip) if no COM port shows up.

```powershell
.\firmware\tools\setup.ps1      # once: core 2.0.11 + libraries (large download)
.\firmware\tools\build.ps1      # compile only
.\firmware\tools\flash.ps1      # build, back up the board's current flash the first time, upload
.\firmware\tools\monitor.ps1    # serial monitor at 115200; send {"T":130}
```

- `flash.ps1` finds the CP210x port itself. Pass `-Port COM5` to override, `-NoBuild` to skip compiling, `-SkipBackup` to skip the backup.
- `api_parity.py` checks a build against a known-good one. `capture --port COMx --out firmware/backups/<name>.json` waits for boot, sends 13 safe probes (reads, zero speed, bad input) and toggles the `T:131` stream. `compare A B` reports PASS/FAIL per probe. Capture before flashing, then after.
- `wifi_join.py --port COMx` joins the rover to a home Wi-Fi network (one `T:407`, mode AP+STA, saved to flash). You type the name and password at the prompt; the password is not echoed, printed or saved on the PC. Prints the rover's address. See [Rover Deck](../docs/guides/rover-deck.md#put-the-rover-on-your-home-wi-fi).
- `drive_test.py step --port COMx --cmd '<json>' --secs <s>` runs one motor command with keep-alive, then stops. Wheels up, one step at a time.
- `imu_stream_test.py` (no motors): `rates --port COMx --out <json>` measures `T:126` latency and poll rates and the `T:131` stream with `T:142`; `turn --port COMx --secs 30 [--out <json>]` integrates `gz` while you turn the rover by hand; `warmup --port COMx --mins 20 --out <jsonl>` resets the board and logs gyro bias against temperature while it sits still; `sixface --port COMx --secs 240 --out <jsonl>` fits accel offset and scale while you put the rover on each of its six faces. `imu_sixface_checks.py <log>` then checks gyro x/y sign and scale, magnetometer axis alignment and the fused roll/pitch from that log, offline. Results: [IMU test](../docs/subsystems/firmware/README.md#imu-streaming-and-raw-sensor-test-2026-12-17).
- `backup.ps1` saves the full 4 MB flash to `backups/` (stock firmware plus LittleFS). `restore.ps1` writes the newest one back. The backup is the quickest way back to stock without the factory download.
- Backups can contain WiFi credentials, so they are not committed.
- **Power:** a USB-only board runs the ESP32 but not the motors. For motor tests, also power the board from the UPS/battery and keep the wheels off the ground.

## WiFi config

The vendor repo ships `data/wifiConfig.json` with Waveshare's office credentials (defect F8). It is not copied here.
`wave_rover/data/wifiConfig.json.example` is a template. The sketch reads `/wifiConfig.json` from LittleFS, which
`arduino-cli` does not upload. Set WiFi at runtime with the JSON commands instead (see the
[command set](../docs/subsystems/communication/json-command-set.md)) or upload a LittleFS image later. The stock
firmware mounts LittleFS with auto-format, so a missing file is not fatal.

## Changing the sketch

- Keep the folder and `.ino` name equal (`wave_rover/wave_rover.ino`). Arduino requires it.
- Record what you changed relative to the vendor v0.9 source in [CHANGES.md](wave_rover/CHANGES.md) so it can be upstreamed or diffed.
- **Licence:** `wave_rover/` is derived from Waveshare's GPL-3.0 firmware (upstream `ugv_base_general`), so it is GPL-3.0, not
  the Apache-2.0 planned for the rest of the repo. The [contribution plan](../docs/plans/open-source-contribution-plan.md)
  says to keep firmware patches in a **separate GPL-3.0 repo**. Do that, or add a GPL-3.0 `LICENSE` to this folder, before the repo goes public ([goals](../docs/project/goals.md#publishing-implications-to-resolve-before-going-public)).
- OLED screens and animations: prototype them in the [OLED simulator](../docs/guides/oled-simulator.md) first (`python firmware/oled_sim/oled_sim.py`); its scene files are sketch code you can `#include` here.
- Planned work: a rear H-bridge, see [rear-h-bridge.md](../docs/subsystems/drivetrain/rear-h-bridge.md).

## Troubleshooting

| Symptom | Fix |
|---|---|
| `No CP210x serial port found` | Use the middle USB-C, a data cable, and the CP210x driver. Check `arduino-cli board list` |
| Upload fails at 921600 | Edit `UploadSpeed=` in `tools/env.ps1` to 115200 |
| `Failed to connect to ESP32` | Hold BOOT, tap EN, release BOOT, then retry |
| `ledcSetup was not declared` | Wrong core. Run `setup.ps1` and check `arduino-cli core list` shows 2.0.11 |
| Library `X.h` not found | Add it to `libraries.txt` and rerun `setup.ps1` |
| `build.ps1` stops at the first ArduinoJson deprecation warning | You redirected stderr (`2>&1`). In Windows PowerShell 5.1 that turns warnings into errors under the script's `ErrorActionPreference = 'Stop'`. Run it without the redirect |
