# WAVE ROVER: open-source landscape evaluation and contribution plan

Prepared 2026-12-15. This is based on reading the code of 11 shallow-cloned repos and on live GitHub
metadata from `gh api`. The citations are `file:line` within each repo. Anything marked *inferred* is a
judgement rather than something read directly. The two pasted landscape reviews got several things
wrong; §2 lists the corrections.

---

## 1. Verdict in one table

| Repo | License | Activity (commits / PRs / stars) | Real depth | Innovation worth taking | Accepts contributions? |
|---|---|---|---|---|---|
| [waveshareteam/ugv_base_general](https://github.com/waveshareteam/ugv_base_general) | GPL-3.0 | ~9 pages / 3 PRs / 46★ | Medium: one Arduino loop, no tests | It is the protocol itself (T-codes, feedback 1001–1005) | **No.** It has never merged a PR. #1 has been open since 2024-07 |
| [waveshareteam/ugv_rpi](https://github.com/waveshareteam/ugv_rpi) | GPL-3.0 | ~50 pages / 9 PRs / 155★ | Medium-low | Single-writer serial queue; frame-dropping CV worker; boot init recipe | Rarely |
| [waveshareteam/ugv_jetson](https://github.com/waveshareteam/ugv_jetson) | AGPL-3.0 | 0 PRs / 22★ | A copy-paste fork of ugv_rpi | None beyond ugv_rpi | Unlikely |
| [GGomezMorales/waver](https://github.com/GGomezMorales/waver) | Apache-2.0 | 158 commits / **44 PRs** / 13★ | High for simulation, **no hardware driver** | Profile-driven bringup (`bringup_logic.py`); CAD-derived URDF; MPPI/DWB/Graceful configs | **Yes.** It uses a PR workflow. **Best place to contribute** |
| [antlassagne/ros2-wave-rover](https://github.com/antlassagne/ros2-wave-rover) | **None** (`TODO`) | 39 commits / 3 PRs / 22★ | Low; buggy | Command enum covers T:70/71/901–905 | It has no license, so **do not reuse its code** |
| [ArshamFN/WaveShare-Jetson-ROS2-Rover](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover) | MIT | Session logs | High, but **moved to UGV02 at session 006** | RF2O laser odometry plus a startup-race fix; gyro ZUPT bias tracking; offline frontier-exploration simulator; Jetson UART RTS/CTS fix | Probably |
| [vexown/wave_rover_driver](https://github.com/vexown/wave_rover_driver) | GPL-3.0 | ~190 commits, pushed 2026-12-12 / 2★ | **High.** A clean ESP-IDF/FreeRTOS rewrite | Fusion AHRS with magnetic/accel rejection; HTTPS OTA with rollback; seq-ID web commands | Maybe (0 PRs so far) |
| [vexown/wave_rover_pi](https://github.com/vexown/wave_rover_pi) | GPL-3.0 | ~200 commits / 1★ | Medium | **Latency-aware teleop over wfb-ng**, tuned to measured 21 % packet loss | Maybe |
| [eldolor/physical-ai-rover](https://github.com/eldolor/physical-ai-rover) | AGPL-3.0 | ~6,078 commits (agent-generated) / 2★ | **Very high**, but encoder-bound (UGV Rover) | **Logprob VLM verdicts with early stop**; learned numpy frontier ranker; out-of-ROS lidar safety vet | **No** (`CONTRIBUTING.md`) |
| [MurtazaKafka/rover-vla](https://github.com/MurtazaKafka/rover-vla) | None stated | 36 commits / 1★ | Medium; weak eval | Verified stock-firmware T:1 bridge from a Jetson (`DECISIONS.md` D8) | Hackathon repo, dormant |
| [jfjensen/wave-rover](https://github.com/jfjensen/wave-rover) | MIT | 5 commits / 4★ | Wiring notes only | Power Y-split recipe for a Jetson | Docs PRs possible |
| winetree94/waveshare-rover-development-setup | None | 1 page / 7★ | Backup of a vendor ZIP | None | n/a |

**Key gap:** no repo runs a correct, maintained ROS 2 stack on real *encoderless* WAVE ROVER hardware.
`waver` is simulation only, ArshamFN moved to UGV02, `physical-ai-rover` needs encoders, and
`antlassagne` has the wrong units and swapped wheels. This repo's `core` plus `ros/` is well placed
to fill that gap.

---

## 2. Corrections to the pasted reviews

| Claim in pasted review | What the code or GitHub shows |
|---|---|
| Set robot type with `{"T":900,"main":2,...}` | **WAVE ROVER is `main:1`**; 2 is UGV02 (`ugv_base_general/General_Driver/ugv_config.h:35-38`, `json_cmd.h:574`). Sending 2 would enable PID against encoders that don't exist |
| ugv_base_general has "closed-loop PID speed control" | Only on types with encoders. On type 1, `usePIDCompute=false` and T:1 is open-loop `L*512` duty (`movtion_module.h:317-321,417`) |
| vexown/wave_rover_driver is "mostly a derivative" | It is a clean-room ESP-IDF rewrite with 12 components. It **dropped the JSON protocol** and drives external H-bridges over ESP-NOW. The owner's rover is no longer stock |
| physical-ai-rover "drives itself in a real home" | The README lists a real-home find as *"What is next"*. All search-success numbers come from simulation |
| rover-vla "95 % on held-out layouts" | n = 20 seeds (19/20, 95 % CI about 75–99 %). The rover is kinematic, 2-wheel + caster, and modeled 0.60 m tall: it is not a WAVE ROVER model |
| antlassagne driver "clean" | It sends ±255 integers, the firmware expects ±0.5. L/R swap when `x>0` (`RobotController.cpp:103-106`). It runs at 1,000,000 baud and has no license |
| waver is the "full simulation-to-navigation pipeline" | That's true for simulation only. Its EKF fuses Gazebo's perfect wheel odom (`ros_gz_bridge.yaml:13`), which the real robot doesn't have |
| ugv_rpi has "WebRTC video" | The WebRTC handler is broken (undefined `pc`, wrong `createOffer` argument, `app.py:216-248`). Video actually goes over MJPEG |

---

## 3. Deep innovations, ranked by value to the WAVE ROVER community

1. **Logprob-based VLM verdicts with early stopping** (`physical-ai-rover`).
   - Ask for a bbox JSON or `[]`, then read the probability split at the first `[` token.
   - Stop generating once the answer is decided (`tools/jetson/bench_identity_llama.py:97,152`).
   - The same trick turns "Move: <word>" into a calibrated policy (`service/local_vlm/driver.py:52-63`).
   - Result: answers are cheap, calibrated and cannot be malformed, even with a 3B model on an Orin Nano.
   - It also follows a rule that no "found" is reported without both a centred target and lidar < 0.40 m (`brain/arrival.py:51-59`).
   - *License is AGPL: reimplement the idea, don't copy the code.*
2. **Lidar safety vet as pure functions, outside ROS** (`physical-ai-rover/robot/safety.py:1742-1863`).
   - Clearance scales with stopping distance, and turns are clamped only when the swept chassis closes on an obstacle.
   - Nav2 commands are routed through the vet over HTTP, and a test enforces that rclpy is never imported (`tests/test_ros_containment.py`).
   - For encoderless use, change the "no wheel state, no motion" rule to use IMU or RF2O as the state.
3. **RF2O laser odometry as `/odom` plus gyro ZUPT** (ArshamFN, MIT). This is the right odometry answer for an encoderless chassis.
   - Their RF2O startup-race fix is on a fork branch (`humble-startup-race-fix`, 82a99d4).
   - Gyro bias calibration with a convergence check, ZUPT tracking and a spike clamp are at `rover_driver_node.py:417-489`.
4. **Learned frontier ranker, numpy-only inference** (`physical-ai-rover/brain/goal_policy.py`).
   - 10 hand-made features plus 7 room features.
   - Trained in two stages, behaviour cloning then GRPO-style PPO, on ProcTHOR. Weights are committed as JSON.
   - It runs on a Pi.
5. **Latency-aware teleop** (`vexown/wave_rover_pi/pi_uart_bridge.py:37-53,230`).
   - Resends the newest frame at 10 ms, drops frames older than 0.3 s, then sends one neutral frame.
   - The thresholds are derived from *measured* link loss.
6. **Firmware architecture** (vexown).
   - FreeRTOS tasks with `vTaskDelayUntil` IMU timing.
   - x-io Fusion AHRS in place of the vendor Mahony filter, which has a dead integral term and a fixed dt (`ugv_base_general/IMU.cpp:110-111`).
   - HTTPS OTA with rollback.
7. **Profile-driven bringup** (`waver/bringup_logic.py`). A ROS-free, testable resolver that picks launch sets from YAML profiles.

---

## 4. Defects found that are worth fixing in public

**Firmware (`ugv_base_general`)**, with paths under `General_Driver/`:

| # | Defect | Location | Severity |
|---|---|---|---|
| F1 | `{"T":136,"cmd":-1}` wraps to unsigned and **disables the 3 s motion failsafe permanently** | `movtion_module.h:404` | **Safety** |
| F2 | Heartbeat check only runs in `loop()`. Blocking `missionPlay()` or a T:111 `delay()` stalls it | `movtion_module.h:393-402`, `ugv_advance.h:253-274` | Safety |
| F3 | The serial `String` receive buffer has no length cap, so heap use grows without a newline | `uart_ctrl.h:474-496` | Robustness |
| F4 | ESP-NOW callback writes the shared `jsonCmdReceive` from the WiFi task (race, *inferred*) | `esp_now_ctrl.h:118,159-161` | Robustness |
| F5 | T:1 is not clamped to ±0.5, so values above that overflow the 8-bit LEDC duty | `movtion_module.h:317-321` | Correctness |
| F6 | T:1001 `L`/`R` on WAVE ROVER read floating encoder pins (GPIO34/35, *inferred*), so the values are noise | `General_Driver.ino:248` | Correctness |
| F7 | Mahony integral is reset every call; dt is hard-coded to 0.024; magnetometer calibration is never run | `IMU.cpp:18,110-111` | Accuracy |
| F8 | Feedback key `"y"` (yaw) is overwritten by the arm's Y when the arm module is on | `ugv_advance.h:389,406` | Correctness |
| F9 | Vendor WiFi credentials and `.elf`/`.map` build files are committed | `data/wifiConfig.json` | Hygiene |

**Host (`ugv_rpi`/`ugv_jetson`):**

| Defect | Location |
|---|---|
| `/json` socket forwards any browser JSON to the ESP32 with no auth | `app.py:477-483` |
| `max_speed` 1.3 with no WAVE ROVER profile, so L/R can exceed ±0.5 (*inferred*) | `config.yaml:6` |
| `readline` loops forever on timeout | `base_ctrl.py:49-58` |
| Jetson `__main__` crashes on a nonexistent `GimbalController` | `ugv_jetson/base_ctrl.py:285` |

---

## 5. Facts resolved from source (folded into this repo's docs on 2026-12-15)

> **Status:** By the time this was applied, the docs already covered magnetometer, mainType, T:13,
> TB6612FNG and the firmware source (v0.9 is in `reference/vendor-code/`). New on 2026-12-15:
> the defects table in [firmware README](../subsystems/firmware/README.md#defects-found-by-source-review-v09-and-upstream),
> the T:136 warning, the IMU fusion defects, and a **correction**: the v0.9 source shows `T:1001` `L`/`R`
> are overwritten from unattached encoders, so they are *not* the commanded PWM as previously documented.
> Open questions 12–14 were added to check these on hardware.

This follows the CLAUDE.md convention. Each item cites the vendor source, so it counts as verified
*from source*, not by experiment. Items marked *unverified* still need hardware confirmation.

| Open question | Answer | Source |
|---|---|---|
| #7 Magnetometer | **AK09918** at I²C 0x0C; IMU is QMI8658 at 0x6B | `ugv_base_general/.../AK09918.h:45` |
| #8 T:130/T:131 feedback | `{"T":1001,"L","R","r","p","y","temp","v"}`. `temp` = ESP32 die temperature; L/R = encoder-derived (noise on WAVE ROVER). T:126 gives T:1002 with raw IMU | `ugv_advance.h:383-401` |
| #9 Does T:13 work? | **Yes, but in the wrong units.** It computes PWM = (X ∓ Z·0.0625)·512, using a hard-coded 0.125 m track | `movtion_module.h:387-391` |
| #11 Firmware source | `waveshareteam/ugv_base_general`, `General_Driver/`, robot type `main:1` | repo |
| #5 Motor driver IC | TB6612FNG (*unverified*: inferred from pin names and 100 kHz PWM; vexown states it outright) | `ugv_config.h:251-264` |
| #2 Geometry candidates | Wheel Ø 81.2 mm, track 130.7 mm, wheelbase ~97 mm, footprint 184×174 mm (*unverified*, CAD-derived in waver; the vendor page says 80 mm wheels) | `waver_description/urdf/util.xacro:67-105` |
| New | Firmware supports a configurable heartbeat: `{"T":136,"cmd":<ms>}` | `movtion_module.h:404` |
| New | Baud conflict: antlassagne uses 1,000,000; everyone else uses 115200 | `RobotController.cpp:29` |

---

## 6. Strategy: where your effort matters most

Aim to own the **encoderless WAVE ROVER reference stack**. Nobody holds that niche, and the whole
community, including UGV owners running General Driver firmware type 1, would benefit. Spend effort
in three directions:

1. **Downstream (highest leverage): `waver`.** It is Apache-2.0, actively merges PRs, has the best
   simulation, and lacks exactly what this repo has: a hardware driver and an honest no-encoder
   odometry answer.
2. **Upstream (credibility, low merge odds): `ugv_base_general`.** File issues and small PRs for
   F1–F9 anyway; public, cited bug reports help every owner. Ship the fixes in a maintained
   `wave-rover-firmware` fork, since upstream doesn't merge.
3. **Own repo (the product): this repo.** Publish `core` as a pip package plus a ROS 2 driver, with a
   **measured-facts dataset** (dimensions, rpm, speed vs PWM, battery curve). The dataset is the one
   thing nobody else has, and every sim (waver URDF, rover-vla MJCF) needs it.

**Licensing rules for this repo:**
- The project's own work is **MIT** (decided 2026-12-28; this plan first proposed Apache-2.0 to match waver). Apache-2.0
  code copied in from waver keeps its own license and notices.
- **Never copy** GPL or AGPL code (ugv_*, vexown, physical-ai-rover) or unlicensed code
  (antlassagne, rover-vla) into it. Reimplement from the protocol or the idea, and cite.
- Firmware patches stay under GPL-3.0: `firmware/wave_rover/` has its own `LICENSE`.

---

## 7. Contribution workflow

```mermaid
flowchart LR
  A[Measure on hardware] --> B[Update robot spec + docs<br/>remove from open-questions]
  B --> C[Publish dataset<br/>this repo]
  C --> D[PR measured URDF values<br/>to waver]
  E[Find defect in upstream code] --> F[Reproduce on rover<br/>+ minimal test]
  F --> G[Issue upstream with citation]
  G --> H{Merged within 30 days?}
  H -- yes --> I[Done]
  H -- no --> J[Carry patch in<br/>wave-rover-firmware fork]
  K[Feature in this repo<br/>core / ros driver] --> L[Tests + sim check]
  L --> M[Release pip / ROS pkg]
  M --> N[Hardware profile PR to waver]
```

Per-contribution checklist:
1. Reproduce the issue on the real rover, or from cited source for doc-only changes.
2. Write a test, a capture log or a measurement record with method and date.
3. Change this repo first. That means the facts docs, `core` and the driver.
4. Open the external issue or PR with `file:line` citations and the evidence.
5. Record its status in §8. Re-check monthly.

---

## 8. Backlog (phased)

**Phase 0: housekeeping (1 week)**
- [ ] Fold the §5 facts into `docs/ai-context/robot-spec.md`, the subsystem READMEs and `open-questions.md` (#7, #8, #9, #11).
- [ ] Add the open questions: the baud conflict, and whether WAVE ROVER is `main:1`, to be confirmed with `{"T":900}` read-back.
- [x] Pick a license and add `LICENSE` (MIT, 2026-12-28).
- [ ] Add `CONTRIBUTING.md` and CI (ruff plus pytest) to this repo.
- [ ] Make `core` default to `{"T":136,"cmd":<ms>}`-aware keep-alive and clamp T:1 to ±0.5 (defends against F1/F5).

**Phase 1: measured-facts dataset (2–3 weeks)**
- [ ] Measure dimensions, mass, wheel Ø, track and wheelbase (open questions #1, #2).
- [ ] Map wheel rpm against PWM at 0.1 steps on stands; run timed straight runs under load (#3, #4). Publish CSV plus method.
- [ ] Capture raw T:1001 and T:1002 logs. Confirm F6 (L/R noise) and measure IMU yaw drift.
- [ ] Release as `docs/measurements/` plus a tagged dataset release.

**Phase 2: upstream issues and firmware fork (parallel, 2 weeks)**
- [ ] File issues on `ugv_base_general` for F1, F2, F3, F5, F6 and F7, each with a repro.
- [ ] Create `wave-rover-firmware` (GPL-3.0 fork):
  - Bound T:136.
  - Cap the receive buffer and send an error reply.
  - Clamp T:1.
  - Put ESP-NOW on a queue.
  - Skip encoder reads when the type has none.
  - Fix the Mahony integral and dt.
  - Add PlatformIO CI.
- [ ] Offer small PRs to `ugv_rpi`: a WAVE ROVER profile with max ±0.5, a non-blocking readline, and a server-side keep-alive.

**Phase 3: real ROS 2 on encoderless hardware (4–6 weeks)**
- [ ] `wave_rover_driver`:
  - Runs `/cmd_vel` through `kinematics` to T:1 with a measured `max_wheel_speed`.
  - Keep-alive timer.
  - Publishes `/imu/data` from T:1002 and `/battery_state`.
- [ ] Odometry: RF2O (with ArshamFN's race fix) plus IMU in a robot_localization EKF. No wheel odometry.
- [ ] Safety vet node, reimplemented from the §3 #2 idea and using IMU or RF2O state.
- [ ] PR to waver: a `real_navigation` profile, the driver launch, the EKF config without wheel odometry, and the measured URDF values.

**Phase 4: innovation track (optional, ongoing)**
- [ ] Logprob VLM verifier (§3 #1) as a standalone, MIT/Apache package with a small model (Qwen2.5-VL-3B / SmolVLM) on Pi 5 or Jetson.
- [ ] Measured skid-steer MJCF for the WAVE ROVER, offered to rover-vla and to the MuJoCo menagerie style.
- [ ] Port vexown's latency-aware teleop pattern into `core` for Wi-Fi and HTTP control.

**Tracking table** (fill in as you go):

| Item | External link | Status | Date |
|---|---|---|---|
| | | | |

---

## 9. Method and limits

- Metadata comes from `gh api` on 2026-12-15.
- Code was read from `--depth 50` clones, so history before the last 50 commits was not inspected.
  The physical-ai-rover commit count of about 6,078 is from the GitHub API; the 68/99 Claude-authored
  ratio covers the shallow window only.
- Nothing was built or run, so all defect findings are from reading the code. Fixes should start with
  a reproduction on hardware.
- Not inspected: Coybot (site unavailable to earlier review), AntonioConsiglio/rover_ros2 (not
  WAVE ROVER), vexown's sibling repos (`wave_rover_motor_driver`, `wave_rover_wireless`).
