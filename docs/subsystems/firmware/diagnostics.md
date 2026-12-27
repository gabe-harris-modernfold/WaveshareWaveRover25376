# Firmware diagnostics: loop timing, event log, crash records

Project firmware only (`firmware/wave_rover/`, build of 2026-12-22). What the ESP32 records about itself, how to read
it, and how the main loop is laid out since that build. Every number on this page was measured on the unit on
2026-12-22 (rover parked, on battery at 11.8 V, home Wi-Fi at −44 dBm) unless marked otherwise.

| Question | Command | PC tool |
|---|---|---|
| Is the board healthy? How long does each part of `loop()` take? | `{"T":160}` → `T:1019` | `python firmware/tools/crash.py health` |
| What happened, in order? | `{"T":161}` → `T:1020` | `python firmware/tools/crash.py log` |
| Did it crash? Where? | `{"T":162}` → `T:1021` | `python firmware/tools/crash.py`, `crash.py show <n>` |
| The full core dump | `GET /coredump?sig=…` | `python firmware/tools/crash.py dump` |
| Round-trip time of commands over Wi-Fi | n/a | `python firmware/tools/perf_probe.py --n 100` |

The tools take the rover's address from `~/.wave_rover/ota.json` (the one `ota.py` last used) or `--host`. Field lists
are in the [command set](../communication/json-command-set.md).

## The main loop

`loop()` is one call, `schedRun()` (`sched.h`), over a table of tasks in `wave_rover.ino`:

| Task | Period | Does |
|---|---|---|
| `serial` | every pass | One command from USB/UART serial (at most 512 bytes of input per pass) |
| `http` | every pass | The web server: `/js`, `/update`, `/coredump` |
| `module` | every pass | Arm or gimbal (nothing with module 0) |
| `espnow` | every pass | One message received over ESP-NOW |
| `wheels` | 10 ms | Encoder speed and PID (the PID only runs on the UGV01 main type) |
| `guard` | every pass | Finishes a stop the motor guard made |
| `oled` | 500 ms | Voltage line on the OLED, every 10 s, only when it changed; switches the screen off 1 min after boot, or after the rover was last held |
| `imu` | 10 ms | One IMU sample and the attitude filter |
| `hist` | every pass | IMU into the 30 s history every 100 ms |
| `sensors` | every pass | Background P1 sensor reads (the poller, `T:152`) |
| `eyes` | every pass | Eyes animation and emote engine |
| `time` | 250 ms | Starts SNTP once the home network is up |
| `ota` | 100 ms | Accepts a build on trial, or rolls it back |
| `speech` | every pass | Feeds the speech module |
| `feedbk` | every pass | The `T:131` stream of `T:1001` frames |
| `hbeat` | every pass | Heartbeat stop |
| `power` | 1 s | Battery voltage, current, power; ESP32 temperature |
| `diag` | 1 s | Black box, low-heap and low-battery warnings |
| `logecho` | every pass | Event-log lines to serial |

Nothing is pre-empted: a task that blocks still blocks the pass. The table times every task, `T:160` reports the run
count, average and longest time of each, and a pass over 250 ms is logged with the task that took longest.

