# Changes from vendor v0.9

Base: `reference/vendor-code/WAVE_ROVER_V0.9_firmware/` (Waveshare, GPL-3.0 lineage `ugv_base_general`).

| Date | Change | Files |
|---|---|---|
| 2026-12-16 | Copied into `firmware/wave_rover/`. `WAVE_ROVER_V0.9.ino` renamed to `wave_rover.ino` (Arduino needs the folder and sketch names to match). The prebuilt `build/` and the `data/` folder with vendor WiFi credentials were left out; `data/wifiConfig.json.example` added | all |
| 2026-12-17 | Temperature restored to match the shipped firmware: `T:1001` and `T:1002` `temp` = ESP32 die temperature (`temperatureRead()`). v0.9 had it commented out in `T:1001` and sent an unassigned 0 in `T:1002`. New `T:1002` key `imu_temp` = QMI8658 chip temperature (`QMI8658::read_temp()`, registers 0x33/0x34, 1/256 °C) | `ugv_advance.h`, `IMU_ctrl.h`, `IMU.h`, `IMU.cpp`, `QMI8658.h`, `QMI8658.cpp` |
| 2026-12-19 | New `{"T":145}` I²C bus scan: probes 0x08–0x77 on the ESP32 bus (SDA 32 / SCL 33, P1 header) with zero-length writes and replies `{"T":1006,"addr":["0x.."],"n":k}`. Added to check the SEN0628 ToF and JD RGB Eyes on P1 | `i2c_scan.h` (new), `json_cmd.h`, `uart_ctrl.h`, `wave_rover.ino` |
| 2026-12-19 | SEN0628 ToF and JD RGB Eyes on the P1 I²C header: `{"T":146}` reads one 8×8 frame (raw `Wire` reimplementation of the DFRobot_MatrixLidar protocol; stops the motors first, sets 8×8 mode on first use) → `T:1007`; `{"T":147,"e":n}` draws an eyes emote and `{"T":148}` sets one LED (index 0–17 only) → `T:1008` | `tof_eyes.h` (new), `json_cmd.h`, `uart_ctrl.h`, `wave_rover.ino` |
| 2026-12-19 | AS7341 spectral sensor on P1 (0x39): `{"T":149}` (optional `"g"` gain 0–10) → `T:1009` with F1–F8, clear, NIR raw counts. Raw registers, two SMUX passes, 50 ms each; LED driver switched off at init. SMUX tables from Adafruit_AS7341 (BSD) | `as7341.h` (new), `json_cmd.h`, `uart_ctrl.h`, `wave_rover.ino` |
| 2026-12-19 | SEN0610 C4001 radar on P1 (0x2A): `{"T":150}` (optional `"m"` 0 presence / 1 speed and range) → `T:1010` with presence or range, speed, energy. Starts the radar if stopped; stops the motors before a mode change or start (they block). Registers from DFRobot_C4001 (MIT). Never sends save or reset | `c4001.h` (new), `json_cmd.h`, `uart_ctrl.h`, `wave_rover.ino` |
