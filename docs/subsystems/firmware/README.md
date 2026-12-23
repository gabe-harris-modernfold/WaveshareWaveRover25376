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
The unit now runs the project build; this log and the parity section below describe the **shipped** firmware, which is kept in the backup.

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
`setup()` takes about 10.5 s (servo-bus probe, Wi-Fi, boot mission). (Project build of 2026-12-22: 7.8–8.4 s, the servo start-up being skipped with no arm or gimbal set; see [diagnostics](diagnostics.md).) There is no ready signal; wait for `[missionPlay finished.]`. Commands sent a few seconds into `setup()` were queued and answered only after it ended, with every IMU field 0 (`T:1001` `r`/`p`/`y`, all of `T:1002`). See F16.

The boot text matches v0.9, but the shipped **app is not the v0.9 source**: it sends `temp` in `T:1001`, and the v0.9 source does not. See the parity check below.

## API parity: project build vs shipped firmware (2026-12-17)

The first hardware deploy of `firmware/wave_rover/` (the v0.9 source, unmodified, ArduinoJson 7.4.3, core 2.0.11).
Done on battery power with the wheels free. The probes only read, send zero speed, or toggle the feedback stream.

1. **Backup**: `firmware/tools/backup.ps1` read the full 4 MB (`firmware/backups/flash-20261217-161410.bin`, SHA-256 `28656A9F…15B9CA`, git-ignored).
   `esptool verify_flash` matched it on the chip. The partition table is the stock default (nvs 0x9000, otadata 0xE000, app0 0x10000, app1 0x150000, spiffs 0x290000 1.375 MB, coredump 0x3F0000).
   Chip: ESP32-D0WD-V3 rev 3.1, MAC `EC:C9:FF:F0:98:48`.
2. **Flash**: `firmware/tools/flash.ps1 -Port COM3` wrote 997,552 bytes at 0x10000 (hash verified). It also writes the bootloader, partition table and `boot_app0`.
   NVS and LittleFS were not touched: the `boot.mission` file and the free-flash figures are unchanged.
3. **Parity**: `python firmware/tools/api_parity.py capture` before and after, then `compare`.

| Probe | Result |
|---|---|
| `T:128`, `T:139`, `T:405`, `T:302`, `T:200`, `T:601`, `T:602` | Identical (values and printed text) |
| `T:1` 0/0, `T:13` 0/0, unknown `T:9999`, malformed JSON | Identical: echo only, or silence |
| Command echo, boot log (45 lines), `T:131` stream stops on `cmd:0` | Identical, except the boot log's flash `clock div:2` → `1` (see below) |
| `T:130` → `T:1001` | **Differs**: the project build drops `temp`. The stock unit sends the ESP32 die temperature (`temperatureRead()`: 67.78, 68.33, 68.89 °C are (154, 155, 156 − 32) / 1.8) |
| `T:126` → `T:1002` | **Differs**: `temp` is always 0 in the project build. In v0.9 the global `temp` (`IMU_ctrl.h:8`) is never assigned. Stock fills it with the same die temperature |
| Float formatting | Stock prints 9 significant digits (`0.227058858`, which is ArduinoJson 6 style). The project build prints 6–7 (`0.329589`, ArduinoJson 7). Same values, shorter frames |
| `T:131` stream rate | Stock **79 Hz**, project build **140 Hz**. The stream is limited by the 115200-baud link, so the shorter frames raise the rate |

Other findings:

- The stock bootloader runs flash at 40 MHz (`clock div:2`, image header 0x40). The project build and Waveshare's prebuilt `.bin` use 80 MHz (0x2F). Both work.
- The stock app is not byte-identical to the prebuilt `WAVE_ROVER_V0.9.ino.bin` in `reference/` (986,928 vs 986,768 bytes). Both carry the same core descriptor (IDF v4.4.5, so core 2.0.11).
- At rest, `T:1002` `az` read 976–979 on both builds, so accel is in **mg**.

### Temperature fix and re-check (same day)

The project build now fills `temp` like stock and adds `imu_temp` (see [CHANGES.md](../../../firmware/wave_rover/CHANGES.md)). Parity against stock: **13 of 13 probes pass**.
`T:1002` gains one key, and the `T:131` stream runs at 108 Hz (stock 79 Hz; ArduinoJson 7 still prints shorter floats). `api_parity.py` accepts added keys and a faster stream; it fails on dropped or retyped keys and on a stream more than 30 % slower.

Readings over 60 s at idle, on the bench, with the Wi-Fi AP on:

