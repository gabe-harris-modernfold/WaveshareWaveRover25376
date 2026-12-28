# ESP32 JSON command set (complete)

**Authoritative source:** `json_cmd.h` and `uart_ctrl.h` in the vendor firmware
(`reference/vendor-code/WAVE_ROVER_V0.9_firmware/`, and upstream at
[waveshareteam/ugv_base_general](https://github.com/waveshareteam/ugv_base_general)).
Cross-checked against the [WAVE ROVER wiki](https://www.waveshare.com/wiki/WAVE_ROVER) and the
[RaspRover JSON page](https://www.waveshare.com/wiki/08_Sub-controller_JSON_Command_Set).

- **Framing:** one JSON object per line (`\n`), 115200 8N1 over USB-C or 40-pin UART. Over WiFi, use `GET http://<ip>/js?json=<url-encoded>`.
- **Python builders:** `core/wave_rover/commands.py`.
- **WR column:** behaviour on WAVE ROVER (`mainType 1`, no encoders, no arm, no gimbal unless fitted).

## Feedback frames (ESP32 → host)

| T | Name | Fields | Notes |
|---|---|---|---|
| 1001 | FEEDBACK_BASE_INFO | `L`, `R`, `r`, `p`, `y`, `temp`, `v` (+ arm `x,y,z,b,s,e,t,torB,torS,torE,torH` if module 1; `pan`,`tilt` if module 2) | **`temp` is commented out in v0.9** (`ugv_advance.h:398`), so a v0.9 source build does not send it. The firmware shipped on this unit **does**, and so does the project build since 2026-12-17: the ESP32 die temperature from `temperatureRead()`, about 68–72 °C at idle, coarse and uncalibrated (verified 2026-12-17, [parity check](../firmware/README.md#api-parity-project-build-vs-shipped-firmware-2026-12-17)). Treat it as optional. `L`/`R` are always 0 on WAVE ROVER, also while driving (bench, 2026-12-17). `v` is refreshed only every 10 s. With `T:131 cmd:1` the frame streams at about 79 Hz on stock and about 140 Hz on the project build; the 115200-baud link limits it. Over HTTP, `/js` returns this frame as the body when the command is `T:130` (`http_server.h:13-22`). On WR, `L`/`R` are **not usable** (probably ≈ 0, *unverified*). `leftCtrl()` sets them to the commanded PWM (`movtion_module.h:235`), but `getLeftSpeed()`/`getRightSpeed()` run every loop (`WAVE_ROVER_V0.9.ino:248,252`) and overwrite them from encoders that are never attached (`initEncoders()` commented out, `movtion_module.h:432`). Never use them as speed. `r`/`p`/`y` in degrees (Mahony fusion). `v` = INA219 load voltage (V). Sent continuously when `T:131 cmd:1`, or once on `T:130`. **Project build (2026-12-19):** while the background poller is on (`T:152`), each new P1 sensor reading rides once in the next `T:1001` as an object: `tof` `{d}`, `amg` `{th,t}`, `as` `{g,ms,max,F1…F8,clr,nir,sat}`, `rad` `{mode,run,init,pres or n,range,speed,energy}` (the same fields as `T:1007`/`1011`/`1009`/`1010`), or `{err}` once after a failed read. Frames without a new reading carry none of these keys. **Project build (2026-12-20):** once the ESP32 clock is valid (synced by SNTP or set with `T:155`), every frame also carries `utc` (UTC epoch seconds with milliseconds, e.g. `1766234567.250`); before that it is absent. Local time is not in the frame (derive it from `utc`, or read `local` from `T:155`). Measured 2026-12-20: `utc` agrees with `pool.ntp.org` to ~30 ms. The stream is limited by the serial link (~8 kB/s of `T:131` output whatever the content), so the field takes `T:1001` from 45 to 39 Hz while the sensor poller runs. **Project build (2026-12-20):** while any sensor is switched off with `T:156`, every frame carries `off` (e.g. `["amg","imu"]`); with `imu` or `ina` in it, `r`/`p`/`y` or `v` are frozen at their last readings |
| 1002 | FEEDBACK_IMU_DATA | `r`,`p`,`y`, `ax`,`ay`,`az`, `gx`,`gy`,`gz`, `mx`,`my`,`mz`, `temp`; `ms` in pushed frames | Reply to `T:126`. Accel is in **mg** (`az` reads 980 flat after a flat boot). Gyro is in **°/s** (0.0625 °/s steps; scale within about 1 %, checked against the calibrated magnetometer over a full circle), and counter-clockwise seen from above is positive `gz` (REP-103). Fused `y` moves the opposite way and follows the uncalibrated magnetometer. Mag is in **µT**, whole numbers (the driver scales raw × 0.15 with integer maths), with uncorrected hard-iron offsets. All measured 2026-12-17. Request/response gives about 38 replies/s (26 ms latency); poll at 25 Hz with the stream off ([measurements](../firmware/README.md#imu-streaming-and-raw-sensor-test-2026-12-17)). `temp` is the ESP32 die temperature (shipped firmware and project build; a plain v0.9 source build sends 0). **Project build only:** `imu_temp`, the QMI8658 chip temperature in °C (1/256 °C resolution, about 31 °C on the bench), the best on-board temperature **Project firmware 2026-12-23:** also pushed without a request after `{"T":131,"imu":10}`, one frame per new sample, then with `ms` (the board's `millis()` when the sample was taken) |
| 1003 | CMD_ESP_NOW_RECV | `mac`, `megs` | ESP-NOW message received |
| 1004 | CMD_ESP_NOW_SEND | `mac`, `status`, `megs` | status: 0 failed, 1 ok, 2 init error, 3 bad MAC, 4 add-peer failed, 5 peer added, 6 peer deleted, 7 send error, 8 sent |
| 1005 | CMD_BUS_SERVO_ERROR | `id`, `status` | Bus servo fault |
| 1006 | FEEDBACK_I2C_SCAN | `n`, `addr` (hex strings), `name` (parallel to `addr`: `mag`, `radar`, `tof`, `spec`, `oled`, `speech`, `ina219`, `eyes`, `thermal`, `imu`, `baro`, or `?`), `us` (bus time), `q`, and `new` / `lost` (addresses that appeared or vanished since the previous scan, only when non-empty) | **Project firmware only** (added 2026-12-19, `firmware/wave_rover/i2c_scan.h`). Reply to `T:145` |
| 1007 | FEEDBACK_TOF_FRAME | `ok`, `d` (64 zone distances, row-major Y0X0…Y7X7, mm assumed, 4000 = no target ⚠️) or `err` | **Project firmware only** (`tof_eyes.h`). Reply to `T:146`. `err`: −1 timeout, −2 module fail, −3 wrong echo, −4/−7 bad length, −5 no ACK |
| 1008 | FEEDBACK_EYES | `ok`, then `e` + `nack` (`T:147`), `i` (`T:148`), `w` LEDs written + `nack` (`T:153` frame), or `frames`, `ms`, `n` (`T:153` animation); `err` text on a bad request | **Project firmware only** (`tof_eyes.h`). Reply to `T:147` / `T:148` / `T:153` |
| 1009 | FEEDBACK_AS7341 | `ok`, `g`, `ms`, `max`, `F1`…`F8`, `clr`, `nir`, `sat` (raw counts), `led` (mA, only when the reading was lit) or `err` | **Project firmware only** (`as7341.h`). Reply to `T:149`. `err`: −1 bus error, −2 wrong chip ID, −3 SMUX timeout, −4 no data, −7 switched off (`T:156`) |
| 1010 | FEEDBACK_C4001 | `ok`, `mode`, `run`, `init`, then `pres` (mode 0) or `n` + `range` m, `speed` m/s (negative = approaching), `energy` (mode 1, values only when `n` = 1); `started` if the call started it; `cfg` when asked for or written (below); or `err` | **Project firmware only** (`c4001.h`). Reply to `T:150`. `err`: −1 bus error, −2 mode did not change, −3 bad setting value, −4 settings write outside speed mode, −7 switched off (`T:156`). `cfg` in speed mode: `thr` (raw, 0.1 units), `min`, `max` (cm), `micro` (0/1); in presence mode: `trig`, `keep` (0–9), `delay` (0.01 s), `hold` (0.5 s), `min`, `max`, `trange` (cm) |
| 1011 | FEEDBACK_AMG8833 | `ok`, `ave` (twice-moving-average 0/1), `th` (thermistor °C), `t` (64 pixel °C, row-major) or `err` | **Project firmware only** (`amg8833.h`). Reply to `T:151`. `err` −1 bus error, −7 switched off (`T:156`) |
| 1012 | FEEDBACK_SENSOR_STREAM | `tof`, `amg`, `as`, `rad` (interval ms, 0 = off), `fb` (T:1001 streaming on), `fbms` (its extra delay), `imums` (interval of the pushed IMU frames, only while they are on; 2026-12-23), `present` (sensors in the presence map), `reads`, `errs` (counts since boot), `off` (sensors switched off with `T:156`, only when there are any: skipped, interval kept) | **Project firmware only** (`sensor_poll.h`). Reply to `T:152` |
| 1013 | FEEDBACK_EYES_ENGINE | `ok`, `on` (engine drawing the eyes), `auto` (auto emote), `e` and `name` (emote shown, 1–20), `why` (what made auto pick it, or `manual` / `auto off`), `br` (master brightness %), `present` (eyes answer at 0x50), `nack` (LED writes not acknowledged since boot), `fl` (light flashes switched on), `fln` (flashes started since boot), `led` (the AS7341 board answers at 0x39), `lerr` (failed writes to its LEDs, only once there are any); `names` and `flashes` with `"list":1`. Errors: `ok:0`, `err` | **Project firmware only** (`eyes_emote_ctrl.h`). Reply to `T:154` |
| 1014 | FEEDBACK_NTP | `ok`, `on` (SNTP enabled), `run` (SNTP client started), `sta` (STA Wi-Fi link up), `valid` (clock after 2024-01-01), `src` (`ntp`, `host` or empty: what last set the clock this boot), `epoch` (UTC seconds, 3 decimals), `local` (wall time in `tz`, empty until valid), `tz`, `srv`, `age` (seconds since the clock was last set, −1 if never), `n` (SNTP syncs this boot). Errors: `ok:0`, `err` | **Project firmware only** (`ntp_time.h`). Reply to `T:155` |
| 1015 | FEEDBACK_SENSOR_POWER | `ok`, `amg`, `as`, `rad`, `oled`, `imu`, `ina`, `eyes`, `tof` (1 on, 0 off; `tof` is always 1; `eyes` is 0 from the moment it is asked off; `wind` = ms left of the eyes' wind-down while it plays, `wake` = ms left of their wake-up), `fail` (keys whose chip did not answer the change, or `tof` if asked to switch off; only when `ok` is 0) | **Project firmware only** (`sensor_sleep.h`). Reply to `T:156` |
| 1016 | FEEDBACK_OTA | `ok`, `build` (git commit at build time, `+` = uncommitted edits), `elf` (first 16 hex of the ELF SHA-256), `part` (running slot `app0`/`app1`), `state` (`valid`, `pending` = on trial after an update, `new`, `undef` after a USB flash), `key` (update key set 0/1), `sta` (home Wi-Fi link up), `slot` (bytes an image may have), `size` (running image bytes), `last` (result of the last upload this boot), `up` (s since boot), `nonce` (when asked) or `err` | **Project firmware only** (`ota_update.h`). Reply to `T:157` and the body of `POST /update` (`ok` + `msg` `rebooting`, or `err`). On serial also `msg` `update started` and `new build on trial` |
| 1017 | FEEDBACK_SENSOR_HIST | Summary: `win` (30000 ms), `now` (board `millis()`), `utc` (once the clock is valid), `s` → per sensor `n` (readings in the window), `cap` (ring size), `iv` (poller interval ms, 0 off; `imu` 100), `span` (ms from oldest to newest in the window), `age` (ms since the newest, −1 if none). Readings: `s`, `now`, `utc`, `cols`, `n`, `more` (1 = newer rows remain), `rows` oldest first, each `[t, …]` with `t` = board ms. Columns: `tof` `[t,[64 mm]]`; `amg` `[t,th,[64 °C]]`; `as` `[t,g,F1…F8,clr,nir,sat]`; `rad` `[t,mode,run,pres,n,range,speed,energy]` (null where the mode has no such field); `imu` `[t,r,p,y,ax,ay,az,gx,gy,gz,mx,my,mz]` (units as `T:1002`). Wall time of a row = `utc − (now − t)/1000`. Errors: `ok:0`, `err` | **Project firmware only** (`sensor_hist.h`). Reply to `T:158` |
| 1018 | FEEDBACK_SPEECH | `ok`, `st` (`idle`, `ack`, `talk`), `left` (characters still queued), `q` (queue size, 1024), `err` (frames the module refused), `absent` 1 when 0x40 is not in the presence map, `msg` with `ok` 0 | **Project firmware only** (2026-12-21). Reply to `T:159` |
| 1019 | FEEDBACK_DIAG | `ok`, `build`, `up` (s), `boot` {`n` boots since power-on, `reason` (`poweron`, `sw`, `panic`, `int_wdt`, `task_wdt`, `brownout`, …), `ms` (time `setup()` took), `streak` (crashes in a row), `crash` (record written at this boot)}, `loop` {`hz`, `max_ms` longest pass, `slow` passes over 250 ms, `n` passes counted, `nap` 1 while the web server's 1 ms sleep per pass is on (2026-12-23)}, `heap`, `heap_min`, `heap_blk` (largest free block), `ser` {`bad` lines not JSON, `ovf` lines too long, `drop` serial copies of HTTP replies left out, `fb` `T:1001` stream frames sent, `baud` the line's speed, `trial` ms left of a speed on trial, `imu` pushed IMU frames sent and `imu_skip` samples left out because the line was busy (the last four since 2026-12-23)}, `cmd` {count per source `serial`/`http`/`espnow`/`mission`, `bad_http`, `espnow_drop`, `last` T code}, `imu` {`mode` `lock`/`plain`/`none`, `n` samples, `err` bus errors, `skip` no new sample, `mag_err`, `down` 1 while it does not answer, `khz` bus speed of the IMU read (400 or 100) and `fell` 1 when it went back to 100 on its own (2026-12-23)}, `pwr` {`v`, `ma`, `mw`}, `guard` {`on`, `trips` motor cuts, `stall` longest silence of `loop()` ms}, `wifi` {`sta`, `rssi`, `drops`}, `log` {`keep`, `echo`, `err`, `warn` this boot, `pos`}, `crashes` (records in flash), `tasks` `[[name, runs, average µs, longest µs], …]` | **Project firmware only** (`diag.h`, 2026-12-22). Reply to `T:160`. See [diagnostics](../firmware/diagnostics.md) |
| 1020 | FEEDBACK_LOG | Reply: `ok`, `boot`, `now` (board ms), `utc` (once the clock is valid), `keep`, `echo`, `lines` `[[board ms, letter, text], …]` oldest first (letter `E`, `W`, `I`, `D`, or `B` for a boot line), `n`, `next` (pass as `since` to read on), `more` (1 = newer lines remain). Live line on serial: `{"T":1020,"ms":…,"l":"W","m":"text"}` | **Project firmware only** (`rover_log.h`, `diag.h`, 2026-12-22). Reply to `T:161`, and sent unasked on serial for lines at the `echo` level (warnings and errors by default) |
| 1021 | FEEDBACK_CRASH | List: `ok`, `boot` {`n`, `reason`, `crash`}, `dump` {`size` bytes in the core-dump partition (0 none), `seen` 1 once a record was made from it}, `recs` (one short entry per record: `n`, `reason`, `build`, `utc`, `up`, `stage`, `stall`, `dump` {`task`, `pc`}), `nonce` when asked. One record (`rec`): also `rst` (reset codes of both cores), `boot`, `streak`, `old` (made from a dump left by an earlier run; no black box), `box` 0 (no black box survived), `cmd` or `last` {`T`, `src`, `ms`} (the command running, or the last one finished), `heap`, `heap_min`, `v`, `pwm`, `sta`, `rssi`, `loop_max`, `cut` (the motor guard had cut the motors), `dump` {`task`, `pc`, `cause`, `vaddr`, `bt` (backtrace addresses), `corrupt`, `elf` (first 16 hex of the build's ELF SHA-256)}, `log` (the lines before the reset) | **Project firmware only** (`crash_box.h`, `diag.h`, 2026-12-22). Reply to `T:162` |
| 1022 | FEEDBACK_SERIAL_LINK | `baud` (the speed in force once this reply has gone out), `was` (the speed before), `trial` (ms left in which a JSON line must arrive at `baud`; 0 = none), `boot` (115200), `rates` (the speeds that can be asked for), `err` (the speed asked for is not on the list) | **Project firmware only** (`serial_link.h`, 2026-12-23). Reply to `T:163` |
| 139 reply | speed rate | `T:139`, `L`, `R` | Reply to `T:139` (`movtion_module.h:112`; seen on the rover 2026-12-28: `{"T":139,"L":1,"R":1}`) |

Example from a real unit, as seen in community logs:
`{"T":1001,"L":0,"R":0,"r":-1.2,"p":0.8,"y":143.5,"temp":31.2,"v":11.83}`

## Chassis motion

| T | Name | Example | Parameters | WR |
|---|---|---|---|---|
| 1 | CMD_SPEED_CTRL | `{"T":1,"L":0.5,"R":0.5}` | L/R; firmware PWM = value × 512 × rate | **Use this.** ±0.5 = ±100 % PWM. Accepts larger values (they saturate) . Project firmware 2026-12-22 limits the PWM to ±255 in the driver (defect F5). **Project firmware 2026-12-23:** an optional `"fb"` key makes the command answer with a reading, so driving and reading is one round trip: `"fb":130` (or `1`) → the `T:1001` frame, as `T:130` gives it; `"fb":126` → the `T:1002` IMU frame. Same on T:11 and T:13. Without the key there is no reply, as before; stock firmware ignores the key. The reply is the reading, not a receipt (a T:1 whose L or R is not a number is ignored and still answers). **Checked on the unit** 2026-12-23 with zero-power commands (T:1, T:11, T:13): same round trip as the read alone |
| 11 | CMD_PWM_INPUT | `{"T":11,"L":164,"R":164}` | ±255 raw PWM | Debug. Optional `"fb"`, see T:1 |
| 13 | CMD_ROS_CTRL | `{"T":13,"X":0.1,"Z":0.3}` | X m/s, Z rad/s | Works **open loop**: `L = X − Z·0.125/2` then same path as T:1. X = 0.5 gives full PWM. Not a true m/s command. Optional `"fb"`, see T:1 |
| 2 | CMD_SET_MOTOR_PID | `{"T":2,"P":20,"I":2000,"D":0,"L":255}` | PID gains (defaults P 20, I 2000) | No effect (no encoders) |
| 136 | CMD_HEART_BEAT_SET | `{"T":136,"cmd":3000}` | Heartbeat ms | Motion stops after this long with no motion command. Only T:1, T:11 and T:13 reset it. **Unvalidated:** `HEART_BEAT_DELAY` is a signed `int` compared with an unsigned `millis()` difference (`movtion_module.h:394,405`), so a negative value such as `-1` effectively **disables the failsafe** and `0` stops motion between commands. Hosts should only send 200..3000 |
| 138 | CMD_SET_SPD_RATE | `{"T":138,"L":1,"R":1}` | Per-side multiplier | Trim veer, e.g. `L:0.98` if the left side is fast |
| 139 | CMD_GET_SPD_RATE | `{"T":139}` | n/a | Returns the rates |
| 140 | CMD_SAVE_SPD_RATE | `{"T":140}` | n/a | Persist the rates |
| 900 | CMD_MM_TYPE_SET | `{"T":900,"main":1,"module":0}` | main 1 WR / 2 UGV02 / 3 UGV01; module 0 none / 1 arm / 2 gimbal | Sets wheel/track constants. Keep `main:1` |

## Display, IO, sensors

| T | Name | Example | Notes |
|---|---|---|---|
| 3 | CMD_OLED_CTRL | `{"T":3,"lineNum":0,"Text":"hi"}` | Lines 0–3. Project firmware: the screen goes dark 1 min after boot; this lights it again for 1 min |
| −3 | CMD_OLED_DEFAULT | `{"T":-3}` | Restore status screen (project firmware: also lights a screen that went dark by itself, for 1 min) |
| 132 | CMD_LED_CTRL | `{"T":132,"IO4":255,"IO5":255}` | PWM on GPIO 4/5 at 200 Hz (12 V switch outputs on boards that have them). **Project firmware from 2026-12-22 ignores it** (`REAR_BRIDGE_PINS`): the pins belong to the [motor card's](../drivetrain/motor-card.md) rear motors |
| 126 | CMD_GET_IMU_DATA | `{"T":126}` | Returns `T:1002` |
| 127 | CMD_CALI_IMU_STEP | `{"T":127}` | Keep still about 5 s. Stores offsets |
| 128 | CMD_GET_IMU_OFFSET | `{"T":128}` | n/a |
| 129 | CMD_SET_IMU_OFFSET | `{"T":129,"x":-12,"y":0,"z":0}` | n/a |
| 130 | CMD_BASE_FEEDBACK | `{"T":130}` | One `T:1001` . Project firmware 2026-12-22: always answers (it used to answer nothing inside the stream interval set by `T:142`) |
| 145 | CMD_I2C_SCAN | `{"T":145}` or `{"T":145,"q":1}` | **Project firmware only** (not stock v0.9). Probes 0x08–0x77 on the ESP32 bus with zero-length writes (`q`:1 probes only the known addresses, eleven since 0x40 `speech` was added on 2026-12-21: with ten it took 1.6 ms of bus time instead of 15.9 ms on this unit) and returns one `T:1006` with a name per address. The result also updates the presence map the sensor poller reports; a quick scan at boot fills it first, e.g. `{"T":1006,"addr":["0x0C","0x30","0x3C","0x42","0x50","0x6B"],"n":6}` (this unit, 2026-12-19) |
| 146 | CMD_TOF_FRAME | `{"T":146}` | **Project firmware only.** One SEN0628 8×8 frame (0x30) as `T:1007`. **Stops the motors first**. The first call after boot asks for a frame first: if the module is still in 8×8 mode (it keeps its mode while powered, so after an ESP32 reset it usually is) that frame is used. Otherwise it sets 8×8 mode and blocks about 9 s (3.8 s mode change + 5 s settle). The poller does the same check in the background right after boot |
| 147 | CMD_EYES_EMOTE | `{"T":147,"e":1}` | **Project firmware only.** JD RGB Eyes (0x50) still emote (for the animated ones use `T:154`): 0 off, 1 happy, 2 sad, 3 angry, 4 surprised, 5 calm. Happy confirmed on the unit; eye order and in-eye mirroring not yet checked ⚠️ |
| 148 | CMD_EYES_LED | `{"T":148,"i":0,"r":7,"g":0,"b":0}` | **Project firmware only.** One eyes LED, index 0–17 only (index 30 would rewrite the eyes' address), levels 0–7 |
| 149 | CMD_AS7341_READ | `{"T":149}`, `{"T":149,"g":8}` or `{"T":149,"led":8}` | **Project firmware only.** One AS7341 (0x39) reading, F1–F8 + clear + NIR, 2 × 50 ms; gain 0–10 (0.5×…512×, default 128×). LEDs off for the reading (an emote light flash in flight is switched off for it), unless `"led"` asks for them: 4–20 mA, even values, on for this reading only (not yet tried on the unit ⚠️). Takes about 0.17 s |
| 150 | CMD_C4001_READ | `{"T":150}` or `{"T":150,"m":1}`; `{"T":150,"cfg":1}`; `{"T":150,"thr":n,"min":cm,"max":cm,"micro":0\|1,"save":1}`; `{"T":150,"restart":1}` | **Project firmware only.** One SEN0610 radar (0x2A) reading in its current mode; `m` 0 presence / 1 speed and range switches first (blocks ~1.5 s, **stops the motors**). Starts the radar if it is stopped. `cfg` adds the detection settings to the reply. `thr`/`min`/`max`/`micro` (speed mode) write them; **without `save` they change nothing** (the module runs on the settings in its flash and reloads them on a restart, measured 2026-12-20); `save`:1 saves them to the module's flash: **persistent**, 0.5 s, stops the motors. As found: `thr` 10, `min` 0, `max` 1200, `micro` 1; **saved 2026-12-20: `thr` 40, `micro` 0** ([why](../sensors/README.md#sen0610-settings-and-the-noisy-speed-2026-12-20-mounted-in-the-hood)). Leave a few seconds after a save before the next radar command (the module went silent for 3–5 s after save + two restarts). `restart`:1 stops and starts the radar (0.4 s, stops the motors) |
| 151 | CMD_AMG8833_READ | `{"T":151}`, `{"T":151,"ave":1}` | **Project firmware only.** One AMG8833 (0x69) 8×8 thermal frame in °C. The first call after boot sets it up and waits 300 ms; later calls take about 50–60 ms. `"ave":1`/`0` first turns the sensor's own twice-moving-average output on/off (Grid-EYE AVE register via the 0x1F unlock sequence; RAM only, off at boot, re-applied after a re-init, used by the background poller too). Built 2026-12-20, not yet run on the board ⚠️ |
| 152 | CMD_SENSOR_STREAM | `{"T":152,"tof":200,"amg":200,"as":1000,"rad":100}` | **Project firmware only.** Background read interval per P1 sensor in ms, 0 = off (boot default); keys left out are kept, `{"T":152}` only reports. Minimums: tof 100, amg 100, as 200, rad 50. Readings go out inside `T:1001` (see above), so turn the flow on with `T:131`. Never blocks and never stops the motors; never changes the radar mode or the AS7341 gain. Replies `T:1012` |
| 153 | CMD_EYES_CUSTOM | `{"T":153,"p":"<27 or 54 digits>"}` or `{"T":153,"a":["…","…"],"ms":120,"n":0}` | **Project firmware only.** Custom eyes frame from the client. A frame is octal digits, three per LED (r g b, 0–7): 27 digits = the left eye's 9 LEDs row-major, mirrored onto the right; 54 = all 18 LEDs by index. `p` draws one frame now (only LEDs that change are written; `f`:1 rewrites all). `a` plays up to 8 frames, `ms` 20–10000 per frame, `n` loops (0 = until the next eyes command), in the background; the last frame stays on. Any `T:147`/`148`/`153` replaces a running animation |
| 154 | CMD_EYES_ENGINE | `{"T":154}`, `{"T":154,"auto":0}`, `{"T":154,"e":2,"ms":6000}`, `{"T":154,"name":"happy"}`, `{"T":154,"on":0}`, `{"T":154,"br":60}`, `{"T":154,"fl":0}`, `{"T":154,"flash":"pop"}` | **Project firmware only.** JD RGB Eyes emote engine: 22 animated emotes that blend into each other ([list and behaviour](../payloads/jd-rgb-eyes.md#emote-engine-animated-emotes-2026-12-20)). **Auto emote is on at boot**: the rover picks the emote from what it is doing (picked up: flashing red crosses, *alarmed*, until it is set down). `"auto":0` switches that off, `"auto":1` on. `"e"` 1–22 or `"name"` shows an emote: with auto on it holds for `"ms"` (default 6000, 0 = until changed) and auto then carries on; with auto off it stays. `"on":0` switches the engine off and the eyes dark. `"br"` 0–100 is master brightness. `"fl":0` / `"fl":1` switches the [light flashes](../payloads/jd-rgb-eyes.md#light-flashes-on-the-spectral-boards-leds-2026-12-20) off / on (on at boot): short patterns on the AS7341 board's white LEDs, at most 20 mA, that auto emote fires only with its *sparkle* moment (golden glittering eyes, "sparkling for you", at least 2 min apart, only with somebody in view); `"flash"` 1–8 or a name (pop, heartbeat, triple, swell, flicker, fade, landing, twinkle) plays one now, and is refused with `ok:0` while one is playing. `{"T":154}` alone only reports. `T:147`, `T:148` and `T:153` switch the engine off so they own the LEDs; any `T:154` with `on:1`, `auto` or `e` hands the eyes back. Never blocks, never touches the motors. Replies `T:1013` |
| 155 | CMD_NTP_TIME | `{"T":155}`, `{"T":155,"srv":"192.168.1.10"}`, `{"T":155,"tz":"EST5EDT,M3.2.0,M11.1.0"}`, `{"T":155,"on":0}`, `{"T":155,"epoch":1766234567.25}`, `{"T":155,"sync":1}` | **Project firmware only.** Wall-clock time. The board has no RTC, so the clock starts at 1970 on power-up; it survives `T:600` but not a power cycle. SNTP starts by itself the first time the rover is on a network in STA or AP+STA mode (`T:403`/`404`/`407`) and lwIP then re-syncs hourly; nothing blocks. Default server `pool.ntp.org`; `"srv"` sets another (name or IP, e.g. the [project server](../../project/architecture.md)), saved to NVS. `"tz"` is a POSIX TZ string for `local` in the `T:1014` reply, saved to NVS; default `<-04>4` (fixed UTC−4, owner 2026-12-20; no daylight saving). `"on":0/1` switches SNTP off/on (saved). `"epoch"` sets the clock from the host (UTC seconds, fraction allowed, after 2024-01-01): the way to give it time in AP-only mode. `"sync":1` asks for a sync now. A bad field changes nothing. `{"T":155}` alone only reports. Replies `T:1014` |
| 156 | CMD_SENSOR_POWER | `{"T":156}`, `{"T":156,"amg":0}`, `{"T":156,"amg":0,"as":0,"rad":0,"oled":0}`, `{"T":156,"imu":1}`, `{"T":156,"all":0}`, `{"T":156,"all":0,"ina":1}` | **Project firmware only.** Switches each I²C chip into its own low-power mode (0) or back on (1); keys left out keep their state. `amg` AMG8833 sleep mode (4.5 → 0.2 mA); `as` AS7341 LEDs off and PON clear (< 5 µA; no emote light flashes while off); `rad` C4001 stop (not saved; current while stopped not published ⚠️); `oled` SSD1306 display and charge pump off (the screen keeps updating in its RAM; it also goes off by itself 1 min after boot; picking the rover up lights it until 1 min after it is set down, unless this command switched it off; and `"oled":1` keeps it on until a reset); `imu` QMI8658C accel + gyro off and AK09918C power-down; `ina` INA219 power-down; `eyes` JD eyes: a wind-down first (tired, sleepy, tired, sleepy, asleep, about 12 s), then dark with the emote engine off, as `T:154` `"on":0`; any eyes command stops the wind-down. `"eyes":1` (also mid wind-down, or with the eyes already lit) plays a wake-up, *sleepy*, *surprised*, *curious*, *happy* (about 9 s), and restarts auto emote's idle clock so it does not go straight back to *asleep*. `"all":0` is sleep mode: every key off at once (`"all":1` wakes them all); a key given with it wins for that one. While off a sensor is not read: `T:149`/`150`/`151` reply `err` −7, the `T:152` poller skips it but keeps its interval, and `imu`/`ina` freeze `r`/`p`/`y` (and every IMU value, also for auto emote) or `v`. The SEN0628 ToF has no known low-power mode: `"tof":0` is refused, unplug it. Kept in RAM: all on after a reset. Blocks at most about 0.3 s (an AMG8833 start-up in flight) and never touches the motors. Replies `T:1015` |
| 157 | CMD_OTA | `{"T":157}`, `{"T":157,"nonce":1}`, `{"T":157,"ok":1}`, `{"T":157,"key":"<64 hex>"}` | **Project firmware only.** Firmware update over Wi-Fi ([firmware README](../../../firmware/README.md#update-over-wi-fi)). Status; `nonce` hands out a single-use nonce (120 s) for signing the next `POST /update`; `ok` accepts the running build and ends its trial (rollback window); `key` sets the 32-byte update key in NVS, **USB serial only** (refused over HTTP, ESP-NOW and from mission steps), `"key":""` removes it and turns updates off. Use `firmware/tools/ota.py` rather than these by hand. Replies `T:1016` |
| 158 | CMD_SENSOR_HIST | `{"T":158}`, `{"T":158,"s":"tof"}`, `{"T":158,"s":"imu","since":123456,"n":50}`, `{"T":158,"clr":1}` | **Project firmware only.** The last 30 s of each sensor, kept in RAM ring buffers on the ESP32. `tof`, `amg`, `as`, `rad` keep every reading the background poller (`T:152`) takes, so they fill only while that sensor's interval is on; the one-shot reads (`T:146`/`149`/`150`/`151`) are not kept. `imu` is sampled every 100 ms all the time. Ring sizes 160 (tof, amg, as), 320 (rad), 310 (imu): at a poller interval under 190 ms (rad: 95 ms) the ring fills before 30 s and `span` shows the shorter window. `{"T":158}` gives a summary; `"s"` the readings of one sensor; `"since"` only rows after that board time (page on from the last row's `t`); `"n"` at most that many rows; `"clr":1` empties every ring. **Over HTTP** the reply is streamed (chunked), the whole window by default: a full `tof` or `amg` window at 200 ms is about 40–50 kB. **Over serial** a request without `"n"` returns at most 8 (tof, amg), 40 (as), 60 (rad) or 25 (imu) rows, about 2 kB, because every byte blocks `loop()` at 115200 baud; page with `"since"`. Costs 67 kB of RAM (globals 51.6 → 118.8 kB of 327.7 kB). Compiles and checked on the PC; **not flashed yet** ⚠️. Replies `T:1017` |
| 159 | CMD_SPEECH | `{"T":159,"say":"text"}`, `{"T":159,"v":0-9,"s":0-9,"t":0-9}`, `{"T":159,"stop":1}`, `{"T":159}` | **Project firmware only** (2026-12-21, `firmware/wave_rover/speech.h`). Drives the DFR0760 speech module on P1 (0x40, I²C mode). `say` appends English ASCII text to a 1024-character queue (one command carries about 230 characters, the command document being 256 bytes, so send long text as several commands); `loop()` feeds it to the module a sentence or line at a time without blocking. `v`/`s`/`t` (volume, speed, tone) go out as the module's own `[vN]`/`[sN]`/`[tN]` tags ahead of the next text. `stop` silences it and drops the queue. Replies `T:1018`. **Flashed 2026-12-21** (USB, COM3): full and quick scans name 0x40 `speech` (quick scan 1.7 ms with eleven addresses); an eight-line poem (271 chars, `v` 5) went out in five chunks with 0 refused frames, the module reporting busy for about 6 s per 60–70-character line and 1.5 s for the last word, 29.6 s in all. Owner heard it clearly (2026-12-21) |
| 160 | CMD_DIAG | `{"T":160}`, `{"T":160,"tasks":0}`, `{"T":160,"rst":1}`, `{"T":160,"i2c":0}`, `{"T":160,"nap":0}` | **Project firmware only** (2026-12-22). Board health and the time each `loop()` task takes. `tasks:0` leaves the task table out (about 550 B instead of 1.0 kB); `rst:1` starts the loop timings again after the reply. Replies `T:1019`. **Checked on the unit** 2026-12-22. Added 2026-12-23, both for this boot only, **checked on the unit**: `i2c:0` reads the IMU at 100 kHz instead of 400 kHz (`1` puts 400 back); `nap:1` puts back the web server's 1 ms sleep per `loop()` pass (`0`, the boot default after a 15-minute soak, leaves it out: about 7,350 passes a second against 930). See [diagnostics](../firmware/diagnostics.md#loop-speed-switches-2026-12-23) |
| 161 | CMD_LOG | `{"T":161}`, `{"T":161,"n":20}`, `{"T":161,"since":4711}`, `{"T":161,"boot":1,"lvl":2}`, `{"T":161,"keep":4,"echo":0}`, `{"T":161,"clr":1}` | **Project firmware only** (2026-12-22). The event log: a 4 kB ring in RTC memory that a reset does not clear (a power cycle does). `n` the last n lines (with `since`, the first n after it); `since` only lines after that position; `boot:1` this boot only; `lvl` only lines at least that severe (1 error … 4 debug); `keep` the level kept from now on (3 at boot); `echo` the level also sent on serial as it happens (2 at boot, 0 none); `clr:1` empties it. Over HTTP the reply is streamed, the whole log by default; over serial a request without `n` returns the last 20 lines. Replies `T:1020`. **Checked on the unit** over HTTP 2026-12-22 |
| 162 | CMD_CRASH | `{"T":162}`, `{"T":162,"n":1}`, `{"T":162,"clr":1}`, `{"T":162,"clr":1,"dump":1}`, `{"T":162,"nonce":1}`, `{"T":162,"test":"panic","sure":1}` | **Project firmware only** (2026-12-22). Crash records in `/crash/<n>.json` (the newest 6), written at the boot after a panic, watchdog or brown-out. No argument: the list. `n`: one record in full. `clr:1` deletes the records, with `dump:1` the core dump too. `nonce:1` adds a single-use nonce (60 s) for `GET /coredump?sig=<hex>`, `sig` = HMAC-SHA256(update key, `"wave-rover-dump1\|" + nonce`), home-network address only, refused while a wheel has power. `test` (`panic`, `abort`, `int_wdt`, `stall`) with `sure:1` crashes the board on purpose a second later; refused while a wheel has power or a build is on trial. Use `firmware/tools/crash.py`. Replies `T:1021`. **All four tests and the dump download checked on the unit** 2026-12-22 |
| 163 | CMD_SERIAL_LINK | `{"T":163}`, `{"T":163,"baud":921600}`, `{"T":163,"baud":921600,"trial":1000}`, `{"T":163,"baud":115200}` | **Project firmware only** (2026-12-23). The serial line's speed, for a host on the UART. No argument: report. `baud` (115200, 230400, 460800, 500000, 576000, 921600, 1000000, 1500000 or 2000000): the board answers at the present speed, then switches. A speed above 115200 is on trial: a JSON line must arrive at it within `trial` ms (300 to 30000, default 3000) or the board returns to the speed it had. Bytes that are not text with no command for 2 s also send it back to 115200. Not stored: every boot starts at 115200. Works over HTTP too (to look at, or put back, a line nobody can talk to). Replies `T:1022`. **Command, trial and fallback checked on the unit over Wi-Fi** 2026-12-23; reception at the fast speeds not verified ⚠️. See [serial link](serial-link.md) |
| 131 | CMD_BASE_FEEDBACK_FLOW | `{"T":131,"cmd":1}`, `{"T":131,"imu":10}` | Continuous `T:1001` on serial (default off in v0.9). **Project firmware 2026-12-23:** the stream sends at most one frame per 10 ms (the IMU's read period; faster frames repeated the same attitude), and `imu` pushes a `T:1002` frame for every new IMU sample, no closer together than the given ms (10 to 60000, `0` off), each with `ms` (the board's `millis()` at the sample). A command with `imu` and no `cmd` leaves the `T:1001` stream as it is. A frame the line has no room for is left out. Measured on the unit as frames queued: 34 a second at 115200 baud, 75 at 230400, 89 (every sample) at 921600. See [serial link](serial-link.md) |
| 142 | CMD_FEEDBACK_FLOW_INTERVAL | `{"T":142,"cmd":50}` | Extra delay (ms) between flow frames. Default 0 (about 110 frames/s on the project build of 2026-12-17; at most one per 10 ms since 2026-12-23); 10 / 20 / 50 ms gave 71 / 47 / 18 frames/s (2026-12-17) |
| 143 | CMD_UART_ECHO_MODE | `{"T":143,"cmd":0}` | Echo received commands (firmware default **on**, `uartCmdEcho = 1`) |
| 605 | CMD_INFO_PRINT | `{"T":605,"cmd":1}` | 0 quiet, 1 debug text (default), 2 flow feedback |

## Modules: pan-tilt (gimbal)

| T | Name | Example | Notes |
|---|---|---|---|
| 4 | CMD_MODULE_TYPE | `{"T":4,"cmd":2}` | 0 none, 1 RoArm-M2-S, 2 gimbal (the WR wiki says 3; source says 2) |
| 133 | CMD_GIMBAL_CTRL_SIMPLE | `{"T":133,"X":0,"Y":0,"SPD":0,"ACC":0}` | X −180..180, Y −30..90 (°). Servo IDs: pan 2, tilt 1 |
| 134 | CMD_GIMBAL_CTRL_MOVE | `{"T":134,"X":45,"Y":45,"SX":300,"SY":300}` | n/a |
| 135 | CMD_GIMBAL_CTRL_STOP | `{"T":135}` | n/a |
| 137 | CMD_GIMBAL_STEADY | `{"T":137,"s":1,"y":0}` | IMU stabilisation |
| 141 | CMD_GIMBAL_USER_CTRL | `{"T":141,"X":0,"Y":0,"SPD":300}` | −1 / 0 / 1 jog, 2,2 = centre |

## Modules: RoArm-M2-S arm (servo IDs 11–15)

| T | Name | Example |
|---|---|---|
| 100 | CMD_MOVE_INIT | `{"T":100}` |
| 101 | CMD_SINGLE_JOINT_CTRL | `{"T":101,"joint":1,"rad":0,"spd":0,"acc":10}` |
| 102 | CMD_JOINTS_RAD_CTRL | `{"T":102,"base":0,"shoulder":0,"elbow":1.57,"hand":1.57,"spd":0,"acc":10}` |
| 103 | CMD_SINGLE_AXIS_CTRL | `{"T":103,"axis":2,"pos":0,"spd":0.25}` |
| 104 | CMD_XYZT_GOAL_CTRL | `{"T":104,"x":235,"y":0,"z":234,"t":3.14,"spd":0.25}` |
| 1041 | CMD_XYZT_DIRECT_CTRL | `{"T":1041,"x":235,"y":0,"z":234,"t":3.14}` |
| 105 | CMD_SERVO_RAD_FEEDBACK | `{"T":105}` → x,y,z,t,torB,torS,torE |
| 106 | CMD_EOAT_HAND_CTRL | `{"T":106,"cmd":3.14,"spd":0,"acc":0}` |
| 107 | CMD_EOAT_GRAB_TORQUE | `{"T":107,"tor":200}` (max 1000) |
| 108 / 109 | Joint PID set / reset | `{"T":108,"joint":3,"p":16,"i":0}` / `{"T":109}` |
| 110 | CMD_SET_NEW_X | `{"T":110,"xAxisAngle":0}` |
| 111 | CMD_DELAY_MILLIS | `{"T":111,"cmd":3000}` (mission step delay) |
| 112 | CMD_DYNAMIC_ADAPTATION | `{"T":112,"mode":1,"b":60,"s":110,"e":50,"h":50}` |
| 113 | CMD_SWITCH_CTRL | `{"T":113,"pwm_a":-255,"pwm_b":-255}` ("not for UGV") |
| 114 | CMD_LIGHT_CTRL | `{"T":114,"led":255}` ("not for UGV") |
| 115 | CMD_SWITCH_OFF | `{"T":115}` |
| 121 / 122 | Joint angle (deg) single / all | `{"T":122,"b":0,"s":0,"e":90,"h":180,"spd":10,"acc":10}` |
| 123 | CMD_CONSTANT_CTRL | `{"T":123,"m":0,"axis":0,"cmd":0,"spd":3}` |
| 124 / 125 | EoAT type / geometry | `{"T":124,"mode":0}`, `{"T":125,"pos":3,"ea":0,"eb":20}` |
| 144 | CMD_ARM_CTRL_UI | `{"T":144,"E":100,"Z":0,"R":0}` |
| 210 | CMD_TORQUE_CTRL | `{"T":210,"cmd":0}` |

Arm geometry constants (from `ugv_config.h`): L1 126.06 mm, L2A 236.82, L2B 30.00, L3A 280.15, L3B 1.73, L4A 67.85 (edge mount), L4B 5.98.

## Flash files and missions (LittleFS)

| T | Name | Example |
|---|---|---|
| 200 | CMD_SCAN_FILES | `{"T":200}` |
| 201 | CMD_CREATE_FILE | `{"T":201,"name":"file.txt","content":"..."}` |
| 202 | CMD_READ_FILE | `{"T":202,"name":"file.txt"}` |
| 203 | CMD_DELETE_FILE | `{"T":203,"name":"file.txt"}` |
| 204–208 | Append / insert / replace / read / delete line | `{"T":205,"name":"f","lineNum":3,"content":"c"}` |
| 220 | CMD_CREATE_MISSION | `{"T":220,"name":"mission_a","intro":"..."}` |
| 221 | CMD_MISSION_CONTENT | `{"T":221,"name":"mission_a"}` |
| 222 | CMD_APPEND_STEP_JSON | `{"T":222,"name":"boot","step":"{\"T\":131,\"cmd\":1}"}` |
| 223 / 224 | Append step from feedback / delay | `{"T":224,"name":"mission_a","delay":3000}` |
| 225–231 | Insert / replace / delete steps | see source |
| 241 | CMD_MOVE_TO_STEP | `{"T":241,"name":"mission_a","stepNum":3}` |
| 242 | CMD_MISSION_PLAY | `{"T":242,"name":"mission_a","times":-1}` (−1 = loop) |
| 602 / 603 | Boot mission info / reset | `{"T":602}` / `{"T":603}` |

`boot.mission` runs at power-up. Use it to set feedback flow, heartbeat or ESP-NOW mode persistently.

## ESP-NOW

| T | Name | Example | Notes |
|---|---|---|---|
| 300 | CMD_BROADCAST_FOLLOWER | `{"T":300,"mode":1}` / `{"T":300,"mode":0,"mac":"AA:.."}` | Accept broadcast (default) or whitelist one leader |
| 301 | CMD_ESP_NOW_CONFIG | `{"T":301,"mode":3}` | 0 none, 1 group leader, 2 single leader, 3 follower (default) |
| 302 | CMD_GET_MAC_ADDRESS | `{"T":302}` | n/a |
| 303 / 304 | Add / remove peer | `{"T":303,"mac":"FF:FF:FF:FF:FF:FF"}` | n/a |
| 305 | CMD_ESP_NOW_GROUP_CTRL | `{"T":305,"dev":0,"b":0,"s":0,"e":1.57,"h":1.57,"cmd":0,"megs":"hello"}` | `b,s,e,h` = arm joints. `cmd:1` means `megs` is a JSON command to execute |
| 306 | CMD_ESP_NOW_SINGLE | `{"T":306,"mac":"FF:FF:FF:FF:FF:FF","dev":0,"b":0,"s":0,"e":0,"h":0,"cmd":1,"megs":"{\"T\":1,\"L\":0.2,\"R\":0.2}"}` | Broadcast or unicast. WiFi must be STA or AP+STA |

## WiFi

| T | Name | Example |
|---|---|---|
| 401 | CMD_WIFI_ON_BOOT | `{"T":401,"cmd":3}` (0 off, 1 AP, 2 STA, 3 AP+STA) |
| 402 | CMD_SET_AP | `{"T":402,"ssid":"UGV","password":"12345678"}` |
| 403 | CMD_SET_STA | `{"T":403,"ssid":"net","password":"pw"}` |
| 404 | CMD_WIFI_APSTA | `{"T":404,"ap_ssid":"UGV","ap_password":"12345678","sta_ssid":"net","sta_password":"pw"}` |
| 405 | CMD_WIFI_INFO | `{"T":405}`. The reply has **no `T` key**: `ip`, `rssi` (dBm, of the network the rover has joined), `mac`, `wifi_mode_on_boot`, `sta_ssid`, `ap_ssid`, and **`sta_password` and `ap_password` in plain text**, so never log or store the whole reply (keys read off the unit over HTTP, 2026-12-22; `wifi_ctrl.h:377`). Rover Deck polls it every 2 s for `rssi` only |
| 406 | CMD_WIFI_CONFIG_CREATE_BY_STATUS | `{"T":406}` → `wifiConfig.json` |
| 407 | CMD_WIFI_CONFIG_CREATE_BY_INPUT | `{"T":407,"mode":3,"ap_ssid":"UGV",...}` |
| 408 | CMD_WIFI_STOP | `{"T":408}` |

To join a home network, send one `T:407` (joins and saves in the same call), not `T:403` then `T:401`/`T:406`: the
firmware keeps the network name and password as pointers into the last command's buffer, so a second command can save
the wrong values (defect F23, [firmware](../firmware/README.md)). `firmware/tools/wifi_join.py` does this and prompts
for the password. Verified 2026-12-18: the rover joined as 192.168.4.79 and answered `/js` from the Deck. While
connecting, `T:407` blocks the main loop for up to 15 s.

**HTTP replies (project firmware, 2026-12-20).** `/js` returns as its body whatever the command put in the reply buffer:
the vendor feedback frames (`T:130` → `T:1001`, `T:126` → `T:1002`, and so on) and every project reply (`T:145`–`T:158`,
for example `T:152` → `T:1012`; `T:158` streams its `T:1017` reply as a chunked body). A command with no reply returns `null`. Since 2026-12-22 the reply goes out as one TCP segment, a `/js` argument that is not JSON is counted and logged (it still returns `null`), and the serial copy of an HTTP reply is left out when the serial transmit buffer has no room for it. `GET /coredump` is the one signed read ([diagnostics](../firmware/diagnostics.md#crash-records-t162)). Earlier builds returned `null` for the project
commands, and the first project command after boot got the leftover boot-mission listing instead.

`data/wifiConfig.json` in the vendor source ships with Waveshare's office credentials and AP name `RoArm`. Replace it before building custom firmware.

## Bus servos and system

| T | Name | Example | Notes |
|---|---|---|---|
| 501 | CMD_SET_SERVO_ID | `{"T":501,"raw":1,"new":11}` | New servos are ID 1. Max 254; 255 = broadcast |
| 502 | CMD_SET_MIDDLE | `{"T":502,"id":11}` | ST series only |
| 503 | CMD_SET_SERVO_PID | `{"T":503,"id":14,"p":16}` | n/a |
| 600 | CMD_REBOOT | `{"T":600}` | n/a |
| 601 | CMD_FREE_FLASH_SPACE | `{"T":601}` | n/a |
| 604 | CMD_NVS_CLEAR | `{"T":604}` | Fixes WiFi problems. Reboot afterwards |

## Recommended host start-up sequence

```json
{"T":143,"cmd":0}
{"T":605,"cmd":0}
{"T":131,"cmd":1}
{"T":142,"cmd":50}
{"T":136,"cmd":1000}
```

This turns echo and debug text off, turns flow feedback on every ~50 ms, and tightens the heartbeat to 1 s.
Then stream `{"T":1,...}` at ≥ 5 Hz.

A host on the UART that wants every IMU sample (the Orange Pi Zero 2W bridge) uses the project firmware's fast line
instead: `SerialTransport.fast_link(921600)`, then `{"T":131,"imu":10}`. See [serial link](serial-link.md).
