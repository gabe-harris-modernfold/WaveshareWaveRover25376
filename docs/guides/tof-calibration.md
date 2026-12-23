# ToF calibration

How to find out what the SEN0628 really reads on this rover: its units and scale, whether a zone reads along the
sensor's axis or along its own line of sight, the sensor's height, pitch and roll as mounted, and how much each zone
jitters. `local/tof_cal.py` records the rover parked in front of a wall and works these out. It answers
[open question 43](../ai-context/open-questions.md).

The tool sends `T:152` (the ToF's read interval, put back afterwards) and `T:158` (a read). **It never sends a motion
command.** It needs only Python's standard library. The rover address comes from `~/.wave_rover/ota.json` unless
`--host` is given.

**State (2026-12-23):** the maths is checked on made-up frames only (`python local/test_tof_cal.py`). One
10 s recording was read from the rover to check the transport: frames came every 200 ms (longest gap 209 ms), none
repeated, and the poller was off again afterwards. The rover was not set up and was being moved, so that recording
says nothing about the sensor's accuracy ⚠️. The `side left` check was run with a box on the rover's left (leaned
hood, `--pitch 15`): the box showed in column 0, so the frame is not mirrored with `"tof_flip": "hv"` ✅. A 20 s still
baseline with nothing in view gave the floor row's noise (11 to 18 mm, 1 σ) and showed that the leaned hood leaves one
floor row ([sensors doc](../subsystems/sensors/README.md#calibration-tooling-2026-12-23)). **Wall recordings at 0.500,
0.800 and 1.200 m** settled the units (mm, scale right to about 1 % plus a fixed 12 mm), the axis question (along the
axis) and the zone-to-zone errors (about 0.8 % of range). The lean came out at 11.0 to 13.5° depending on which zones
are fitted; the Deck's `deck.json` now holds `"tof_pitch_deg": 13.0` and `"tof_height_m": 0.100`.

## Set-up

| What | How |
|---|---|
| Floor | Flat, clear, not glossy. Nothing else in the 60° cone |
| Wall | Plain, upright, matt. At 1.0 m the cone covers 1.2 m of width and 0.7 m of height (1.1 m of height once the hood leans the sensor back 15°). Zones that look past a smaller wall are dropped from the fit and named |
| Rover | Square to the wall (the tool reports how far off square it stood, so by eye is enough) |
| Distance | From the ToF's face to the wall, with a tape. This is the number every scale result rests on |
| While recording | Stand behind the rover. Do not touch it: the tool reads the gyro and says if it moved |

## Commands

```powershell
python local/tof_cal.py record --wall 1.0
```

Records 20 s (100 frames), saves it to `out/tof_cal/<stamp>.json`, prints the report and saves the numbers as
`<stamp>_report.json`. Add `--note "..."` to keep where and how it was taken. If the Deck's settings differ from the
defaults, pass `--height` and `--pitch` so the report's "now" values are right; the fits do not depend on them.

```powershell
python local/tof_cal.py report out/tof_cal/A.json out/tof_cal/B.json out/tof_cal/C.json
```

Prints the reports again. Recordings at two or more wall distances (0.5, 1.0 and 1.5 m, say) add one line:
`reading = scale × distance + offset`. `--flip` and `--model axial|radial` override what the recording holds.

```powershell
python local/tof_cal.py side left
```

Hold a hand or a box 0.3 m ahead of the sensor, well to the rover's left (or `side right`). It records 4 s and says
whether the frame is mirrored. A wall looks the same both ways round, so `record` cannot tell.

```powershell
python local/tof_cal.py demo
```

The report on made-up frames, to see what a good run looks like. Not a measurement.

Leave `--wall` out to record the floor alone in the open: height, pitch, roll and noise still come out, the scale and
the axis question do not.

## What the report says

| Section | What it settles | What to do with it |
|---|---|---|
| Which way up | Whether the floor is in the bottom rows of the turned frame | If not, run `report` again with the `--flip` it names, then set `"tof_flip"` in `deck.json` |
| What a reading is | The wall is fitted as a flat surface twice: readings taken along the sensor's axis, and along each zone's line of sight. The flatter one wins if it is clearly flatter | `deck/perception.py` assumes the axis. If the line of sight wins, the Deck puts the outer zones up to 22 % too far (corner zones) and needs changing |
| Wall | Fitted distance against the tape: the scale. The sensor's pitch and the rover's yaw to the wall | A scale within the module's ±5–6 % is expected. Far outside it, check the tape distance first |
| Floor | Height, pitch and roll from the floor rows, and the height again using the wall's pitch | The floor rows look along the floor, where a zone's reading leans to its near edge, so the wall's pitch is the truer one |
| The rover itself | Zones that always read the rover's own body (under 100 mm), and their neighbours | They are left out of every fit. Compare with `TOF_SELF_M` and `TOF_SPILL_M` |
| Noise | Each zone's spread (1 σ, strays left out) over the recording | Compare with the Deck's jitter band (`TOF_SAY_M` 20 mm, `TOF_SAME_PART` 2 %) |
| For the Deck | `"tof_height_m"` and `"tof_pitch_deg"` to put in `~/.config/wave-rover/deck.json` | Nothing is written to the Deck. Scale, roll and line-of-sight readings have no Deck setting yet |

With the sensor leaning back 15° (the next hood) only one row is all floor, so the floor cannot give height and pitch
both: the tool then takes the pitch from the wall and the height from that one row.

## How it works

A flat surface seen from the sensor satisfies `1/a = c0 + c1·tan(az) + c2·tan(el)`, where `a` is a zone's distance
along the sensor's axis and `az`, `el` its angles off the axis. Each surface is one least-squares fit of three
numbers: its distance is `1/|c|` and its direction `c/|c|`. Which zones see only wall and which only floor is worked
out from the assumed mounting, then again from the first fits, so a wrong starting pitch corrects itself. Zones that
sit off the surface the others agree on are dropped and named.

Limits, all unverified on the rover ⚠️:

- Zone angles are the Deck's: 7.5° a zone in even steps. ST's own zone map for the VL53L7CX is not used.
- A zone's reading is treated as the reading of its middle. Over the floor it leans to the near edge.
- The scale is only as good as the tape distance and where on the module the "face" is taken to be.
- The `side` check and the mirrored-frame advice assume the hand is the only near thing.

When a run on the rover settles something, record it in [robot-spec.md](../ai-context/robot-spec.md) and the
[sensors doc](../subsystems/sensors/README.md), and take it out of [open-questions.md](../ai-context/open-questions.md).