Measured (build of 2026-12-22; since 2026-12-23 it is about 7,350 passes a second and 1.04 ms, see
[loop speed switches](#loop-speed-switches-2026-12-23)): 600–840 passes a second; the IMU task takes 2.9 ms every 10 ms (one 20-byte I²C transfer at 100 kHz,
plus the magnetometer every second time); the longest pass is about 200–250 ms, once, when a new build is accepted
(a flash write); after that the longest in a 5 s window was 20.6 ms (an OLED redraw). Free heap 63–65 kB, lowest
seen 49.5 kB.

### What changed in the loop, and what it bought

| Change | Before | After |
|---|---|---|
| IMU read | 6 separate 16-bit reads, 3 I²C transactions each, plus 2 for the magnetometer, on **every** pass | One transaction per sample, every 10 ms, with the chip's sample locking (below) |
| Serial copy of an HTTP reply | Written with a blocking print: an 866-byte `T:1001` held `loop()` for about 75 ms | Queued in a 4 kB transmit buffer; left out if the buffer has no room for all of it (`ser.drop` in `T:160` counts) |
| `T:131` stream | Every frame written with a blocking print, which set the pace of `loop()` | A frame is queued only when the transmit buffer is nearly empty: still about 100 frames/s (the line rate, 509 frames in 5 s), with `loop()` at 632 Hz meanwhile |
| HTTP reply | Header and body as two TCP segments | One segment, `TCP_NODELAY` |
| Reply text | Serialised twice (serial, then HTTP) through `String`s | Serialised once into a fixed buffer |
| Battery | Read every 10 s, by the OLED code (F13) | Read every second; `T:160` has voltage, current and power |
| Boot | Servo check, move and torque reset on every boot, with no servo fitted (F16) | Skipped with module 0: ready 7.8–8.4 s after reset, Wi-Fi join included |

Round trips of one command per HTTP connection from the PC (100 each, ms; `firmware/backups/perf-*.json`):

| Command | Poller | Before: median / p90 / max | After: median / p90 / max |
|---|---|---|---|
| `T:126` (197 B) | off | 42.2 / 59.9 / 115.9 | 19.0 / 32.8 / 42.9 |
| `T:130` (113 B) | off | 34.0 / 52.4 / 82.0 | 20.2 / 35.0 / 51.6 |
| `T:152` (173 B) | off | 42.0 / 60.8 / 100.6 | 21.2 / 38.5 / 47.7 |
| `T:405` (171 B) | off | 33.5 / 55.6 / 91.4 | 18.2 / 32.6 / 49.4 |
| `T:126` | ToF + AMG 200 ms, radar 100 ms | 44.4 / 69.2 / 115.2 | 23.0 / 38.0 / 49.5 |
| `T:130` (852 B with the sensor readings) | same | 71.0 / 87.2 / 112.6 | 22.5 / 38.0 / 55.5 |
| `T:152` | same | 45.9 / 63.0 / 75.5 | 24.2 / 59.9 / 158.1 |
| `T:405` | same | 41.6 / 106.5 / 269.9 | 22.4 / 35.1 / 49.7 |

"Before" is build `b55f98e-pins-nosleep`, measured the same evening on the same network.

### Loop speed switches (2026-12-23)

Measured on the unit on 2026-12-23 (parked, on battery at 11.7–11.8 V, home Wi-Fi at −49 dBm, sensor poller off;
`firmware/backups/perf-1223-*.json`). Both switches are set with `T:160`, last until the board restarts, and are
reported in `T:1019` (`imu.khz`, `loop.nap`).

**IMU read at 400 kHz** (`i2c_fast.h`, on at boot). The bus stays at 100 kHz; only the IMU task raises the clock
for its own read and puts 100 kHz back, as the OLED library already does around every redraw. The QMI8658C and the
AK09918C are rated for it (`hardware/datasheets/QMI8658C_QST.pdf` p. 23: fSCL 400 kHz;
`AK09918C_AKM.pdf` p. 7: Standard and Fast mode). If the IMU fails 5 reads in a row at 400 kHz the firmware goes
back to 100 kHz by itself, logs it and sets `imu.fell`; `{"T":160,"i2c":0}` switches it off by hand. The INA219 and
every P1 sensor are still read at 100 kHz: the P1 modules are not known to work faster, and the battery read is
3 ms once a second.

**The 1 ms nap** (off at boot since the soak below; `{"T":160,"nap":1}` puts it back). `WebServer::handleClient()`
in core 2.0.11 sleeps 1 ms in every pass with no client waiting, which is most of an idle pass. Without it core 1
never idles.

| | IMU at 100 kHz, nap on | IMU at 400 kHz, nap on | IMU at 400 kHz, nap off (boot default) |
|---|---|---|---|
| `imu` task, average / longest | 2.92 / 3.80 ms | 1.04 / 1.55 ms | 1.04 / 1.58 ms |
| `loop()` passes a second, during the probe's 30 requests a second | 1308 | 1591 | 6167 |
| `loop()` passes a second, idle | n/a | about 930 | about 7350 |
| `http` task, average | 506 µs | 464 µs | 58 µs |
| IMU read errors | 0 | 0 | 0 |
| `T:130` round trip, min / median / p90 (100 each) | 14.4 / 28.3 / 91.8 ms | 14.7 / 27.5 / 39.7 ms | 14.8 / 27.3 / 44.3 ms |

- **400 kHz is sound.** 14,545 samples with 0 bus errors, 0 skipped samples and 0 magnetometer errors; 400 `T:126`
  reads with the rover parked: no gyro value over 1.3 dps on any axis, so sample locking still holds.
- **The nap costs no current that can be seen.** Six alternating 18 s blocks, 42 readings of `pwr.ma` each way:
  187.1 mA with the nap, 188.2 mA without, against a spread of 16–34 mA within a block (the eyes and the radio).
  Any difference is under about 10 mA. The ESP32 die temperature reading went from 174 °F to 178 °F over those two
  minutes in both settings alike (the sensor is uncalibrated).
- **15-minute soak with the nap off** (`firmware/backups/soak-1223-nap0.json`, a reading every 15 s; from the
  third minute the Deck app was also polling, about 10 commands a second with the sensor poller on): 85,465 IMU
  samples with 0 read errors and no fall-back to 100 kHz; 2,772–7,471 passes a second, median 5,390; longest pass
  36 ms, none slow; free heap 64.7 kB at the start and 64.9 kB at the end (its low mark went from 56.1 to 41.8 kB
  once, when the Deck connected); 0 warnings, 0 Wi-Fi drops, 0 guard trips; 197 mA on average. The die temperature
  reading rose from 184 °F to 187 °F (189 °F at most), the IMU chip from 95.5 °F to 97.7 °F. Five minutes with the
  nap back on, the Deck gone: die 185–186 °F, IMU chip 97.2 °F, 202 mA. So the nap is worth 2 °F at most and no
  current, and it is off from boot in the build flashed after the soak (7,411 passes a second 22 s after boot).
  Only run parked ⚠️.
- **Neither changes a Wi-Fi round trip.** The fastest is 14 ms in all three columns and the median follows the
  network that day (27–33 ms; 19–22 ms the evening before). A round trip is one TCP connection per command; the
  loop is 1 ms of it at most. The p90 column is the network too, not the switches.

```
python firmware/tools/perf_probe.py --host <rover> --i2c 0 --nap 1   # as the build of 2026-12-22
python firmware/tools/perf_probe.py --host <rover> --i2c 1 --nap 1   # 400 kHz, with the nap
python firmware/tools/perf_probe.py --host <rover> --i2c 1 --nap 0   # the boot default: loop flat out
```

**One round trip for drive and read.** A motion command with `"fb":130` or `"fb":126` answers with the `T:1001` or
`T:1002` frame ([command set](../communication/json-command-set.md)). Checked on the unit with zero-power commands
only (`{"T":1,"L":0,"R":0,"fb":126}`; T:1, T:11 and T:13; the wheels were not driven): the frame comes back, and
the round trip is the same as the read alone (100 each: 29.0 ms median with `fb:126`, 30.0 ms for `T:126`, 32.0 ms
for a plain `T:1`). So a host that drives and reads halves its traffic. The Deck uses it
([guide](../../guides/rover-deck.md#the-link-one-writer-motion-first)).

### IMU: sample locking

The QMI8658C updates its data registers at 896.8 Hz. The vendor code read each axis as its own transfer, so now and
then the low byte came from one sample and the high byte from the next: lone ±16 dps spikes on a gyro axis (defect
F21). The chip has a fix for exactly this, SyncSample mode with its locking mechanism (datasheet ch. 13,
`hardware/datasheets/QMI8658C_QST.pdf`): reading `STATUSINT` with new data available freezes the sample until `GZ_H`
has been read. The firmware now switches it on after the vendor's boot calibration (AHB clock gating off with CTRL9
command 0x12, then `CTRL7` = 0x83) and reads `STATUSINT` … `GZ_H`, 20 bytes, in one transaction; the chip
temperature comes in the same read. If the mode does not come up (checked at boot by reading a dozen samples) it
falls back to a plain one-transaction read and says so in the log and in `T:160` (`imu.mode`: `lock`, `plain`,
`none`).

Measured, 400 `T:126` reads, rover parked: before, 16 spikes over 8 dps on `gy` (4.0 %) and 10 on `gz` (2.5 %);
after, **0 on every axis** (largest gyro value 1.8 dps). Fused angles over the same 17 s: pitch wandered over 2.4°
before and 0.7° after, yaw over 3.0° before and 1.4° after.

The attitude filter now gets the measured time between samples. The vendor code told it 48 ms while it ran every
pass, several times as often, so the gyro was integrated several times too fast (part of F7). Still as before: the
filter's integral term starts from zero on every call and the magnetometer is not calibrated, so **yaw is still not
a heading to rely on**. The fused angles have only been looked at with the rover parked ⚠️.

## Event log (`T:161`)

`rlog(level, "text", …)` (`rover_log.h`) appends a line to a 4 kB ring in RTC memory, which a reset does not clear
(a power cycle does). After a crash, a watchdog or a brown-out the lines from before it are still there, followed by
the new boot's lines. About 80 lines fit; the oldest fall out.

- Levels: 1 error, 2 warning, 3 info, 4 debug. Lines up to `keep` (3 at boot) go into the ring. Lines up to `echo`
  (2 at boot) are also sent on serial as they happen, as `{"T":1020,"ms":…,"l":"W","m":"…"}`, and only when the
  serial buffer has room, so logging never blocks.
- What is logged: each boot (a `B` line with the boot number, the reset reason and the build); how the IMU is read;
  Wi-Fi up, lost, not joined; a device joining or leaving the access point; an update's start, result, trial, accept
  and rollback; a restart by `T:600`; the heartbeat stopping driven wheels (at most every 10 s); the motor guard
  cutting in; `T:136` set to 0 or less; serial lines that are too long or not JSON; `/js` arguments that are not
  JSON; an I²C device that stops or starts answering; the IMU not answering; low heap (under 20 kB) and low battery
  (under 9.9 V), each at most once a minute; a loop pass over 250 ms; the first ESP-NOW command (then every 30 s);
  crash records written; `ready in … ms` at the end of `setup()`.

```
python firmware/tools/crash.py log            # all of it
python firmware/tools/crash.py log --boot     # this boot only
python firmware/tools/crash.py log --lvl 2    # warnings and errors
python firmware/tools/crash.py log --follow   # keep printing new lines
```

```
     0.029  BOOT   boot 1 sw build bb0fa54+
     5.438  info   imu: sample locking on
     5.999  info   no arm or gimbal set (module 0): servo start-up skipped
     7.445  info   wifi: home network up, 192.168.4.115
     7.778  info   ready in 7777 ms, heap 70488, 0 crash records
   190.794  warn   crash test: panic
     0.045  BOOT   boot 2 panic build bb0fa54+
     5.472  error  last run ended in panic, core dump saved
     5.515  warn   crash record 1 written (789 bytes)
```

The first column is the board's `millis()` in seconds; it starts again at each `BOOT` line.

## Crash records (`T:162`)

Two things survive a reset, and the next boot turns them into a file:

1. **The black box** (`crash_box.h`): a small struct in RTC memory that `loop()` keeps current. Which loop task was
   running, which command and from where (serial, HTTP, ESP-NOW, a mission step), the last command, uptime, wall
   time, free heap, battery voltage, wheel PWM, Wi-Fi state, the longest loop pass, whether the motor guard had cut
   in.
2. **The core dump**: ESP-IDF's own, already switched on in Arduino core 2.0.11 (ELF format, CRC32) and written to
   the 64 kB `coredump` partition of the stock partition table on any panic. It holds the registers and stack of
   every task.

At boot, after a reset that was not asked for (panic, interrupt or task watchdog, brown-out), or when the partition
holds a dump not seen before, `crashBootRecord()` writes `/crash/<n>.json` to LittleFS: the reset reason, the black
box, the dump's summary (crashed task, program counter, exception cause, backtrace addresses, the build's ELF id)
and the last 24 lines of the event log from before the reset. The newest 6 records are kept. After 5 crashes in a
row no more are written until the board has run for a minute, so a boot loop cannot wear the flash. A restart that
was asked for (`T:600`, an update, a rollback) is marked in the black box beforehand and is not a crash.

```
> python firmware/tools/crash.py show 1
Crash record 1: panic  (reset codes [12, 12], crash 1 in a row)
  build bb0fa54+, boot 1, up 190.8 s, 2026-12-22 21:08:17
  loop task running: diag
  last command finished: T:162 from http at 190292 ms
  heap 67184 (low 57200), battery 11.81 V, wheel PWM [0, 0], home Wi-Fi up, rssi -44, longest loop pass 226 ms
  crashed task: loopTask, PC 0x400d7529, cause 29 (store to a bad address), address 0x00000000
  backtrace (ELF 3708998331fd5b46.elf):
    0x400d7529: diagTick() at wave_rover/diag.h:85 (discriminator 1)
    0x400d84cc: schedRun() at wave_rover/sched.h:63
    0x400dafb7: loop() at wave_rover/wave_rover.ino:371
    0x401037c9: loopTask(void*) at …/cores/esp32/main.cpp:50
  event log before the reset:
    …
```

**Source lines.** A record carries addresses and the first 16 hex digits of the build's ELF SHA-256.
`firmware/tools/build.ps1` keeps the ELF of every build as `firmware/backups/elf/<those 16 digits>.elf` (the newest
8; git-ignored, about 18 MB each), and `crash.py` runs the toolchain's `xtensa-esp32-elf-addr2line` on the matching
one. A crash from a build whose ELF is gone shows raw addresses. `crash.py decode <addr…> [--elf <id or file>]` does
the same by hand.

**The full dump.** `crash.py dump` saves the core dump as an ELF core file under `firmware/backups/` and prints the
gdb command that opens it with every task's backtrace:

```
python firmware/tools/crash.py dump
"<…>\xtensa-esp32-elf-gdb.exe" "firmware\backups\elf\<id>.elf" "firmware\backups\coredump-<time>.elf" -ex "info threads" -ex "bt"
```

A dump holds stacks, and stacks can hold secrets (the update key while a signature is checked, Wi-Fi passwords), so
`GET /coredump` is not open like `/js`: only on the home-network address, and only with
`sig` = HMAC-SHA256(update key, `"wave-rover-dump1|" + nonce`), the nonce coming from `{"T":162,"nonce":1}`, single
use, good for 60 s. The key is the one `ota.py setkey` put on the rover over USB (`~/.wave_rover/ota_key`). Without
it the answer is 403 (checked: `no fresh nonce`).

**Checking it all.** `crash.py test <kind> --yes` crashes the board on purpose (`{"T":162,"test":"…","sure":1}`;
refused while a wheel has power or a new build is on trial). All four were run on the unit and each left a correct
record:

| Kind | What it does | Record |
|---|---|---|
| `panic` | Writes through a null pointer in the `diag` task | `panic`, `loopTask`, cause 29, backtrace `diagTick` ← `schedRun` ← `loop`; dump opened in gdb, 10 tasks |
| `abort` | Calls `abort()` | `panic`, backtrace `abort` ← `diagTick` |
| `int_wdt` | Interrupts off, then spins | `int_wdt`, PC in `diagTick` |
| `stall` | Spins with interrupts on: a stuck `loop()` | `panic` raised by the motor guard after 3 s (2 min outside the test), record says `loop stuck` and names the task |

The board was ready again 8–9 s after each (12.9 s once, in a later fifth test).

## Motor guard (`guard.h`)

The vendor heartbeat (stop after 3 s without a motion command) is checked inside `loop()`, so anything that held
`loop()` also held the stop (defect F2), and it read a clock that only the OLED code refreshed (F14, fixed: it reads
`millis()` now). The guard is a 50 ms `esp_timer` callback, outside `loop()`:

- **Cut:** `loop()` silent for 300 ms, a drive command in force, and the last motion command older than the
  heartbeat time plus 300 ms → all four H-bridge direction pins low. `loop()`, when it runs again, stops properly
  and logs `guard: loop() silent … ms`. With `loop()` healthy the guard never acts: the heartbeat stops first.
- **Reset:** no sign of life for 2 minutes → `abort()`, which leaves a core dump and a crash record naming the task
  that was stuck. Long jobs that are fine (an update's upload, a Wi-Fi join, a mission, the mission delay `T:111`)
  report in, so they do not trip it.
- A heartbeat set to 0 or less with `T:136` still switches the failsafe off, guard included (F1 is unchanged; it is
  now logged as a warning). Never send it.
- Missions keep the vendor behaviour: a step may start the wheels and a later step stop them.

Checked on the unit: with a zero-power drive command in force (`{"T":1,"L":0,"R":0}`) and `loop()` stuck (the
`stall` test), the guard cut in before the reset (crash record `cut` 1). **Not checked with the wheels turning** ⚠️.
`T:160` `guard`: `on`, `trips`, and `stall`, the longest silence of `loop()` it has seen (about 190–250 ms, at the
end of `setup()`).

## Other changes that came with it

- **Serial input** (`uart_ctrl.h`): a fixed 1535-byte line buffer in place of a `String` that grew without limit
  (F3); at most 512 bytes and one command per pass, so a flood on serial cannot starve the heartbeat (F19); lines
  that are too long or not JSON are counted and logged instead of vanishing. 2 kB receive and 4 kB transmit
  buffers. **Not exercised on hardware yet** (the unit was not on USB) ⚠️; `firmware/tools/api_parity.py capture`
  over USB is the check.
- **ESP-NOW** (`esp_now_ctrl.h`): the receive callback (Wi-Fi task) only copies the message, as many bytes as
  arrived, into a 3-message queue; `loop()` runs it (F4). Not exercised ⚠️. The
  default is still "follower, obey any broadcast": anything in radio range that speaks the protocol can drive the
  rover. `{"T":301,"mode":0}` in the boot mission switches ESP-NOW off; worth doing if it is not used.
- **Wi-Fi names and passwords** are copied into buffers of their own (F23). Not exercised with a `T:407` ⚠️.
- **PWM is limited to ±255** (F5): `T:1` beyond ±0.5 and `T:11` beyond ±255 are full speed, no longer a wrapped duty.
- **`T:130` always answers.** It used to share the stream's interval gate (`T:142`) and answer nothing inside it.
- **`T:405`** writes its serial copy as one whole line (it had no line end).
- **Memory**: the sketch's static data is within about 0.7 kB of the linker's limit (the 30 s sensor history takes
  most of it). New buffers go on the heap or get smaller; a build that fails with `dram0_0_seg overflowed` has hit it.
- **A late I²C scan** 15 s after boot adds devices that were not up yet at the boot scan (boot is now shorter).

## Files

| File | What |
|---|---|
| `firmware/wave_rover/sched.h` | Loop task table runner and timings |
| `firmware/wave_rover/i2c_fast.h` | The IMU read at 400 kHz on a 100 kHz bus |
| `firmware/wave_rover/serial_link.h`, `baud_trial.h` | The serial line's speed, `T:163` ([serial link](../communication/serial-link.md)); `baud_trial.h` is plain C++ with PC checks |
| `firmware/wave_rover/rover_log.h`, `log_ring.h` | Event log; the ring is plain C++ and tested on the PC (`python firmware/host_tests/run.py`) |
| `firmware/wave_rover/crash_box.h` | Black box, reset reason, core-dump summary, crash records |
| `firmware/wave_rover/guard.h` | Motor guard |
| `firmware/wave_rover/diag.h` | `T:160`, `T:161`, `T:162`, the 1 s battery and black-box ticks, the dump signature check |
| `firmware/wave_rover/proj_reply.h` | One reply buffer for serial and HTTP; printed (streamed) replies |
| `firmware/tools/crash.py` | PC side of all of it |
| `firmware/tools/perf_probe.py` | Round-trip timing and the `T:160` task table; `--poller` runs it with the Deck's SCOPE poller settings and restores them; `--i2c`, `--nap` set the loop speed switches first |