| Source | Key | Reading | Resolution | Use |
|---|---|---|---|---|
| ESP32 internal sensor (`temperatureRead()`) | `T:1001` `temp`, `T:1002` `temp` | 69.4–72.2 °C, rising slowly after boot | 0.56 °C steps. Reported in °C; the steps come from the chip's raw counter, which the ESP32 core converts to °C | Uncalibrated die temperature. The original ESP32's sensor has a large chip-to-chip offset, so use it only for trends, not as ambient |
| QMI8658 IMU | `T:1002` `imu_temp` | 30.7–31.0 °C, smooth | 1/256 °C, refreshed at 8 Hz | Board temperature near the IMU. The best on-board reading; datasheet range −40 to 85 °C. Accuracy vs a reference thermometer not checked ⚠️ |

No ambient sensor is fitted on the driver board (the BMP280 footprint is empty on this unit: no ACK at 0x77 in the 2026-12-19 bus scan).

### Wheels-up drive test (2026-12-17)

Project build (v0.9 plus the temperature fix), on battery, wheels in the air. One command at a time with
`python firmware/tools/drive_test.py step --port COM3 --cmd '<json>' --secs <s> [--once]`, which resends the command every 0.5 s
(unless `--once`) and then sends `T:1` 0/0 three times. The owner watched the wheels; there are no encoders.
Duty = |value| × 512 / 255, so 0.2 is 40 % and 0.1 is 20 %.

| # | Command | Expected | Seen | Result |
|---|---|---|---|---|
| 1 | `T:1` L 0.2, R 0.2, 2 s | All four forward | All four forward | ✅ |
| 2 | `T:1` L −0.2, R −0.2, 2 s | All four backward | All four backward | ✅ |
| 3 | `T:1` L 0.2, R 0, 2 s | Left pair forward only | Left pair forward only | ✅ |
| 4 | `T:1` L 0, R 0.2, 2 s | Right pair forward only | Right pair forward only | ✅ |
| 5 | `T:13` X 0.2, Z 0, 2 s | Same as test 1 | All four forward, same speed as 1 | ✅ |
| 6 | `T:13` X 0, Z 1.6 (±0.1, 20 %), 4 s | Left back, right forward (counter-clockwise) | Left back, right forward | ✅ (first run at Z 3.2 was too fast to judge) |
| 7 | `T:11` L 51, R 51 (raw 20 %), 4 s | All four forward | All four forward | ✅ |
| 8 | `T:1` 0.1 once, no keep-alive | Stop after about 3 s (heartbeat) | Stopped after about 3 s | ✅ |
| 9 | `T:136` 1000, then `T:1` 0.1 once, then `T:136` 3000 | Stop after about 1 s | Stopped after about 1 s | ✅ |

Findings: the motor direction setting (`SET_MOTOR_DIR = false`) is correct for this unit; `L`/`R` map to the left/right pair;
`+Z` turns left; 20 % duty starts the motors in the air; `T:1001` `L`/`R` stayed 0 throughout (F6).
**Not covered:** the same tests on the stock firmware. The motion code is identical in the v0.9 source, but the shipped binary
is not that source (F12). Also not covered: behaviour on the floor (deadband, `max_wheel_speed`).
**Minimum starting duty** (same day, `T:11` both sides, 3 s per step, each wheel watched):

| Duty (/255) | % | Front left | Back left | Front right | Back right |
|---|---|---|---|---|---|
| 13 | 5.1 | – | – | – | – |
| 19 | 7.5 | – | – | – | – |
| 20 | 7.8 | spins | spins | spins | – |
| 21 | 8.2 | spins | spins | spins | – |
| 22 | 8.6 | spins | spins | spins | – |
| 23 | 9.0 | spins | spins | spins | **spins** |
| 24 | 9.4 | spins | spins | spins | spins |
| 26 | 10.2 | spins slowly (all) | | | |

So 23/255 (`T:1` ≈ 0.045) starts all four in the air. The back-right motor (or its gearbox) needs about 15 % more than the others. Starting right at the threshold is marginal (one run at 20 started only the left side), so treat the values as ±1.

**Minimum duty to keep turning** (same day): `drive_test.py step --kick '{"T":11,"L":30,"R":30}' --kick-secs 1 --cmd '{"T":11,"L":<n>,"R":<n>}' --secs 3`.
It spins all four up at 30/255 for 1 s, then drops to the hold value without stopping. Each wheel was watched.

| Hold (/255) | % | Front left | Back left | Front right | Back right |
|---|---|---|---|---|---|
| 13 | 5.1 | stalls | stalls | stalls | stalls |
| 14 | 5.5 | stalls | stalls | stalls | stalls |
| 15 | 5.9 | stalls | **turns** | stalls | stalls |
| 16 | 6.3 | **turns** | turns | **turns** | stalls (twice) |
| 17 | 6.7 | turns | turns | turns | **turns** |

Summary, wheels in the air:

