# CLAUDE.md: AI context for the WAVE ROVER repo

This repository describes and controls one physical machine: the **Waveshare WAVE ROVER** (SKU 25376), a 4WD skid-steer
robot with an ESP32 "General Driver for Robots" board and a 3S UPS power module. Before answering questions about
the robot or changing code, load the context below.

## Read in this order

1. `docs/project/architecture.md`: system split (Orange Pi Zero 2W robot node + server).
1. `docs/ai-context/robot-overview.md`: one-page summary and the ten facts that matter most.
2. `docs/ai-context/robot-spec.md`: master spec table with sources (single source of truth for numbers).
3. `docs/subsystems/<name>/README.md`: chassis, drivetrain, power, controller, sensors, communication, host-computer, firmware, payloads.
4. `docs/subsystems/communication/json-command-set.md`: every JSON `T` command and feedback frame (from firmware source).
5. `docs/bom.md`: parts, ICs, every connector/cable type, upgrades.
6. `docs/known-issues.md` and `docs/references/community-field-review.md`: real-world behaviour.
7. `docs/modes/local-mode.md` / `docs/modes/ros-mode.md`: depending on the task.
8. `docs/ai-context/open-questions.md`: what is unknown. Never invent values listed there.

Deep references: `hardware/chips.md` + `hardware/datasheets/` (every chip, with datasheet), `hardware/schematics/*.md` (schematic transcriptions), `geometry/dimensions.md` (measured from DXF),
`reference/vendor-code/WAVE_ROVER_V0.9_firmware/` (stock firmware source: `json_cmd.h`, `uart_ctrl.h`, `movtion_module.h`,
`ugv_config.h`), `docs/subsystems/drivetrain/wiring.md` (motor-system module and wiring diagram), `docs/subsystems/drivetrain/motors.md` (N20 motors + encoder upgrade), `docs/subsystems/drivetrain/current-sensing.md` (per-motor current sensing plan), `docs/subsystems/drivetrain/motor-shroud.md` (printed PETG motor shroud / bracket, `cad/shroud.py`), `docs/subsystems/drivetrain/motor-card.md` (4 × INA219 + rear TB6612, one flat layer in a printed snap box on the bottom plate under the battery pack, `cad/motor_card.py`), `docs/subsystems/controller/driver-plate.md` (printed plate on the deck standoffs carrying the driver board + I²C board, `cad/driver_plate.py`; the current build), `docs/subsystems/sensors/huskylens2.md` (HUSKYLENS 2 AI camera: every capability), `docs/subsystems/sensors/imu-vibration-sensing.md` (IMU vibration: tread signature, carpet/floor detection, QMI8658 settings), `docs/subsystems/payloads/unihiker-k10.md`, `docs/related-products/rasprover.md`, `docs/guides/arduino-ide-setup.md`, `docs/guides/first-power-on.md` (first power-on checklist, incl. running without cells).

## Project decisions

- **Mission** ([goals](docs/project/goals.md)): locate and monitor a user, act as a sensor node in a larger system, and haul things (pull a battery pack or sensor rig, move trash). Pulling is motor/traction-limited, so use wheeled trailers.

- **KEY ARCHITECTURE: thin robot, heavy server.** On-robot host = **Orange Pi Zero 2W** (Allwinner H618, 1 GB RAM, dual-band Wi-Fi, 2 × USB-C; owner 2026-12-26, replaces the planned Raspberry Pi Zero 2 W; on order, nothing tested on it yet): serial bridge to the ESP32, LiDAR/camera forwarding, link-loss watchdog. **All deep processing (SLAM, Nav2, vision, ML) runs on an off-robot server.** Never design for on-robot SLAM/ML. See `docs/project/architecture.md`, `docs/project/decisions.md`, `docs/guides/orange-pi-setup.md`. No Jetson.
- Host header pins 3/5 (Orange Pi TWI1) are wired onto the ESP32's I²C bus. Never enable the `pi-i2c1` overlay; use the ESP32 feedback or the add-on bus `pi-i2c2` (pins 27 SDA / 28 SCL). `/dev/i2c-N` numbers do not match the bus names (`/dev/i2c-3` can be the ESP32's bus): look the bus up first.
- Host header pins 8/10 (UART0, the ESP32 link) are the Orange Pi's Linux debug console by default; the console must be freed first.

## Facts that are easy to get wrong

