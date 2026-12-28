# ToF point clouds

The front ToF sensor (SEN0628, 8 × 8 zones, 60° × 60°) as points in space: one frame, a steadied stack, or an
all-round cloud from a turn on the spot. What the clouds are, how good they can be and what is still unmeasured is in
the [spec](../project/tof-point-cloud-spec.md). This page is how to make and look at them.

**State (2026-12-28):** frame, stack and spin clouds all run on the rover: two spins, one each way, closed their
loops within 2.1° and 0.9° ([results](../project/tof-point-cloud-spec.md#results-so-far)). The cloud's sizes have not
been checked against a tape ⚠️.

`tof_cloud.py` and the Console's CLOUD page never move the rover. They read (`T:158`, `T:130`) and switch the sensors'
background read on if it is off (`T:152`, put back afterwards). The turn for a spin cloud is made from the Deck, or by
`tof_spin.py --spin`, the one tool here that drives.

## The three clouds

| Cloud | The rover | You get | How |
|---|---|---|---|
| Frame | Anything | Up to 64 points, 60° × 60° ahead | `tof_cloud.py frame`, or LIVE on the CLOUD page |
| Stack | Parked | The same, each point the middle of 16 readings, with their spread | `tof_cloud.py stack`, or STACK on the CLOUD page |
| Spin | One turn on the spot | Up to about 2 900 points all round, 17° down to 43° up | A scan spin from the Deck, then `tof_cloud.py grab` or GRAB SPIN |

A point stands for the patch its zone covers: 13 cm across at 1 m, 26 cm at 2 m. The pictures draw every point that
wide. It is a coarse cloud: good for walls, openings, furniture and a person's outline, not for small things.

## On the PC: the Rover Console

```powershell
console\.venv\Scripts\python.exe console\rover_console.py
```

Open the **CLOUD** page ([Rover Console guide](rover-console.md)).

| Control | Does |
|---|---|
| LIVE, STACK, SPIN | Which cloud is shown. STACK starts again when the gyro says the rover moved |
| GRAB SPIN | Reads the board's 30 s ToF, gyro and thermal rings and builds the cloud of the turn they hold |
| STEP SCAN | Builds it only from frames taken standing still (for a turn made in steps) |
| LOAD, SAVE | A saved `.ply` or recording; SAVE writes `.ply`, `.pcd` and, for a spin, the rows as `.json` to `out/tof_cloud/` |
| COLOUR BY | Height, range, kind (wall, overhead, floor, drop), warmth (the thermal pixel looking the same way) or the spread of a stacked zone |

Drag the big view to turn it, roll the wheel to zoom, double-click to put it back. Point at a square to read its
range, height, patch width and zone. The panels on the right give the points by kind, the mounting used, the spin's
figures and what was worked out: the nearest things with their size (frame, stack), or the outline and the openings
(spin).

`--demo` shows the page without a rover: its GRAB SPIN builds a made-up room.

## From the command line

```powershell
python local/tof_cloud.py frame
```

```powershell
python local/tof_cloud.py stack
```

```powershell
python local/tof_cloud.py grab
```

| Command | Does |
|---|---|
| `frame` | The newest frame as a cloud |
| `stack --frames 16` | The middle of that many frames; warns if the gyro says the rover moved |
| `grab` | Pulls the rings and builds the spin cloud of the longest turn in them |
| `watch` | Waits (10 minutes, `--minutes`) for the next turn of 300° or more, and grabs it by itself 1.5 s after it ends: no need to be quick |
| `replay FILE` | The same from a saved grab, a `tof_cal.py` or `ir_tof_video.py` recording, or a Deck recording (`rec-*.jsonl`) |
| `compare A.ply B.ply` | Two clouds from one spot: how far the second is turned against the first, and what came and went |
| `demo` | A made-up room, no rover |
| `view FILE.ply` | The picture of a saved cloud again |

`grab`, `replay` and `demo` take `--which N` (which turn of the recording, from 0), `--lag S` (the frames' age, instead
of fitting it), `--no-fit` and `--still` (a step scan). `--host` and `--note "..."` go before the command.

Every cloud is written to `out/tof_cloud/` four ways:

| File | For |
|---|---|
| `.ply` | MeshLab, CloudCompare. Coloured by height; carries every field of a point |
| `.pcd` | PCL and ROS tools |
| `.png` | Four views: from above, at an angle, from the right side, from behind |
| `.json` | The rows it was made from, to `replay` |

## Making a spin cloud

1. Stand the rover on a clear floor with room to turn, nothing on its cable side. Unplug any cable.
2. On the Deck, open SCOPE and hold **A** until the rover has turned once and stopped by itself (about 9 s).
3. Within 20 s, press GRAB SPIN on the CLOUD page or run `tof_cloud.py grab`. The board keeps 30 s. Or start
   `tof_cloud.py watch` before the spin: it grabs the turn by itself when it has ended.

Or let the PC make the turn, with the same clear floor and no cable:

```powershell
python local/tof_spin.py --spin
```

| Option | Does |
|---|---|
| (none) | Says what it would do and does not move |
| `--spin` | One turn of 365° counter-clockwise at 40 °/s, held on the gyro, then the cloud (about 14 s) |
| `--dps -40` | Clockwise |
| `--floor laminate` | Laminate's spin gains. Carpet's are the default: with laminate's on carpet the rover stuck and slipped for 7 s (2026-12-28). The line printed after a spin says which floor the power it took points to |
| `--ms 100` | Reads the ToF every 100 ms for the spin: twice the frames. Not tried on a spin yet ⚠️ |

It stops by itself when the turn is complete, after a time limit, when the gyro says the rover is not turning
(something holds it), when it is tipped or picked up, when the rover stops answering, and on Ctrl-C.

To look at a saved spin in the Console:

```powershell
console\.venv\Scripts\python.exe console\rover_console.py --cloud out\tof_cloud\20261228-174629-spin.json
```

What the report says:

| Line | Meaning |
|---|---|
| `turn` | How far and how fast the gyro says it turned, and how many frames were taken standing still |
| `loop` | How far the end had to be turned to lie on the start. That is the gyro's error over the turn; every heading is scaled to take it out. "Not closed" means the turn was under 330°, or the scene does not fix the bearing (an empty or round room) |
| `frame age` | How old a frame is when the board stamps it, fitted from the frames taken standing still before and after the turn. "Not fitted" means there were none: wait a second before and after the turn |
| `outline`, `opening` | The nearest thing each way, and the gaps. A gap is "nothing came back": a doorway, or a wall too far or too dark |

Keep the rover on the spot: the cloud is built as if it only turned.

## The mounting

[`local/config/tof.yaml`](../../local/config/tof.yaml) holds where the sensor sits (lean 13.0°, height 100 mm, 61.5 mm
ahead of the chassis centre), how the frame is turned, the reading's correction (−11.7 mm, ÷ 0.9996) and the frame age
used when none can be fitted (0.15 s, a guess). The command-line tool reads it. The Console's CLOUD page takes the
lean and the height from the Console's own settings (`tof_pitch_deg`, `tof_height_m`) and the rest from this file.

## In ROS

`wave_rover_driver` publishes each frame as `tof/points` (`sensor_msgs/PointCloud2`, frame `tof_link`, fields x, y, z,
range, zone) when `tof_stream_ms` is set in `driver.yaml`; the URDF has the `tof_joint`. Written, not run under ROS ⚠️.
See [ROS mode](../modes/ros-mode.md).

## Inside

| File | Job |
|---|---|
| [`core/wave_rover/tof_cloud.py`](../../core/wave_rover/tof_cloud.py) | All the geometry, plain Python: points, stack, spin, loop closing, frame age, outline, files, made-up rooms |
| [`core/tests/test_tof_cloud.py`](../../core/tests/test_tof_cloud.py) | 21 checks; `python core/tests/test_tof_cloud.py` |
| [`local/tof_cloud.py`](../../local/tof_cloud.py) | The command-line tool and the PNG |
| [`local/tof_spin.py`](../../local/tof_spin.py) | The turn from the PC, then the cloud |
| [`console/page_cloud.py`](../../console/page_cloud.py) | The CLOUD page |

## Not yet verified ⚠️

- A spin cloud's sizes against a tape, how far the rover wanders in a spin, and blur.
- The frame age: two fits, 69 and 96 ms, the first from a jerky turn.
- The openings: two spins from the same spot named different ones.
- `grab` and `watch` after a spin made from the Deck (both spins so far were made by `tof_spin.py`).
- The thermal array's left-right, which the warm points rest on.
- The ROS publisher and the URDF joint.
- That the rover turns about its chassis centre, and the sensor's 61.5 mm ahead of it (CAD, not measured).