| Wheel | Start (/255) | Keep turning (/255) |
|---|---|---|
| Front left | 20 (7.8 %) | 16 (6.3 %) |
| Back left | 20 (7.8 %) | 15 (5.9 %) |
| Front right | 20 (7.8 %) | 16 (6.3 %) |
| Back right | 23 (9.0 %) | 17 (6.7 %) |
| **All four** | **23 (9.0 %), `T:1` ≈ 0.045** | **17 (6.7 %), `T:1` ≈ 0.033** |

The back right is the weakest on both counts. Once turning, every motor runs at about 75 % of its starting duty. Floor values are not measured.

An automatic version (`drive_test.py run`) that judged motion from IMU vibration could not tell running from idle with the wheels free, so its verdicts are not used.

### IMU streaming and raw sensor test (2026-12-17)

Project build, over USB serial, no motors. Tool: `python firmware/tools/imu_stream_test.py rates --port COM3 --out <json>`
(rates and latency) and `... turn --port COM3 --secs 30 --out <json>` (hand-turn log). Raw logs are in the git-ignored `firmware/backups/`.

**Rates and latency**

| Mode | Result |
|---|---|
| `T:126` request/response (send, wait for the reply) | **38.5 replies/s**, latency p50 25.9 ms, p95 26.9 ms, max 35.4 ms, no timeouts. Every accel/gyro sample fresh |
| `T:126` sent at a fixed rate without waiting | 25 Hz and 50 Hz: all answered, all fresh. 100 Hz: 61/s, 39 % lost, every reply a repeat of the last one. 200 Hz: 62/s, 69 % lost |
| `T:131` stream alone, `T:142` = 0 / 10 / 20 / 50 ms | 109.7 / 71.3 / 47.3 / 18.0 frames/s |
| `T:131` stream plus `T:126` polling at 25 Hz | 57 `T:1001`/s and 25 `T:1002`/s (`T:142` 0); 37 and 25 (`T:142` 20) |
| `T:131` stream plus `T:126` at 50 / 100 Hz | Stream falls to 15.7 / **0.3** frames/s; 70 % / 99 % of `T:1002` are repeats. The backlog takes seconds to drain (F19) |

The 115200-baud link carries about 11.5 kB/s, and a `T:1002` reply is about 200 bytes. For server-side fusion, poll `T:126` at
**25 Hz** request/response with the `T:131` stream off (or at most 50 Hz with the stream off). Stream mode carries only `r`/`p`/`y`, not raw data.

**Still readings, rover flat on the desk after a flat boot (5 s at 25 Hz)**

| Channel | Mean | Noise (std) | Notes |
|---|---|---|---|
| `ax` / `ay` / `az` | 0.2 / 0.4 / 980 mg | 1.6 / 1.7 / 4.5 mg | `az` is forced to 980, not 1000, at boot (F20) |
| `gx` / `gy` / `gz` | 0.0 / −0.7 / 0.0 °/s | 0.26 / 3.7 / 0.17 °/s | Step 0.0625 °/s (16 LSB per °/s at ±2048 °/s). `gy` std comes from ±256-count spikes (F21) |
| `mx` / `my` / `mz` | 13.3 / −18.4 / −51.1 µT | 0.9 µT | Whole µT only. \|B\| = 56 µT. Large hard-iron offset (F22) |
| `r` / `p` / `y` | 0.0° / 0.0° / −125.7° | 0.2° / 0.3° / 0.4° | |
| `imu_temp` | 30.83 °C | 0.017 °C | |

Before that reset the board had booted tilted on the stand. Lying flat it then read roll 21.4°, pitch 11.0°, accel
(−121, 447, 1093) mg (\|a\| = 1187 mg), gyro bias up to 3 °/s and fused yaw std 14° while still. A reset with the board flat
cleared all of it: the boot calibration takes whatever pose the board is in as level (F20). Replugging USB does not reset the
board while it runs on battery; pulse RTS (as `api_parity.py` does) or power-cycle it.

**Hand turns (gyro units and sign)**

The owner turned the rover by hand on the desk, 180° each time: first clockwise (seen from above) in several moves over
about 14 s, then counter-clockwise ("turned it left") in two moves over about 5 s.

| Source | Turn 1: 180° clockwise | Turn 2: 180° counter-clockwise |
|---|---|---|
| `gz` integrated on the host, bias from the quietest second | **−188°** (peak 76 °/s) | **+194.5°** (peak 124 °/s) |
| Magnetometer, after fitting a hard-iron circle to the log | −201° (field rotated +201° in the sensor frame) | not fitted |
| Magnetometer, raw `atan2(my, mx)` | −63° | |
| Firmware fused yaw `y` | **+64°**, swinging between −170° and +96° during the turn | **−57°**, swinging between −89° and +63° |

So **gyro units are °/s** (rad/s would give about 3.3), and **counter-clockwise is positive `gz`**, as in REP-103 (z up: accel
`az` is +1 g when flat). The integrals were 4 % and 8 % above 180°, but hand turns are not exact; the full-circle runs
below show the scale is within about 1 %.