- **No wheel encoders.** Speed control is open-loop PWM. No wheel odometry.
- `{"T":1,"L":l,"R":r}`: the firmware computes PWM = l × 512 (×trim), so ±0.5 = ±100 %. **Not m/s.**
- `{"T":13,"X":v,"Z":w}` *does* work on the WAVE ROVER, but open-loop: it converts with track 0.125 m into the same ×512 PWM path.
- Firmware heartbeat: motors stop after `HEART_BEAT_DELAY` = 3000 ms without a motion command (`T:136` changes it).
- Feedback `T:1001` `L`/`R` are **not usable** on WAVE ROVER: per v0.9 source they are overwritten every loop from unattached encoders (probably ≈ 0, unverified on hardware). `r`/`p`/`y` are degrees.
- Never send `T:136` with a value ≤ 0: the firmware does not validate it, and a negative value disables the motion failsafe.
- Geometry: track 0.125 m (firmware; measured wheel centres 0.1267 m, the vendor STL has 0.1299 m), wheelbase 0.097 m (DXF), wheel Ø 80.0 × 43.3 mm (measured), 860 g. The product page's "chassis height 33.7 mm" is ground clearance; the deck is 88.5 mm up.
- **Pulling capacity is tiny**: about 0.7 kgf (7 N) at most, and only at stall (0.09 kgf continuous at rated torque). The N20 motors and the 860 g of traction both limit it. A second H-bridge does **not** increase it; only higher-torque motors (BOM #2) plus a driver with the current headroom do. Derived estimate ⚠️, not measured.
- Realistic top speed ≈ 0.85 m/s (the 1.25 m/s claim is unsupported). Motor table says 66 rpm but the name says 200 rpm; 200 matches measurements.
- Module type for the gimbal is `T:4 cmd:2` (firmware); the WAVE ROVER wiki wrongly says 3.
- IMU: QMI8658C + AK09918C, Mahony fusion. Yaw is unreliable (the filter's integral term resets every call, magnetometer calibration is commented out; vendor firmware also fixes dt at 0.048 s, the project build of 2026-12-22 measures it and reads the IMU every 10 ms with sample locking, which removed the ±16 dps torn gyro reads).
- Project firmware static RAM is nearly full (about 0.7 kB spare, `dram0_0_seg`): new firmware buffers go on the heap.
- ESP32 Arduino core must be **2.0.11** (core 3.x breaks the LEDC calls).

## Code map

- `core/wave_rover/commands.py`: builders for each JSON command.
- `core/wave_rover/transport.py`: `SerialTransport` (115200) and `HttpTransport` (`/js?json=`).
- `core/wave_rover/rover.py`: high-level `Rover` API with keep-alive.
- `core/wave_rover/kinematics.py`: twist (v, ω) → `T:1` wheel commands.
- `local/`: local-mode CLI, keyboard teleop, and gamepad teleop for the Steam Deck (`teleop_gamepad.py`, see `docs/guides/steam-deck-teleop.md`). `ir_tof_video.py grab` pulls the board's 30 s rings (`T:158`) and renders a thermal-over-ToF WebM video into `out/ir_tof/`; it never sends a motion command. `tof_cal.py record --wall 1.0` records the parked rover facing a wall and reports the ToF's scale, axis or line of sight, height, pitch, roll and noise (`docs/guides/tof-calibration.md`); reads only, checked on made-up frames (`test_tof_cal.py`); run on the rover 2026-12-23, results in `docs/subsystems/sensors/README.md`.
- `deck/`: **Rover Deck**, the full-screen Steam Deck controller app (`rover_deck.py` holds the app logic; `link.py` is the one thread that talks to the rover, motion ahead of polls, see the guide's "Inside the app"; `theme.py` colours and tap rectangles, `widgets.py` shared drawing with its text and paint-once caches, one `page_*.py` per page, `wifi_signal.py` the Deck's own Wi-Fi signal, `demo.py` the fake rover; `install.sh`, safety drills in `test_deck.py`, link drills in `test_link.py`; `deploy.py` updates the Deck from the PC over key-only SSH on port 2222, set up once by `setup_ssh.sh`; `deploy.py --diag` runs `diagnose.sh` there and prints its report; `session_log.py` writes a log per run; `preview.py` renders any page to a PNG on the PC, no Deck or rover needed). Y steps dash → DATA (graphs, `sensor_log.py`) → SCOPE → RECORDINGS (`page_rec.py` and `recorder.py`: RB records what the thermal camera and ToF show into files kept only on the Deck, `~/.local/share/rover-deck/recordings/`, and the page lists, plays and deletes them; drills in `test_rec.py`). SCOPE (perception: a top-down plan and a ToF drive view to steer by, radar, thermal, light, compass; hold A for a scan spin that maps the openings round the rover; `perception.py`, `gyro_filter.py` takes the firmware's lone ±16 dps torn gyro reads out of `gz` near rest, thermal in-between frames `heat_flow.py`, people tracked over time by `person_track.py`; a tap on the CONTACT card switches on the tracking spin, `track_spin.py`: a burst every 30 s that turns the rover to a person and creeps to measuring range, the one move made with nothing held; `human_trials.py` records, scores and tunes it, and its `drive-2s` trial (needs `--drive`) is the one recording tool that moves the rover; see `docs/guides/human-sensing-trials.md`). See `docs/guides/rover-deck.md` and the spec `docs/project/deck-app-spec.md`.
- `testbot/`: private test harness (sim user plus sim AI agent against a simulated rover; Sim mode only in v1; `python -m testbot run`). See `docs/guides/testbot.md` and `docs/project/testbot-spec.md`. Results are simulated, never measured.
- `firmware/`: working copy of the ESP32 sketch (`wave_rover/`) plus a local arduino-cli toolchain (ESP32 core 2.0.11 pinned in `firmware/.arduino`). `firmware/tools/{setup,build,flash,ota,monitor,backup,restore}.ps1`; see `firmware/README.md`. Edit this copy, never `reference/`.
- `firmware/wave_rover/eyes_emote.h` + `eyes_emote_ctrl.h`: JD eyes emote engine (22 procedural emotes that blend, auto emote on at boot, `{"T":154}` → `T:1013`; picked up: flashing red crosses until set down; the AS7341 board's white LEDs flash only with the occasional golden "sparkle" attention moment, at least 2 min apart, `"fl":0` switches them off). `eyes_emote.h` is plain C++ shared with the PC simulator `firmware/eyes_sim/` (`python firmware/eyes_sim/eyes_sim.py sheet|gif|timeline|stats`, checks in `test_eyes.py`). See `docs/subsystems/payloads/jd-rgb-eyes.md` and `docs/guides/eyes-simulator.md`.
- `firmware/wave_rover/ota_update.h` + `firmware/tools/ota.py` / `ota.ps1`: firmware update over Wi-Fi (`POST /update`, signed with a key set once over USB by `ota.py setkey`; `{"T":157}` → `T:1016`; a new build stays on trial and rolls back unless accepted). The first build with it, and partition changes, still need USB. See `firmware/README.md#update-over-wi-fi`.
- `firmware/wave_rover/sensor_hist.h`: 30 s RAM history of the poller readings and the IMU (every 100 ms), `{"T":158}` → `T:1017` (summary, or one sensor's rows paged with `since`/`n`; streamed as a chunked HTTP body). Numbered 156/1015 before the merge with sensor power (`T:156`) and OTA (`T:157`).
- `firmware/wave_rover/sched.h`, `rover_log.h` + `log_ring.h`, `crash_box.h`, `guard.h`, `diag.h` + `firmware/tools/crash.py`: the loop as a timed task table (`loopTasks[]` in `wave_rover.ino`), an event log that survives resets (`rlog()`; `{"T":161}` → `T:1020`), crash records with the core dump's backtrace (`{"T":162}` → `T:1021`, signed `GET /coredump`), a motor guard outside `loop()`, health and per-task timings (`{"T":160}` → `T:1019`). `crash.py health|log|show|dump|test`; ELFs for decoding kept by `build.ps1` in `firmware/backups/elf/`; `perf_probe.py` times commands over Wi-Fi (`--i2c`, `--nap` set the loop speed switches of 2026-12-23: `i2c_fast.h` reads the IMU at 400 kHz, and a motion command with `"fb":126|130` answers with a reading); `firmware/host_tests/run.py` tests plain-C++ firmware code on the PC. See `docs/subsystems/firmware/diagnostics.md`.
- `firmware/wave_rover/serial_link.h` + `baud_trial.h`, `core/wave_rover/transport.py` (`SerialTransport.fast_link()`), `firmware/tools/serial_probe.py`: a faster serial line for the host on the UART (the Orange Pi Zero 2W bridge). `{"T":163,"baud":921600}` → `T:1022`; every boot starts at 115200, a new speed is on trial and falls back by itself. `{"T":131,"imu":10}` pushes a `T:1002` frame per IMU sample. Host drills against a fake board in `core/tests/`. Reception above 115200 is not verified ⚠️ (no serial host was connected). See `docs/subsystems/communication/serial-link.md`.
- `firmware/wave_rover/ntp_time.h`: wall-clock time. SNTP starts once the STA Wi-Fi link is up (or the host sets it with `{"T":155,"epoch":…}`); `T:1001` then carries `utc` only (local time, default zone fixed UTC−4, is in the `T:1014` reply). No RTC: the clock is lost on power-off.
- `firmware/oled_sim/`: PC simulator for the 128×32 SSD1306 OLED (real Adafruit GFX/SSD1306 sources + unmodified `oled_ctrl.h` on an emulated controller, I²C bus timing modelled). Scenes in `scenes/*.h` are firmware-ready sketch code. `python firmware/oled_sim/oled_sim.py` (viewer) / `render <scene> --ascii|--png|--gif`. See `docs/guides/oled-simulator.md`.
- `cad/`: parametric CadQuery model (`params.py` holds every dimension with its source; `build.py` exports STEP/STL/GLB/URDF meshes; `as7341.py` builds the AS7341 spectral board on its own for mount design; `validate.py` checks against the vendor STL; `payload.dfr0969=true` adds the DFRobot DFR0969 battery holder on the roof, [notes](hardware/schematics/DFR0969_DFRobot.md)).
- `ros/src/wave_rover_driver`: ROS 2 node wrapping `core`. `wave_rover_description`: URDF. `wave_rover_bringup`: launch.

## Conventions

- All documentation is Markdown. YAML is only used for runtime config read by code (`local/config/`, `ros/**/config/`).
- When you learn a new verified fact, update `robot-spec.md` **and** the subsystem doc, remove it from
  `open-questions.md`, and cite the source (URL, file path, measurement).
- Mark unverified statements as unverified (⚠️). Don't edit `reference/`; it is pristine vendor code.
- Large binaries (STEP/STL/F3Z/BIN) use Git LFS.
