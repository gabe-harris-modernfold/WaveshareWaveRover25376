# Mecanum wheels: feasibility analysis

**Verdict: not usable with the stock electronics.** It is possible with a four-channel driver, new firmware, new wheels
and ideally four encoders. Even then it only suits smooth indoor floors and has low torque. This is analysis, not tested (⚠️).

## Why the stock board can't strafe

Mecanum motion needs each of the four wheels driven independently. The General Driver has **six motor connectors
but only two driver channels**: one TB6612FNG dual H-bridge.

| Port | Nets | Channel |
|---|---|---|
| MOTOR-A1 (2-pin) | MA1 / MA2 | A |
| MOTOR-A2 (2-pin) | MA1 / MA2, in parallel with A1 | A |
| H3 (6-pin, encoder motor) | MA1 / MA2 + encoder A (GPIO 34/35) | A |
| MOTOR-B1 (2-pin) | MB1 / MB2 | B |
| MOTOR-B2 (2-pin) | MB1 / MB2, in parallel with B1 | B |
| H4 (6-pin, encoder motor) | MB1 / MB2 + encoder B (GPIO 27/16) | B |

Source: [General Driver schematic transcription](../../../hardware/schematics/General_Driver_for_Robots.md)
(MOTOR-x, H3, H4 rows). The ESP32 drives the TB6612 with only AIN1/AIN2/PWMA (GPIO 21/17/25) and BIN1/BIN2/PWMB
(GPIO 22/23/26). Both motors on a side therefore always get the same voltage and polarity.

Wheel directions needed (FL, RL, FR, RR; "+" = forward), with standard X-pattern rollers:

| Move | Needed | Possible with paired channels? |
|---|---|---|
| Forward / back | + + + + | ✅ |
| Spin on the spot | + + − − | ✅ |
| **Strafe right** | **+ − − +** | ❌ front and rear on the same side must turn opposite ways |
| **Diagonal** | **+ 0 0 +** | ❌ |

On the stock board, mecanum wheels just behave as a skid-steer with less grip, because the rollers slip. That is worse than the stock wheels.

## What a conversion needs

| # | Item | Notes |
|---|---|---|
| 1 | **Four independent motor channels** | Free ESP32 GPIO is ~0 ([controller §11](../controller/README.md#11-spare-capacity-and-upgrade-paths)), so add an I²C driver: e.g. PCA9685 PWM board + 2 × TB6612 boards (each N20 stalls at 0.45 A, well inside TB6612 limits). A single added rear bridge (e.g. [Adafruit 2448](https://www.adafruit.com/product/2448)) is enough: see [rear-h-bridge.md](rear-h-bridge.md). The owned [DFR1216](../payloads/unihiker-k10.md) has 4 motor drivers, but its +VM is ≈ 5 V ⚠️; 12 V N20s would run at ~40 % speed and torque |
| 2 | **Encoders on all four wheels** (strongly advised) | Strafing only stays straight with matched wheel speeds. N20s vary unit to unit, so open-loop strafing drifts and yaws. The board has only **two** encoder inputs, so four need extra counters (e.g. an I²C encoder coprocessor) or custom firmware. Encoder motor: DCGM-N20 ([motors.md](motors.md)) |
| 3 | **Firmware / command** | `T:1` (L/R) and `T:13` (X/Z) are two-sided only. Needs a new command carrying (vx, vy, ω) or four wheel speeds, and mecanum inverse kinematics: `w_FL = (vx − vy − (lx+ly)ω)/r`, `w_FR = (vx + vy + (lx+ly)ω)/r`, `w_RL = (vx + vy − (lx+ly)ω)/r`, `w_RR = (vx − vy + (lx+ly)ω)/r`, with lx = wheelbase/2 ≈ 0.0485 m and ly = track/2 ≈ 0.0625–0.065 m |
| 4 | **Repo code** | `core/wave_rover/kinematics.py` and the ROS driver assume differential drive. ROS side: publish `cmd_vel.linear.y`; Nav2 MPPI (Omni motion model) or DWB with `max_vel_y` support holonomic robots |
| 5 | **Wheels** | Matched left/right set, 45° rollers, Ø3 mm D-shaft hub. Most N20 mecanum wheels are 48–65 mm across, not the stock 80 mm, giving roughly 0.5–0.7 m/s top speed instead of 0.85 m/s at 200 rpm |

## Physical limits even after conversion

- **Torque is marginal.** N20 stall is 0.7 kg·cm. Sideways motion loses roughly 30 % of wheel force to the 45° rollers and roller
  friction, so strafing with a payload is slow, and loaded starts may stall ⚠️.
- **Floors:** smooth hard floors only. Carpet, gravel and grass make the rollers slip or jam, which goes against the rover's
  rough-terrain design.
- **Wheel contact:** all four wheels must stay loaded or the motion vector skews. The shock-absorbing motor mounts help,
  but their type is undocumented (❓, [robot-spec](../../ai-context/robot-spec.md)).
- **Odometry:** mecanum wheels slip more, even with encoders. Localisation stays on LiDAR + SLAM on the server
  ([architecture](../../project/architecture.md)).

## Recommendation

Not worth converting this chassis. If sideways motion is a real requirement, use a chassis designed for mecanum (four
independent motors with encoders, a matched driver). For navigation, server-side Nav2 already handles this differential-drive
robot without strafing.