A third run aimed at a full circle against a desk mark, but logging started after the turn had begun, so the start pose is
unknown. It still covers 367° of magnetometer data, which gives a good hard-iron fit: centre (−3.6, −25.9) µT, radius
18.6 µT, within about 1 µT of the fit from turn 1, so the offset is stable (a fourth run, below, gave (−3.4, −25.9) µT). Against that calibrated magnetometer over the same
span, the gyro read −342.5° vs −333.7° (ratio 1.026) from the first sample, and 1.010 from the end of the first second. Across
those three runs the gyro scale looked within about 5 % of nominal; that magnetometer reference was only good to a few
degrees (fit residual 1.5 µT std, up to 10.7 µT while the rover was tilted by hand).

A fourth run started cleanly (still for 2 s), then one clockwise circle by hand over about 23 s, aimed back onto the mark.
The hard-iron fit was clean: centre (−3.4, −25.9) µT, radius 19.8 µT, residual 1.0 µT std, 3.2 µT max.

| Source | Rotation |
|---|---|
| `gz` integrated | −380.2° |
| Calibrated magnetometer, start to end | −377.2° |
| Firmware fused yaw `y` | −0.9° (wrong: the raw heading barely moves, F22) |

The magnetometer does not need a perfect calibration over a full circle: had the rover come back to its starting heading, the
field reading would have come back to the same point, and it did not (start (13.1, −15.8) µT, end (9.7, −10.8) µT). So the
rover finished about 17° past the mark, and **the gyro agrees with the magnetometer to 0.8 %**: the gyro scale is within
about 1 % of nominal. The 4–8 % excess in the 180° turns was hand error. The ±256-count spikes (F21) add or remove about 0.4°
each; this run had about 20, roughly cancelling.

The fused yaw follows the uncalibrated magnetometer. In turns 1 and 2 it ended 115–130° off and moved the opposite way to
`gz`; in the third run it swung between −164° and +115° during the turn. Do not use `y` for heading (F7, F22).

### Gyro warm-up log on USB power (2026-12-18)

Battery disconnected (`v` 0.64 V), so the board ran on USB only and started cool (IMU 17 °C after sitting unpowered by the
battery). `imu_stream_test.py warmup --mins 20` reset the board flat and still, then logged `T:126` at 25 Hz for 20 minutes
(29,513 samples, raw log in `firmware/backups/`). Gyro values are 1-minute means with ±256-count spikes removed.

| Minute | `gx` | `gy` | `gz` (°/s) | `imu_temp` | ESP32 die |
|---|---|---|---|---|---|
| 1 | −0.001 | −0.329 | −0.313 | 18.9 °C | 61.4 °C |
| 5 | −0.093 | −0.363 | −0.299 | 22.4 °C | 65.5 °C |
| 10 | −0.160 | −0.357 | −0.311 | 24.1 °C | 66.7 °C |
| 15 | −0.184 | −0.368 | −0.304 | 24.9 °C | 67.3 °C |
| 19 | −0.219 | −0.339 | −0.271 | 25.4 °C | 67.7 °C |

Linear fit against `imu_temp` (18.3–25.5 °C), with the largest 1-minute residual:

| Axis | Bias at 20 °C | Slope | Residual |
|---|---|---|---|
| `gx` | −0.021 °/s | **−0.034 °/s per °C** | 0.023 °/s |
| `gy` | −0.340 °/s | −0.003 °/s per °C | 0.025 °/s |
| `gz` | **−0.315 °/s** | +0.005 °/s per °C | 0.021 °/s |
| `ax` / `ay` / `az` | +3.2 / +1.5 / 978.8 mg | +1.0 / +0.3 / −0.2 mg per °C | ≤ 1.1 mg |

Findings:

- **The boot calibration leaves `gz` 0.3 °/s off**, from the first minute, on a flat and still board. It averages 50 samples
  1 ms apart (F20), apparently before the bias has settled. Uncorrected, that is about 18° of heading error per minute.
- After that, **`gz` is stable**: the means of 1-minute windows vary by 0.013 °/s (std), and of 5-minute windows by
  0.002 °/s. A bias taken by the server whenever the rover is still for a few seconds is therefore good to about
  0.02 °/s, about 1° of heading per minute.
- **`gx` follows temperature** (−0.034 °/s per °C); `gy` and `gz` barely do. On battery the IMU runs about 6 °C warmer
  (31 °C), so a battery warm-up from cold would extend this curve.
- The accelerometer drifts by about 1 mg per °C on x, which is 0.06° of apparent tilt per °C.
- **Spikes (F21):** `gy` 2.3 % of samples (673), `gz` 0.9 % (261), `gx` none. All `gy` spikes were 252–257 counts.
  The accelerometer also had a few outliers (az 26, ay 11, ax 1 beyond 50 mg).
