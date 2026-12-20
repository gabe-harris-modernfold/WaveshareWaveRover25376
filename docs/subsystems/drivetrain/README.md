# Drivetrain

Module and wiring diagram (UPS → driver board → TB6612 → motors, pin level, plus the planned rear H-bridge and
INA219s): [wiring.md](wiring.md).

Motor details, the encoder upgrade and dimensions: [motors.md](motors.md). Per-motor current sensing (planned):
[current-sensing.md](current-sensing.md). Mecanum wheels (not possible on the stock
two-channel driver): [mecanum.md](mecanum.md). Printed PETG motor shroud / bracket against dust and fibres:
[motor-shroud.md](motor-shroud.md). Planned second (rear) H-bridge for four independent wheels, with the Adafruit
TB6612 breakout as the candidate part: [rear-h-bridge.md](rear-h-bridge.md).

**Layout:** 4WD skid steer. TB6612FNG channel A drives the left motors, channel B the right (two motors
per channel). No encoders. Speed control is open-loop PWM.

## Motors (×4): GF12-N20 12V200rpm gearbox

| Parameter | Wiki value | Analysis / community |
|---|---|---|
| Rated voltage | 12 V | Runs at 9–12.6 V from 3S |
| Rated current | 0.055 A | 0.66 W electrical |
| Stall current | 0.45 A | Per channel (2 motors): 0.9 A stall, within TB6612 1.2 A avg |
| Rated torque | 0.09 kg·cm | 0.22 N tractive per wheel (r = 40 mm) |
| Stall torque | 0.7 kg·cm | 1.72 N per wheel, 6.87 N total |
| Rated output power | 1.5 W | Implausible; max mechanical ≈ 0.36 W at 200 rpm |
| No-load speed | 66 ±10 % rpm (table) vs 200 rpm (model name) | 200 rpm → 0.84 m/s, 66 rpm → 0.28 m/s. Community measures ~0.85 m/s, so **200 rpm** is consistent |
| Gear ratio | not published | ~1:150–1:200 |
| Size / shaft | 34 × 12 mm / wiki "4 × 10 mm" | N20 frame: gearbox 12 × 10, shaft **Ø3 D-cut** (2.5 flat) × 10, Ø4 boss ([motors.md](motors.md)) |
| Encoder | none | Upgrade: DCGM-N20-12V-EN-200RPM ([motors.md](motors.md)) |

**Claimed 1.25 m/s needs ~298 rpm at the wheel.** It is not supported by either motor figure. Use 0.8–0.85 m/s.

## How speed commands become PWM (firmware)

```
T:1  {"L":l,"R":r}    →  PWM_left  = round(l × 512 × spd_rate_L)   (|PWM| saturates at 255)
T:13 {"X":v,"Z":w}    →  l = v − w·0.125/2, r = v + w·0.125/2, then as T:1
heartbeat             →  no motion command for HEART_BEAT_DELAY (3000 ms) ⇒ setGoalSpeed(0,0)
```

