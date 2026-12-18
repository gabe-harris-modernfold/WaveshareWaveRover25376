# Chassis baseline, 2026-12-18

Raw floor data from the stock WAVE ROVER chassis, taken on 2026-12-18. These are the first floor measurements and the
reference for comparing later chassis changes (tyres, motors, payload weight, encoders).

All of it is **measured on hardware**, not simulated. The simulated tuning runs (`spin_tune.py --sim`) are left out.

## Setup

| | |
|---|---|
| Rover | Stock WAVE ROVER, stock 80.0 × 43.3 mm tyres, stock N20 motors, no payload on the roof |
| Firmware | This repo's `firmware/wave_rover` build as of commit c03f3b2 |
| Power | The 12.6 V charger cord alone, **no cells** in the UPS module. Battery voltage sag is not in this data |
| Link | Wi-Fi HTTP `/js?json=` to the ESP32. The gyro is read with `T:126`, which returns `T:1002` (about 30–45 ms a read) |
| Gyro | QMI8658 `gz`, in °/s, counter-clockwise positive. Scale checked against the magnetometer: within about 7 % |
| Floors | **Carpet**: flat rug carpet. **Laminate**: bare laminate floor |
| Power units | `T:1` units: 0.5 = 100 % PWM, so 0.35 = 70 % |

## Files

### `spin-sweep/`: spin breakaway (carpet)

The script ramps a spin in place slowly from zero power and logs the gyro, to find where the rover breaks loose and how
fast it turns at each power. The script that took the data is `spin_sweep.py`.

| File | Run |
|---|---|
| `spin_left.csv` | Counter-clockwise, ramped 0 → 0.35 over 7 s, then held for 1 s. Stopped after one turn so the cord can't wrap |
| `spin_right.csv` | Clockwise, the same ramp up and hold, then ramped back down to zero |

Columns: `t` (s from start), `T1` (wheel power magnitude, each wheel ±), `gz_dps` (gyro, °/s).

What it shows (also in `docs/subsystems/drivetrain/README.md`):
- Nothing turns below about 41–45 % PWM. It breaks loose at about 45 % in both directions and stalls again at about 40 %.
- About 70 °/s at 66 %, and 80–100 °/s at 70 %.
- Stick-slip between 60 and 70 %. It stops dead when the power is cut.

### `spin-tune/`: gyro-held spin tuning (carpet and laminate)

These are the evolution runs from `deck/spin_tune.py`. Each line of a `.jsonl` file is one 3 s spin, run by one candidate
controller. Directions alternate so the cord unwinds.

| File | Floor | Spins | Notes |
|---|---|---|---|
| `carpet1.jsonl` | carpet | 15 | Aborted early: the fused roll read 28° with the rover flat (false tilt). That led to the raw-accelerometer tilt guard |
| `carpet2.jsonl` | carpet | 40 | Run from the Deck. Aborted when the Deck lost Wi-Fi |
| `carpet3.jsonl` | carpet | 72 | Full run from the PC. Its winner is the shipped carpet set (cost 0.91 → 0.43) |
| `carpet4.jsonl` | carpet | 109 | Second round, two repeats per candidate. Aborted on a real 77° tilt (the rover was handled or tipped). It showed the integrator windup lurch, which led to the break-loose reset |
| `laminate1.jsonl` | laminate | 144 | Full run (cost 1.21 → 0.55). Its winner is the shipped laminate set. `ramp` and `drop` ended on their search limits |

The `*_best.json` files hold each run's best gains, its cost and the generation it was found in.

Fields of one spin:
- `gains`: the controller tried (`hold`, `ff`, `kp`, `ki`, `kd`, `ramp`; later runs add `drop` and `cw`). Their meaning is in
  `SpinLoop` in `local/gamepad_map.py`.
- `target`: the asked turn rate in °/s. Negative means clockwise.
- `cost` = `err` + 0.5 × `jit` + 2 × `stall` + `over`: tracking error, jitter, stalled time and overshoot, each relative
  to the target. Lower is smoother.
- `net`: the rover's net rotation in degrees so far, used to keep the cord from wrapping.
- `rows`: `[t s, eased target °/s, gz °/s, power u in T:1 units, mx µT, my µT]`, about every 40–60 ms.

Things found across these files (details in `docs/guides/rover-deck.md`):
- Clockwise spins on carpet are worse than counter-clockwise: at 20 °/s the median cost is 1.17 against 0.76, with 17 %
  stalls against 3 %. On laminate there is no such difference.
- The power to keep a spin going once it is moving ("hold") separates the floors. On carpet it is 0.23–0.30 (p10–p90);
  on laminate it is 0.11–0.17. The Deck app's floor auto-detect splits them at 0.20.
- The magnetometer turns at about −0.9 to −1.05 times the gyro rate (opposite sign by convention), which confirms the gyro
  scale.

## Not covered

- No straight-line runs on the floor (speed against power, coasting distance). The straight-line wheels-up drive tests
  are in `firmware/tools/drive_test.py` and the drivetrain docs.
- No curves. `CURVE_K` in `local/gamepad_map.py` is still unset until a curve turn-rate test is done.
- No run on cells, no hard floor other than laminate, and no payload weight.