- The IMU warmed 18 → 25.5 °C in 20 minutes on USB alone and was still rising about 0.1 °C per minute.

### Six-face accelerometer calibration (2026-12-18)

USB power, board booted flat and still just before. `imu_stream_test.py sixface --secs 240` logged `T:126` at 25 Hz while the
owner put the rover on each of its six faces in turn (flat, upside down, then four sides), then left it flat. The tool keeps
only still 1-second windows (gyro under 1.5 °/s, accel std under 8 mg) and groups them by the axis carrying gravity.
IMU 23.3–25.0 °C. Raw log in `firmware/backups/`.

| Face (axis up) | `ax` | `ay` | `az` (mg) | Still windows |
|---|---|---|---|---|
| `az` + (flat) | 24.5 | 0.6 | 978.1 | 311 |
| `az` − (upside down) | 2.6 | 14.0 | −1022.2 | 6 |
| `ay` + | 20.6 | 1010.6 | −24.4 | 10 |
| `ay` − | −4.8 | −994.5 | −48.3 | 11 |
| `ax` + | 1004.3 | −5.7 | −33.1 | 10 |
| `ax` − | −990.1 | 7.0 | −32.7 | 17 |

| Axis | Offset = (+g + −g) / 2 | 1 g reads = (+g − −g) / 2 |
|---|---|---|
| `ax` | +7.1 mg | 997.2 mg (−0.3 %) |
| `ay` | +8.1 mg | 1002.6 mg (+0.3 %) |
| `az` | **−22.0 mg** | 1000.1 mg (0.0 %) |

Findings:

- **The sensor's scale is good**: all three axes read 1 g within 0.3 %. Use it as is; no scale correction is needed.
- **The `az` offset of −22 mg is the firmware's doing** (F20): boot forces a flat `az` to 980 instead of 1000. Add 22 mg
  to `az` on the server. That offset is set again at every boot, so it holds for any flat, still boot.
- The `ax`/`ay` offsets of 7–8 mg are also boot-dependent: boot zeroes x and y in whatever pose the board has. 8 mg is
  0.5° of tilt, about the level of the desk and of how flat the rover sits.
- The faces are not exactly perpendicular: off-axis readings of 20–48 mg (1–3°) show the rover rests a little tilted on its
  sides, nose and tail (wheels and bumpers, not flat panels). That changes the fitted 1 g by under 0.15 %.
- **Axis directions** (checked step by step afterwards, 3 s each): nose down read `ax` +1005 mg and left side down read
  `ay` +1011 mg, so the IMU's x points **backwards**, y to the **right** and z up. That is yaw π from `base_link`; the URDF
  `imu_joint` now carries `rpy="0 0 pi"`. `gz` is unaffected; `gx`, `gy`, `ax` and `ay` flip sign in `base_link`.
- The `az`+ row mixes two poses: the first flat period read `ax` 3.1 mg, and the rover was put back about 1.3° differently
  at the end (`ax` 26.5 mg). This does not affect the fit, which takes `ax` from the `ax` faces only.

### Gyro x/y, magnetometer axes and fused roll/pitch (from the six-face log, 2026-12-18)

Worked out offline from the same log with `python firmware/tools/imu_sixface_checks.py <log>`; no extra handling.

**1. Gyro `gx`/`gy` sign and scale.** Over the six face changes (90° and 180° tumbles), the first face's gravity vector was
rotated with the integrated gyro and compared with the next face's measured gravity.

| `gx`, `gy` sign used | Mean error over the six changes |
|---|---|
| **as read (+, +)** | **3.1°** |
| (+, −) | 65.6° |
| (−, +) | 60.3° |
| (−, −) | 61.4° |

So `gx` and `gy` follow the right-hand rule in the same frame as the accelerometer, and the best-fit scale was 0.99 on
both (rms error 3.1° over turns of 88–179°). With `gz` checked against the magnetometer earlier, all three gyro axes are
°/s, correctly signed, and within a few percent of nominal scale.

**2. Magnetometer axes.** After fitting a 3D hard-iron centre over the 17 still segments, the angle between the field and
gravity should be the same on every face if the magnetometer's axes line up with the accelerometer's.

| Magnetometer axes taken as | Dip angle | Spread across faces (std) |
|---|---|---|
| **as read (+x, +y, +z)** | **67.2°** | **2.5°** |
| best of the other 23 rotations | ±7 to ±15° | 10.1–10.8° |