- `T:138` per-side trims (`spd_rate`) correct veer. Save them with `T:140`.
- Firmware feedback `T:1001.L/R` is **not** usable as commanded or measured speed on WAVE ROVER: it is always 0, also while driving (verified 2026-12-17; see [json-command-set](../communication/json-command-set.md)). Track commanded PWM on the host.
- **Verified on this unit, wheels up (2026-12-17)**: `+L`/`+R` drive the wheels forward, `L` is the left pair and `R` the right pair, and `T:13` `+Z` spins counter-clockwise seen from above (left wheels back, right forward: the ROS convention). In the air the motors start at 20/255 duty (7.8 %), except the **back right at 23/255 (9.0 %)**, which has the most friction. So `T:1` 0.045 is the lowest value that starts all four. Once turning they keep going down to 17/255 (`T:1` ≈ 0.033; back left 15, front pair 16, back right 17); each side's two motors share one driver output, so the weakest motor sets the side's threshold. The heartbeat stops them about 3 s after the last motion command, or about 1 s after `T:136` 1000. Details: [firmware drive test](../firmware/README.md#wheels-up-drive-test-2026-12-17).
- The heartbeat check runs only from `loop()`, so blocking commands (missions, `delay()` in arm commands) postpone it.

## Physical limits (analysis from the field review)

- **Slope:** at 0.8 kg payload a 22° slope needs ~89 % of the combined stall force.
- **Point turns:** each wheel must scrub at about μ·W/4. Empty that is ≈1.3–1.7 N per wheel, already 75–100 % of stall. With payload it exceeds stall, so the rover **won't turn** with heavy sensors.
- **Deadband:** ~0.05 (of 0.5) to move straight, ~0.18 to spin on a bare floor; more on carpet.
- **Spin breakaway on flat rug carpet (measured 2026-12-18, gyro `gz` logged over Wi-Fi, 12.6 V charger, no cells):**
  a spin ramped slowly from 0 did not turn the rover at all below about 41–45 % PWM (`T:1` ±0.21–0.23); it broke
  loose at about 45 % both ways. Ramping back down, a spin already going stalled at about 40 %, so there is little
  hysteresis. About 70 °/s at 66 % and 80–100 °/s at 70 %, and it stops dead when the power is cut. Between 60 and
  70 % the rate jumped between about 10 and 85 °/s (stick-slip). A commanded 9.5 rad/s (`T:1` 0.35, kinematics) gave
  about 1.5 rad/s, so open-loop `T:13` spin rates are far off on carpet. Hard floor not measured ⚠️. Rover Deck now
  starts spins at 44 % ([rover-deck.md](../../guides/rover-deck.md)).
- **Nav2 RPP fix (community):** `max_angular_accel: 200.0`, `rotate_to_heading_angular_vel: 10.0`, `max_rotational_vel: 10.0`.
- **Power budget:** motors ≈ 2.6 W idle, 6.5 W typical, 17 W peak (owner estimate).

## Kinematics used in this repo (`core/wave_rover/kinematics.py`)

```
v_left  = v − ω · track/2        track = 0.125 m
v_right = v + ω · track/2
cmd     = clamp(v_side / max_wheel_speed × 0.5)   max_wheel_speed = 0.85 m/s (calibrate)
```

Both sides are scaled together when saturated, to keep curvature. Commands below `deadband` are sent as 0.

## Measured straight-line travel (drive-2s, 2026-12-20)

Open loop, no encoders: distance from the ToF's change against a wall (`deck/human_trials.py record drive-2s --drive`,
[guide](../../guides/human-sensing-trials.md)); the floor type was not recorded, battery 12.3 V reading.

| `T:1` L=R | Runs | Forward leg (2 s) | Reverse leg (2 s) | Note |
|---|---|---|---|---|
| 0.09 | 3 | 0.189, 0.195, 0.203 m (0.093-0.100 m/s) | 0.201, 0.208, 0.213 m (0.104-0.106 m/s) | Repeatable within 5 %; the reverse is 5-7 % longer. The kinematics above would predict 0.15 m/s: it is 1.6× too fast at this power |
| 0.15 | 2 | 0.1 and 0.36 m | 0.3 and 0.45 m | Not repeatable: a 2 s leg is 0.1-0.45 m |

So very low power (near the deadband) gave the steadier travel here. The Rover Deck's tracking spin counts its creep with
the measured 0.058 m/s forward and 0.100 m/s back (`track_spin.CREEP_FWD_MS`, `CREEP_BACK_MS`). A different floor or battery level will change these ⚠️.

## Calibration procedure (to do on your unit)

1. Elevate the rover. Send `{"T":1,"L":0.5,"R":0.5}` and measure wheel rpm with a tachometer or video. This settles 66 vs 200 rpm.
2. On the floor: time a 3 m run at 0.5 / 0.35 / 0.2 and fit `max_wheel_speed` and the deadband.
3. Spin in place at known commands and measure yaw rate with the IMU `gz`. Fit an effective track width (skid steer is usually 1.2–1.6× the geometric track).
4. Trim veer with `T:138`, then save with `T:140`.

**Hallway, laminate (2026-12-20, same day, four 0.5 m out-and-back rounds, `T:1` 0.09 with a gyro heading hold, a wall as the referee):**
forward 0.055-0.06 m/s, reverse about 0.10 m/s. With those speeds the counted distance matched the wall to about 3 cm on
each 0.5 m leg and the rover came back to within 0.1-4.4 cm of its start (the first floor's forward 0.095 m/s was 1.6×
too fast here). Heading drifted 5-11° clockwise per round even with the hold. Forward speed depends on the floor ⚠️. Early practice rounds lost 10-50° of heading for a reason not found; the
owner also picked the rover up a couple of times when the tether ran out, which may explain some of it ⚠️ (not
checked), so only the four clean rounds (heading under 6°, both ranges over 0.25 m) were used for tuning.
Scripts and the round log: `data/human-trials/2026-12-20/{hall.py,wallrounds.py,aim.py,rounds_wall.json}`.
