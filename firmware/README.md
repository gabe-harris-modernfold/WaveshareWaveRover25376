# firmware/

Custom ESP32 firmware for the General Driver for Robots, with a self-contained build and flash toolchain (Windows, PowerShell).
Vendor procedure and the factory image: [docs/subsystems/firmware/README.md](../docs/subsystems/firmware/README.md).

| Path | What |
|---|---|
| `wave_rover/` | Working copy of the vendor v0.9 sketch (`wave_rover.ino`). **Edit this one.** `reference/vendor-code/` stays pristine |
| `tools/` | `setup`, `build`, `flash`, `ota`, `monitor`, `backup`, `restore` scripts (PowerShell); `ota.py` updates over Wi-Fi ; `crash.py` reads the event log, health and crash records; `perf_probe.py` times commands over Wi-Fi; `serial_probe.py` times the serial line at 115200 and a faster speed |
| `host_tests/` | PC tests of firmware code that is plain C++ (`python firmware/host_tests/run.py`; needs g++, clang++ or MSVC) |
| `libraries.txt` | Library Manager libraries and versions |
| `.arduino/` | Local ESP32 core 2.0.11 and libraries (git-ignored, created by `setup.ps1`) |
| `build/`, `backups/` | Compile output and full-flash dumps (git-ignored) . `backups/elf/` keeps the ELF of the newest 8 builds, named by ELF id, for decoding crash backtraces |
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
- ✅ 2026-12-21: [update over Wi-Fi](#update-over-wi-fi) verified on the unit (COM3 for the one-time USB flash and key, then 192.168.4.106 on the home Wi-Fi, USB power only so `--low`). A 1,095,664-byte build was written in 3.6 s and confirmed running and accepted 16 s after the push started. A push without `--low` (0.62 V) and one with a wrong key were both refused, with the rover still on its old build and not rebooted. A build on trial rolled back when the board was reset before accepting it. Results: [OTA test](#ota-test-on-the-unit-2026-12-21).

## Workflow

Run from the repo root. Connect the driver board's **middle USB-C** (CP2102) to the PC. Install the
[CP210x driver](https://files.waveshare.com/wiki/common/CP210x_USB_TO_UART.zip) if no COM port shows up.

```powershell
.\firmware\tools\setup.ps1      # once: core 2.0.11 + libraries (large download)
.\firmware\tools\build.ps1      # compile only
.\firmware\tools\flash.ps1      # build, back up the board's current flash the first time, upload
.\firmware\tools\monitor.ps1    # serial monitor at 115200; send {"T":130}
.\firmware\tools\ota.ps1        # build and send over Wi-Fi (after the one-time setup below)
```

- `flash.ps1` finds the CP210x port itself. Pass `-Port COM5` to override, `-NoBuild` to skip compiling, `-SkipBackup` to skip the backup.
- `api_parity.py` checks a build against a known-good one. `capture --port COMx --out firmware/backups/<name>.json` waits for boot, sends 13 safe probes (reads, zero speed, bad input) and toggles the `T:131` stream. `compare A B` reports PASS/FAIL per probe. Capture before flashing, then after.
- `crash.py` (over Wi-Fi): `health` (loop rate and task times, heap, battery, IMU, guard), `log [--boot] [--lvl 2] [--follow]`, `list`, `show <n>` (a crash record with its backtrace as source lines), `dump` (the core dump, signed, with the gdb command to open it), `clear [--dump]`, `test <kind> --yes`. `perf_probe.py --n 100 [--poller] [--out <json>]` times command round trips. See [diagnostics](../docs/subsystems/firmware/diagnostics.md).
- `wifi_join.py --port COMx` joins the rover to a home Wi-Fi network (one `T:407`, mode AP+STA, saved to flash). You type the name and password at the prompt; the password is not echoed, printed or saved on the PC. Prints the rover's address. See [Rover Deck](../docs/guides/rover-deck.md#put-the-rover-on-your-home-wi-fi).
- `drive_test.py step --port COMx --cmd '<json>' --secs <s>` runs one motor command with keep-alive, then stops. Wheels up, one step at a time.
- `imu_stream_test.py` (no motors): `rates --port COMx --out <json>` measures `T:126` latency and poll rates and the `T:131` stream with `T:142`; `turn --port COMx --secs 30 [--out <json>]` integrates `gz` while you turn the rover by hand; `warmup --port COMx --mins 20 --out <jsonl>` resets the board and logs gyro bias against temperature while it sits still; `sixface --port COMx --secs 240 --out <jsonl>` fits accel offset and scale while you put the rover on each of its six faces. `imu_sixface_checks.py <log>` then checks gyro x/y sign and scale, magnetometer axis alignment and the fused roll/pitch from that log, offline. Results: [IMU test](../docs/subsystems/firmware/README.md#imu-streaming-and-raw-sensor-test-2026-12-17).
- `backup.ps1` saves the full 4 MB flash to `backups/` (stock firmware plus LittleFS). `restore.ps1` writes the newest one back. The backup is the quickest way back to stock without the factory download.
- Backups can contain WiFi credentials, so they are not committed.
- **Power:** a USB-only board runs the ESP32 but not the motors. For motor tests, also power the board from the UPS/battery and keep the wheels off the ground.

## Update over Wi-Fi

Once the rover runs a build with the update code (`ota_update.h`) and has a key, every later build can go over the
home Wi-Fi instead of USB. Uploads go to `POST /update` on the rover's existing web server (port 80). The image goes
into the app slot that is not running (the default partition table has two, 1.25 MB each), so a cut transfer leaves
the running firmware as it was.

One-time setup, over USB:

```powershell
.\firmware\tools\flash.ps1                                  # a build with the update code
python firmware/tools/wifi_join.py --port COM3              # if the rover is not on the home Wi-Fi yet
python firmware/tools/ota.py setkey --port COM3 --host <ip> # give it an update key
```

Then, for every change:

```powershell
.\firmware\tools\ota.ps1 -RoverHost <ip>     # -RoverHost only the first time; it is remembered
python firmware/tools/ota.py status          # build, slot, trial state
```

- **Key:** 32 random bytes in `~/.wave_rover/ota_key` on the PC (outside the repo, never printed) and in the rover's
  NVS (namespace `ota`; `{"T":604}` wipes it). It can only be set over USB serial. Each upload is signed with it
  (HMAC-SHA256 over a one-time nonce, the length and the SHA-256 of the image), so the key itself never goes over
  Wi-Fi. `setkey` reuses the existing key, so one key serves several rovers; `--new` makes a fresh one.
- **Refused:** over the rover's own access point (UGV: its vendor password is published), while a drive command
  is in force (the tool sends a stop first), below 10.0 V on the INA219 (`--low` / `-Low` overrides it for bench power
  without cells; on USB power alone use `flash.ps1`), an image bigger than the slot, or a wrong signature or SHA-256.
- **During the upload** (3.6 s for 1.1 MB on the unit; about 16 s from push to the new build accepted) `loop()` is blocked: the motors are stopped first, and the
  eyes, OLED, serial and the Deck's link all pause. The rover then reboots.
- **Rollback:** a new build stays on trial until `ota.py` sees it running and accepts it (`{"T":157,"ok":1}`), or
  its home Wi-Fi link has been up for 30 s. If it resets before then (crash, watchdog, a power cycle), the bootloader
  starts the previous build (verified on the unit 2026-12-21, reset during the trial); if it never reaches the home
  network, it rolls itself back after 3 min (⚠️ not tried).
- **Proof of what runs:** `build.ps1` writes `wave_rover/build_id.h` (git commit, `+` for uncommitted edits in
  `wave_rover/`; git-ignored). `{"T":157}` reports it with the start of the ELF SHA-256, which `ota.py` compares with
  the build it sent.
- **Still needs USB:** the first build with the update code, a different partition table (when the image outgrows
  1.25 MB, the `min_spiffs` layout gives 1.9 MB slots but resets LittleFS, the Wi-Fi settings included), the
  bootloader, and a build that breaks before it can roll back.
- If the PC cannot reach the rover's address but the Deck can, the update has to be sent from the Deck instead: not
  built yet.
- A refused upload is only answered after the whole image has been sent (the web server reads the body first), so a
  refusal takes as long as an upload and the rover's `loop()` pauses for it too.

### OTA test on the unit (2026-12-21)

Rover on USB power only (INA219 0.62 V), on the home Wi-Fi at 192.168.4.106; PC on the same network.

| Step | Result |
|---|---|
| `flash.ps1 -Port COM3` (first build with the update code) | 1,095,968 bytes at 0x10000, hash verified; boots on `app0`, state `undef` |
| `ota.py setkey --port COM3 --host 192.168.4.106` | key saved; `{"T":157}` answers over Wi-Fi with `key` 1, `sta` 1 |
| `ota.py push` (no `--low`) | refused: `battery 0.62 V below 10.0 V`; no reboot |
| `ota.py push --low` with a different key | refused: `signature does not match the key`; no reboot (`up` 160 s) |
| `ota.py push --low` (new build, 1,095,664 bytes) | written in 3.6 s; rover back and accepted 16 s after the start, on `app1`, state `valid`, ELF hash matching the build sent |
| `ota.py push --low --force --no-accept`, then the board reset over USB (RTS) about a second after it answered | written to `app0` in 6.0 s and booted there, state `pending`; after the reset it came back on `app1`, state `valid`: the bootloader rolled the build on trial back |
| `ota.py push --low` of the merged main (build `e76893e+`, 1,101,152 bytes) | written in 6.2 s, accepted 25 s after the start, on `app0`; `T:156`, `T:157`, `T:158` and `T:154` answered over Wi-Fi after the reboot |

Not tried: the 3 min self-rollback when a new build never reaches the home network, and the refusal on the rover's own access point.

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
| `ota.py`: `no T:1016 reply` | The rover runs a build without the update code: flash once over USB |
| `ota.py`: `only over the home network` | Use the rover's home-network address (OLED `ST:<ip>`), not 192.168.4.1 on its own access point |
| Link fails with `region dram0_0_seg overflowed` | The sketch's static data is at the limit (about 0.7 kB spare since 2026-12-22). Put the new buffer on the heap, or shrink one |
| The rover reset by itself | `python firmware/tools/crash.py`, then `crash.py show <n>` and `crash.py log` |
| `ledcSetup was not declared` | Wrong core. Run `setup.ps1` and check `arduino-cli core list` shows 2.0.11 |
| Library `X.h` not found | Add it to `libraries.txt` and rerun `setup.ps1` |
| `build.ps1` stops at the first ArduinoJson deprecation warning | You redirected stderr (`2>&1`). In Windows PowerShell 5.1 that turns warnings into errors under the script's `ErrorActionPreference = 'Stop'`. Run it without the redirect |