So **the magnetometer axes match the accelerometer's** (x backwards, y right, z up on the rover), as the firmware's Mahony
filter assumes. The dip of 67° (field pointing down) and \|B\| = 54.7 µT are plausible for a northern mid-latitude site.
The 3D hard-iron centre, in the reported (already `offset_x`-shifted) values, was **(−3.5, −26.2, −0.6) µT** with the
battery disconnected. Its x and y match the three 2D fits made on battery power within about 1 µT, so disconnecting the
battery did not move it noticeably. Whether that holds with the payload mounted is unchecked ⚠️.

**3. Firmware fused roll and pitch.**

| Face (IMU axis up) | Rover pose | `r` | `p` |
|---|---|---|---|
| z+ | flat | 0.2° | −0.1° |
| z− | upside down | 179.5° | −0.1° |
| y+ | left side down | **+91.3°** | −1.3° |
| y− | right side down | −92.5° | 0.2° |
| x+ | nose down | 168.8° | **−83.2°** |
| x− | nose up | 52.5° | +79.5° |

`r` is rotation about the IMU's x axis and `p` about its y axis (`r` = +90° when IMU y points up, `p` = −90° when IMU x
points up). Because the IMU sits yaw π from `base_link`, **both have the opposite sign to REP-103 roll and pitch**:
left side down is `r` +91° but a negative roll in `base_link`; nose down is `p` −83° but a positive pitch. Near ±90°
pitch, `r` is meaningless (gimbal lock), and the filter stopped 4–10° short of the gravity-derived 87° on the nose and
tail faces. Roll and pitch within ±60° are usable; yaw is not (F7, F22).

To go back to stock, run `firmware/tools/restore.ps1` (writes the backup above).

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

## Update over Wi-Fi (project build, 2026-12-21)

After one USB flash of a build that has `ota_update.h` and a key set over USB (`ota.py setkey`), builds go to the
rover over the home Wi-Fi with `firmware/tools/ota.ps1`: a signed `POST /update` writes the idle app slot of the stock
partition table (two 1.25 MB slots), and the new build stays on trial until `ota.py` accepts it, so a reset before
then boots the previous build. Verified on the unit: 1.1 MB written in 3.6 s (6.2 s for the merged build), accepted
16–25 s after the push; a low-voltage push and a wrong key refused without a reboot; rollback on a reset during the
trial. Not tried: the 3 min self-rollback without home Wi-Fi, and the refusal on the soft-AP address. Procedure,
safety rules and the test table: [`firmware/README.md`](../../../firmware/README.md#update-over-wi-fi).

Manual route: [Arduino IDE setup](../../guides/arduino-ide-setup.md). Before building, edit `data/wifiConfig.json`: it ships with Waveshare's office STA credentials.

## Diagnostics, event log and crash records (project build, 2026-12-22)

The main loop is a timed task table, the board keeps an event log over resets, and a crash leaves a record with a
backtrace that `firmware/tools/crash.py` turns into source lines. Commands `T:160`, `T:161`, `T:162`; measurements
and what is not yet checked: [diagnostics.md](diagnostics.md).

## Known firmware issues

- Older builds hard-coded home WiFi credentials. One reviewer hit a reboot loop on router connect.
- Uploading a tutorial sketch replaces the rover firmware (web UI gone). Re-flash the factory image.
- ESP32 core 3.x breaks the build (`ledcSetup` / `ledcAttachPin` removed). Pin core **2.0.11**.
- One community driver uses 1 000 000 baud. Stock firmware is 115200.

## Defects found by source review (v0.9 and upstream)

Found by reading `reference/vendor-code/WAVE_ROVER_V0.9_firmware/` and cross-checked against upstream
`ugv_base_general` on 2026-12-15. Line numbers below are for v0.9. None of these has been reproduced
on hardware yet (except F6 and F7, seen 2026-12-17). Context and upstream status: [contribution plan §4](../../plans/open-source-contribution-plan.md#4-defects-found-that-are-worth-fixing-in-public).

| # | Defect | Where (v0.9) | Effect | Host-side mitigation |
|---|---|---|---|---|
| F1 | `T:136` value not validated; signed `int` compared with unsigned elapsed time | `movtion_module.h:394,405` | Negative value disables the motion failsafe; `0` stops between commands | Only send 200..3000 . **Project build 2026-12-22:** not fixed; a value ≤ 0 is logged as a warning |
| F2 | Heartbeat checked only in `loop()` | `movtion_module.h:393` | Blocking missions or `delay()` postpone the stop | Avoid missions while driving . **Project build 2026-12-22:** mitigated: the motor guard, a timer outside `loop()`, cuts the H-bridge when `loop()` is silent with a stale drive command ([diagnostics](diagnostics.md#motor-guard-guardh)); checked at zero power only ⚠️ |
| F3 | Serial receive `String` has no length cap; parse errors are silent | `uart_ctrl.h:493-515` | Heap growth without a newline; no error reply | Always terminate with `\n`; keep lines < 256 B . **Project build 2026-12-22:** fixed: fixed 1535-byte line buffer, bad and over-long lines counted and logged; not exercised over USB ⚠️ |
| F4 | ESP-NOW mode 1 parses into the shared `jsonCmdReceive` from the WiFi task | `esp_now_ctrl.h:159-161` | Race with serial commands (*inferred*) | Don't drive over serial and ESP-NOW at once . **Project build 2026-12-22:** fixed: the callback only queues, `loop()` runs the command; not exercised ⚠️ |
| F5 | `T:1` not clamped before `×512` into the 8-bit LEDC | `movtion_module.h:319-320` | Values > 0.5 exceed full duty | Clamp to ±0.5 on the host (`core` does) . **Project build 2026-12-22:** fixed: PWM limited to ±255 in `leftCtrl`/`rightCtrl` |
| F6 | `T:1001` `L`/`R` overwritten every loop from unattached encoders | `WAVE_ROVER_V0.9.ino:248,252`, `movtion_module.h:432` | Feedback speed is meaningless. **Reproduced 2026-12-17**: always 0 while driving `T:1`, `T:13`, `T:11` wheels up | Ignore `L`/`R` |
| F7 | Mahony integral reset each call; fixed dt; mag calibration disabled | `IMU.cpp:59,130-131` | Yaw drift. **Seen 2026-12-17**: −2° in 10 s still; +64° reported for a 180° hand turn (with F22) | Fuse raw gyro on the host . **Project build 2026-12-22:** partly: the filter gets the measured sample time (10 ms tick); the integral reset and the missing magnetometer calibration remain |
| F8 | Committed WiFi credentials | `data/wifiConfig.json` | Leaks vendor network | Edit before building |
| F9 | Boot screen adds `bool` servo statuses to a `const char*` (pointer arithmetic, not concatenation) | `WAVE_ROVER_V0.9.ino:176` | Cosmetic: without an arm the OLED shows just `Bus servos: ` (found 2026-12-16 while building the [OLED simulator](../../guides/oled-simulator.md)) | None needed |

### Found during the first hardware deploy (2026-12-17)

From flashing the unit, the API parity check, the wheels-up test and the IMU test (see [API parity](#api-parity-project-build-vs-shipped-firmware-2026-12-17)), each checked against the pristine source in `reference/`.
"Project build" says whether `firmware/wave_rover/` fixes it ([CHANGES.md](../../../firmware/wave_rover/CHANGES.md)).

| # | Defect | Where (v0.9) | Effect | Project build |
|---|---|---|---|---|
| F10 | The global `temp` is declared but never assigned | `IMU_ctrl.h:8,90` | `T:1002` `temp` is always 0 (seen on hardware) | Fixed: ESP32 die temperature, as stock |
| F11 | No working temperature source in the published code: the `T:1001` `temp` line is commented out, and the QMI8658 temperature register is defined but never read | `ugv_advance.h:398`, `QMI8658.h:91` | No board temperature, although the IMU has a sensor (1/256 °C) | Fixed: `temp` restored, new `T:1002` `imu_temp` |
| F12 | The published source does not reproduce the shipped firmware. The shipped app sends `temp` and prints 9-digit floats (an ArduinoJson 6 build). It is not byte-identical to the prebuilt `.bin` in the same zip, and its bootloader runs flash at 40 MHz where the prebuilt uses 80 MHz. No library versions are pinned | Release process | You cannot rebuild what ships; behaviour has to be measured, not read from source | Mitigated: `firmware/libraries.txt` pins versions; `api_parity.py` measures the differences |
| F13 | The battery is read only inside the OLED routine, every 10 s. Current is read but never reported | `oled_ctrl.h:55-58`, `battery_ctrl.h:21-27` | `v` cannot show load sag; there is no current or power telemetry | Partly, 2026-12-22: read every second; voltage, current and power in `T:160` `pwr`. `T:1001` `v` unchanged |
| F14 | The heartbeat failsafe reads a clock that only the OLED routine updates (`currentTimeMillis`) | `oled_ctrl.h:55`, `movtion_module.h:394` | The motion stop depends on display code. Removing or reordering `oledInfoUpdate()` would break the failsafe. Works today | Fixed 2026-12-22: `heartBeatCtrl()` reads `millis()` |
| F15 | Non-void functions can reach the end without a `return` (compiler warns) | `RoArm-M2_module.h:303` (`RoArmM2_shoulderJointCtrlRad`), `:806` (`maxNumInArray`) | Undefined behaviour. Only reached on arm (module 1) code paths | Fixed 2026-12-22: the missing returns added |
| F16 | The RoArm-M2 servo-bus probe runs on every boot, even on a WAVE ROVER with no arm. There is no ready signal | `WAVE_ROVER_V0.9.ino:151-173` | About 10.5 s boot and a `T:1005` error frame. Commands sent during `setup()` are answered late, with the IMU fields all 0 | Fixed 2026-12-22: servo check, move and torque reset skipped with module 0; ready 7.8–8.4 s after reset (measured, `T:160` `boot.ms`), and the log has a `ready in … ms` line |
| F17 | The code uses the ArduinoJson 6 API (`StaticJsonDocument`, `DynamicJsonDocument`, `containsKey`) but pins no version | `wave_rover.ino:2-4`, `wifi_ctrl.h:42`, `uart_ctrl.h` | Dozens of deprecation warnings under ArduinoJson 7. Output format differs by version (shorter floats in 7) | Builds on 7.4.3; not ported |
| F18 | Misleading or misspelt strings | `QMI8658.cpp:469` ("Position your ICM20948 flat" in the QMI8658 driver), `wifi_ctrl.h` ("cound not found"), `QMI8658reg.h:76` (`Tempearture`) | Confusing logs. The ICM20948 line suggests the wrong IMU is fitted | Open (cosmetic) |
| F19 | `serialCtrl()` loops `while (Serial.available() > 0)`, so `loop()` does not continue while input keeps arriving. Output-heavy commands sent faster than their replies fit in 115200 baud keep it there | `uart_ctrl.h:493-496` | **Measured**: `T:126` at 100 Hz with the stream on drops the `T:131` stream from 110 to 0.3 frames/s, and 99 % of `T:1002` replies repeat stale IMU data. The IMU update, OLED and the heartbeat check (all in `loop()`) stall too. Effect on the motor stop while driving not tested | Fixed 2026-12-22: at most 512 bytes and one command per pass; replies and stream frames are queued, never blocking. Measured over HTTP only (stream on: 509 frames in 5 s with `loop()` at 632 Hz); the serial flood case is not re-run ⚠️ |
| F23 | Wi-Fi names and passwords are kept as `const char*` pointers into the command's JSON buffer (or into `wifiDoc` after boot), not copied. `createWifiConfigFileByStatus()` clears `wifiDoc` and rebuilds it from those pointers | `wifi_ctrl.h:20-23,84-87,130,229,296` | The documented two-step setup (`T:403`, then `T:401` to save) writes `T:401`'s buffer, not the network you joined, to `/wifiConfig.json` ⚠️ (from source, not tried). `T:405` can print garbage after a join | Fixed 2026-12-22: names and passwords copied into buffers of their own; not exercised with a `T:407` ⚠️ |
| F20 | Boot calibration assumes the board is level and still: `autoOffsets()` averages 50 accel samples and sets the Z offset so `az` reads 980 (not 1000 mg); gyro bias comes from 50 samples 1 ms apart and is never updated | `QMI8658.cpp:496-522` | **Measured**: after a tilted boot, the rover lying flat read roll 21°, pitch 11°, \|a\| 1187 mg; a flat reset fixed it. Accel magnitude is 2 % low: the six-face test puts `az` at −22 mg offset while the sensor scale is within 0.3 % ([six-face](#six-face-accelerometer-calibration-2026-12-18)). Even after a flat, still boot, `gz` was 0.31 °/s off from the first minute (about 18° of heading per minute), and `gx` drifted −0.034 °/s per °C as the board warmed ([warm-up log](#gyro-warm-up-log-on-usb-power-2026-12-18)) | Open. Boot flat and still; calibrate accel and gyro bias on the server |
| F21 | Each accel and gyro axis is read as a separate 2-byte transfer while the chip updates at about 900 Hz; sync-sample mode is commented out | `QMI8658reg.h:6`, `QMI8658.cpp:62-68,355-361` | **Measured**: isolated spikes of 246–259 counts (±16 °/s) on `gy` (20 of 576 samples) and `gz` (6), none on `gx`. Over 20 minutes: `gy` 2.3 %, `gz` 0.9 %, `gx` none. 256 counts is a carry between the low and high byte, so the probable cause is low and high bytes from different samples ⚠️ | Fixed 2026-12-22: sample locking and one 20-byte read per sample. Measured, 400 `T:126` reads parked: spikes over 8 dps 16 (`gy`) and 10 (`gz`) before, 0 after ([diagnostics](diagnostics.md#imu-sample-locking)) |
| F22 | Magnetometer hard-iron offsets are hard-coded (`offset_x = −12`, y and z 0) and `calibrateMagn()` is commented out; `getData()` scales to µT with integer maths, dropping the 0.15 µT resolution | `IMU.cpp:18,58-59,77`, `AK09918.cpp:80-82` | **Measured** on a 180° turn: the horizontal field traces a circle centred at (−4.7, −24.8) µT with radius 19.6 µT, so the raw heading moved only 63°, and the fused yaw (which follows it) reported +64° | Open. Fit hard-iron offsets on the server from a full turn; integrate `gz` for heading |
