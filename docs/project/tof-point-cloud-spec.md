# Spec: point clouds from the ToF sensor

**Status (2026-12-28): the frame, stack and spin clouds are built and run on the rover** (library, command-line
tools, the Rover Console's CLOUD page), with the ROS publisher written but not run. How to use them: [ToF point clouds](../guides/tof-point-clouds.md).

| Part | State |
|---|---|
| Frame and stack clouds | ✅ Run on the rover, parked (reads only). The three wall recordings of 2026-12-23 replayed: [results](#results-so-far) |
| Spin cloud, loop closing, frame age | ✅ Two spins of the real rover, one each way, made from the PC with `local/tof_spin.py` at the owner's request: [results](#results-so-far). No taped room yet, so the cloud's sizes are unchecked ⚠️ |
| Step scan | The cloud side is built (frames taken standing still, the middle of each stop). The move itself is not: [decision 1](#12-decisions-for-the-owner) |
| ROS `tof/points`, `tof_link` | Written; never run under ROS ⚠️ |
| Drive clouds | Not started: they wait for the LiDAR |

Every "expected" figure in section 6 is worked out from the wall and floor calibration of 2026-12-23
([sensors § calibration](../subsystems/sensors/README.md#calibration-tooling-2026-12-23)), not measured on a cloud ⚠️,
except where a result is given.

## 1. Summary

The front ToF (DFRobot SEN0628, 8 × 8 zones, 60° × 60°) gives 64 distances five times a second. Each distance, with
the zone's direction and the sensor's mounting, is one 3-D point. This spec says which clouds the rover can make from
that, how good they can be, and what to build.

| Cloud | The rover | Covers | Points | Takes | Pose needed |
|---|---|---|---|---|---|
| **Frame** | Anything | 60° × 60° ahead | Up to 64 | 0.2 s | None |
| **Stack** | Parked | The same, averaged | Up to 64, each with its spread | 2 to 4 s | None |
| **Spin** | Turns once on the spot | 360° round, 17° down to 43° up | Up to 2 900 readings, 384 distinct directions | 9 s | Heading from the gyro |
| **Step scan** | Turns in 30° steps, reads standing still | The same | 768, each the middle of three readings | About 25 s ⚠️ | Heading from the gyro |
| **Drive** | Drives | The corridor it sweeps | 320 readings a second | Open | Position: **not available before the LiDAR** |

It is a coarse cloud. Each zone is 7.5° wide, so a point stands for a patch 13 cm across at 1 m. It is good for walls,
openings, furniture, a person's outline and height, and things above or below the LiDAR's scan plane. It is not a
replacement for the LiDAR and cannot do SLAM by itself.

The frame, stack and spin clouds need **no firmware change and no new motion code**: the frames already arrive
(`T:152`, `T:158`), and the Deck's scan spin already turns the rover.

### Results so far

- **A wall comes out flat to 0.5 to 0.6 % of its range** in the 24 middle zones (2.8 mm at 0.5 m, 4.1 mm at 0.8 m,
  5.6 mm at 1.2 m), each recording of 2026-12-23 taken as one stack cloud. With the outer ring of zones it is 0.9 %
  at 0.5 m, 1.2 % at 0.8 m and 2.7 % at 1.2 m, where the cone (1.4 m wide) was wider than the wall.
- **Distance against the tape:** 0.502, 0.815 and 1.204 m for 0.5, 0.8 and 1.2 m (middle zones). The 0.8 m recording
  has the rover 5° askew; with every wall zone it gives 0.802 m.
- **The module gives a new frame every 100 ms when asked** (rover, 2026-12-28: 141 frames in 14.5 s, none equal to the
  one before, 61 of 64 zones changed from frame to frame). The Deck and the Console ask every 200 ms.
- **Live, parked:** a frame cloud of 57 to 61 points and a stack of 16 frames, things at 0.5 m and 1.3 m told apart;
  the stacked zones spread by 1.4 % of the range in the middle zone (a cluttered scene, not a wall).

**Two spins on the spot, 2026-12-28** (carpet, a cluttered spot with things 0.2 to 2.4 m off, `local/tof_spin.py`,
recordings `out/tof_cloud/20261228-174500-spin.json` and `-174629-spin.json`):

| | Spin 1, counter-clockwise | Spin 2, clockwise |
|---|---|---|
| Spin gains | laminate's | carpet's |
| Turn by the gyro | +379.8° in 15.6 s | −378.3° in 9.9 s |
| How it turned | Stuck and slipped for 7 s (0 to 55 °/s), then steady at 40 °/s | Steady: 39.5 °/s, spread 8.9 °/s |
| Loop: the end lies on the start after | −2.1° (gyro 0.55 % over) | +0.9° (gyro 0.24 % over) |
| Mismatch left in the overlap | 4.6 % of the range | 2.5 % of the range |
| Frame age, fitted | 69 ms | 96 ms |
| Points | 4142 from 91 frames | 2485 from 62 frames |
| Floor points | 8 mm above the floor in the middle, spread 23 mm | 2 mm, spread 24 mm |

- **The loop closes within the 3° target both times, before correction.** The gyro's scale is within 0.6 %.
- **Frame age: 69 and 96 ms**, against the Deck's guess of 150 ms. Two fits, the first from a jerky turn; a figure near
  0.1 s, not settled ⚠️. At 40 °/s the difference to 150 ms is 2 to 3° of bearing.
- **The two clouds lie on each other after a turn of 16.4°** (`tof_cloud.py compare`); the gyro says spin 2 began 17.7°
  from where spin 1 began. They agree to 1.3°, with a mismatch of 7.1 % of the range left: that holds the first
  spin's jerks and however far the rover wandered, which was not measured ⚠️.
- **The openings do not repeat:** spin 1 names one, spin 2 three, none shared. In a cluttered spot a zone that read
  nothing is mostly a far or dark thing, not a doorway. Not to be relied on yet ⚠️.
- **The floor stays flat** (spread 24 mm over 700 to 1100 floor points), so the lean and height hold through a turn.
- **The board's fused roll and pitch cannot be used during a spin:** they read up to 16° of roll and −23° of pitch
  while the floor points stayed on the floor. The cloud does not use them.
- **Laminate's spin gains do not hold a turn on carpet:** 7 s of sticking and slipping. Carpet's turned steadily, and
  the power it took (hold 0.284) is what the Deck's floor detection calls carpet.

## 2. Purpose

| Goal ([goals.md](goals.md)) | What a cloud adds |
|---|---|
| Locate and monitor a user | A person's width, height and posture (standing, seated, on the floor) from the points on them, with the thermal array marking which points are warm |
| Sensor node in a larger system | A room outline, openings, and "what changed since the last scan from this spot" |
| Haul things | Obstacles and drops in the path, including low ones the LiDAR's plane (188.9 mm up) passes over |

## 3. Scope and non-goals

In scope: turning frames into points, combining frames, files and a ROS message, a viewer, and the tests that say how
good the result is.

Not in scope:

- **SLAM from the ToF alone.** 64 beams in a 60° cone are too few to match scans reliably.
- **Processing on the robot.** The ESP32 and the Orange Pi forward frames; clouds are built on the PC or the server
  ([architecture](architecture.md)).
- **The safety stop.** That is the ESP32 reflex layer ([controller](../subsystems/controller/README.md)). A cloud is
  never a safety function.
- **Dense reconstruction.** See section 6 for why.

## 4. What the sensor gives

Measured facts are from the [sensors doc](../subsystems/sensors/README.md); the rest is marked.

| Item | Value | Status |
|---|---|---|
| Zones | 8 × 8, each 7.5° square, 60° × 60° in all | Product page; even 7.5° steps assumed, ST's own zone map not used ⚠️ |
| A reading | Distance **along the sensor's axis** in mm, not along the zone's line of sight | ✅ 2026-12-23 |
| Scale | `reading = 0.9996 × distance + 11.7 mm` | ✅ three walls; where the 12 mm comes from is open (question 43b) |
| Noise per frame (1 σ) | 0.7 to 0.85 % of range on a matt wall; 11 to 19 mm on the floor row at 0.39 m | ✅ |
| Zone-to-zone error | About 0.8 % of range, a repeating pattern | ✅ |
| Range | 20 to 3500 mm; 4000 means no target | Product page; 4000 seen on the unit |
| Frame rate | One fresh frame every 200 ms as the Deck and the Console ask; every 100 ms when asked (the poller's minimum). The VL53L7CX's limit at 8 × 8 is 15 Hz | 200 ms ✅; 100 ms ✅ 2026-12-28 (141 frames in 14.5 s, none repeated) |
| Mounting | Chip about 0.100 m above the floor, leaning 11.0 to 13.5° up (13.0° in use), 61.5 mm ahead of the chassis centre, frame turned `"hv"` | Height and lean ✅ within that band. The 61.5 mm is the CAD's figure (`hood_sensors.tof_frame`), the model drawn from the drawing and not measured on the part ⚠️. That the rover turns about its chassis centre is assumed ⚠️ |
| Zones that see the rover | r7c6 always (the nose), r7c5 and r7c7 in 19 to 38 % of frames | ✅ |
| Per-zone extras | None. The DFRobot firmware sends distances only: no signal strength, no status, no second target | Protocol as read 2026-12-19 |

### Where the cone looks (lean 13°, height 0.100 m)

| Row (0 = top) | Middle of the row, above level | Sees |
|---|---|---|
| 0 | +39.3° | Up to 1.03 m high at 1 m, 1.97 m at 2 m (top edge +43°) |
| 1 to 4 | +31.8°, +24.3°, +16.8°, +9.3° | Walls, furniture, people |
| 5 | +1.8° | Straight ahead |
| 6 | −5.8° | The floor from 0.60 m to 2.9 m, but it returns in only 1 % of frames |
| 7 | −13.3° | The floor from 0.33 m to 0.60 m, in every frame |

The cone is 1.15 m wide at 1 m. **Blind:** the floor nearer than 0.33 m, anything nearer than 20 mm, and most of the
floor beyond 0.6 m.

## 5. From a reading to a point

A zone at row `r`, column `c` of the turned frame (row 0 up, column 0 on the rover's left) reading `a` metres:

```
az = (c − 3.5) × 7.5°        right of the axis
el = (3.5 − r) × 7.5°        above the axis

sensor frame (tof_link: x out of the chip, y left, z up):
  x = a      y = −a·tan(az)      z = a·tan(el)

base_link (lean p up, sensor at x0 ahead and h up):
  X = x0 + x·cos(p) − z·sin(p)
  Y = y
  Z = h  + x·sin(p) + z·cos(p)
```

This is the model `local/tof_cal.py` fitted the walls with and `deck/perception.py` (`row_ahead`, `zone_at`) uses for
ahead and up. Before the transform: subtract the 11.7 mm, drop readings of 4000 and under 20 mm, and drop the zones
that see the rover.

For a spin, each frame's points are then turned by the rover's heading at the time the frame was taken. The sensor
sits 61.5 mm ahead of the turning centre, so the transform above must come first: the sensor swings round a circle.

### Fields of a point

| Field | Meaning |
|---|---|
| `x`, `y`, `z` | Metres, REP-103 (x ahead, y left, z up from the floor), in `base_link` or in the scan's start frame |
| `range` | The reading, mm, after the offset |
| `row`, `col` | The zone it came from |
| `w` | Width of the patch the zone covers there, metres (0.131 × range) |
| `kind` | `wall`, `floor`, `over`, `drop`, sorted by the rules of `perception.tof_zones` (`tof_cloud.sort_zones`; a test holds the two together); `self` is dropped. A zone that read nothing gives no point, so the Deck's "nothing read where the floor must be" drop is not in a cloud |
| `t` | Board time of the frame, ms |
| `n`, `sd` | Stack and step scan only: readings combined and their spread |
| `temp` | Optional: the thermal pixel that looks the same way (section 8) |

## 6. Expected quality ⚠️

At range R on a matt surface, per point:

| Error | Size | At 1 m | Can it be reduced? |
|---|---|---|---|
| Across the beam | Half a zone: ±0.065 × R | ±65 mm | Not by averaging. The point is drawn at the zone's middle; the surface can be anywhere in the zone |
| Along the beam, noise | 0.7 to 0.85 % of R per frame | 8 mm | Yes: 16 stacked frames bring it near 2 mm |
| Along the beam, zone pattern | About 0.8 % of R | 8 mm | A per-zone table would halve it; judged not worth it (2026-12-23) |
| Height, from the lean not being known better than 11.0 to 13.5° | ±0.022 × R | ±22 mm | Yes: settle the lean (question 43a) |
| Bearing in a spin, gyro drift | 0.02 °/s once the bias is taken while still | 0.2° over 9 s | Already small |
| Bearing in a spin, frame age | Age × turn rate. The Deck guesses 0.15 s: 6° at 40 °/s | 105 mm | Yes: calibrate (section 7) or use the step scan |
| Bearing in a spin, blur | Ranging time × turn rate. Ranging time unknown ⚠️ | Up to one zone | Slower spin, or the step scan |

What follows from the table:

- **The beam width sets the limit.** A wall comes out flat to about 1 % of its range (already seen: 4.5 to 10.7 mm rms
  at 0.5 to 0.8 m). An edge, a chair leg or a door frame is placed only to within a zone: 13 cm at 1 m, 26 cm at 2 m.
- **A zone half on one thing and half on another reads a mix,** or flips between them from frame to frame (seen at the
  foot of a wall). Such points lie between the two surfaces and belong to neither. The stack's spread (`sd`) marks
  them.
- **"No target" is not "nothing there".** A dark or far wall, glass and a mirror return nothing too. A zone that read
  nothing adds no point and proves no free space, except the near floor (the drop rule, `TOF_FLOOR_SURE_M`).
- **Sunlight** shortens the range of a 940 nm sensor. Not measured ⚠️.

Targets for the first build, checked by the tests in section 11:

| Cloud | Target | Result |
|---|---|---|
| Frame, stack | A matt wall at 0.5 to 1.2 m fits a flat surface within 1 % of range rms, at the taped distance within 10 mm | Flatness met in the 24 middle zones (0.5 to 0.6 %), not with the outer ring at 0.8 and 1.2 m. Distance met at 0.5 and 1.2 m (2 and 4 mm); at 0.8 m 2 to 15 mm over, the rover askew ([results](#results-so-far)) |
| Spin | Start and end of a 365° turn agree within 3° before correction; a taped room's wall-to-wall size within 3 % plus one zone width | Start and end: met, 2.1° and 0.9° ([results](#results-so-far)). Room size: not measured ⚠️ |
| Step scan | As the spin, and a doorway's width within one zone width at its range | Not measured ⚠️ |

## 7. The clouds in detail

### Frame and stack

Reads only. The frame cloud is one transform of the newest frame. The stack takes the middle value of N frames per
zone (default 16, 3.2 s) while the gyro says the rover is still, and keeps the spread.

### Spin

One turn on the spot, frames taken while turning, each placed by the heading at its own time.

- **Motion:** the Deck's scan spin as it is (hold A, 40 °/s, 365°, `SCAN_DPS`). The cloud tool sends no motion.
- **Data:** the board's 30 s rings, pulled once after the spin: ToF frames and IMU rows carry the same board clock
  (`T:158`, `sensor_hist.h`), so Wi-Fi delay does not matter. A 9 s spin fits. A Deck recording
  (`rec-*.jsonl`, with `gz` and `hdg` ten times a second) works too, with the Deck's arrival times.
- **Heading:** `gz` summed over time, bias taken from the still seconds before the spin.
- **Closing the loop:** the frames of the last 60° of the turn look at what the frames of the first 60° saw. Row by
  row, the turn that lays the one on the other gives the turn's true size; every heading is scaled by it. A scene
  that does not fix the bearing (a round or an empty room) is left unclosed, and said so.
- **Frame age:** unknown ⚠️. Fitted from one spin: the frames taken standing still, before and after the turn, show
  things where they are; the frames taken turning show them late by the age times the turn rate. On made-up spins
  the fit comes back within 10 ms. A spin each way is then a check, not a need: both must give the same age.
- **Limits:** the rover may wander while it spins (skid steer, not measured ⚠️), the blur row of section 6, and the
  build assumes the rover turns on the spot: a turn made while driving gives a cloud, but a wrong one.

### Step scan

Turn 30° (four columns), stand still, take three frames, repeat 12 times. Every direction is seen from two stops. No
blur and no frame-age error, because every frame is taken standing still. **It needs a new scripted move,** which the
Deck spec's rule S4 allows only at the owner's request: see the decisions in section 12. The cloud side is built:
`SpinCloud(still_only=True)` (`--still`, STEP SCAN on the CLOUD page) keeps only the frames taken standing still and
takes the middle of each stop's frames, so any recording of a turn made in steps gives a step-scan cloud.

### Drive

Points taken while driving need the rover's position at each frame. There are no wheel encoders, and the Console's
dead-reckoned track (`console/fusion.py` `Odometry`) rests on first-guess noise figures checked only while parked ⚠️.
So drive clouds wait for a position from the server's LiDAR scan matching. The frame cloud still goes to the server
while driving, as a local obstacle layer (section 9): that needs no position history.

## 8. What is worked out from a cloud

| Product | From | Notes |
|---|---|---|
| Mount check | Stack | Floor and wall fitted flat: lean, roll, height. `tof_cal.py` does this already |
| Obstacle list | Frame, stack | Groups of points with position, width and height, each no finer than a zone |
| Height grid | Any | Highest and lowest point per 0.1 m cell: the costmap's input |
| Room outline and openings | Spin, step scan | Wall points as seen from above, lines fitted; openings as `perception.Scan` finds them, now from the sensor's true position |
| What changed | Two scans from one spot | Cells that gained or lost points |
| Warm points | Any, with the AMG8833 | The thermal array has the same 60° and 8 × 8, mounted beside the ToF, so pixel and zone look the same way beyond about 0.3 m. Its left-right is not checked on the rover ⚠️ (question 42) |
| Person's height and posture | Frame, with warm points | The top edge reaches 1.97 m at 2 m. Standing, seated or on the floor from the warm group's height. An idea, nothing tried ⚠️ |

## 9. What is built

| Part | Where | What |
|---|---|---|
| Geometry | [`core/wave_rover/tof_cloud.py`](../../core/wave_rover/tof_cloud.py) | Plain Python, no numpy: `ToFMount`, `frame_points()`, `Stack`, `SpinCloud` (heading from the IMU rows, loop closing, frame age, step scan), `outline`, `openings`, `height_grid`, `obstacles`, `changed`, `warm`, `fit_flat`, PLY and PCD writers, and made-up rooms (`Scene`, `synth_spin`). In `core` so the Console, the CLI and the ROS node share it |
| Mount values | [`local/config/tof.yaml`](../../local/config/tof.yaml) | Lean, height, position, flip, the reading's correction and the frame age. The Deck keeps its own lean and height in `deck.json`; the Console's CLOUD page takes lean and height from the Console's settings and the rest from this file |
| Tests | [`core/tests/test_tof_cloud.py`](../../core/tests/test_tof_cloud.py) | 21 checks: made-up frames of a wall, a floor, a box, a room with doorways and a round room; spins both ways, two spins in one recording, a short turn, a step scan; the sorting held against the Deck's; and the replay of the wall recordings in `out/tof_cal/` (skipped where they are not on the PC) |
| The turn, from the PC | [`local/tof_spin.py`](../../local/tof_spin.py) | `--spin`: one turn on the spot held on the gyro (the Deck's `SpinLoop`, each wheel command answered with a gyro reading), then the cloud. **The one cloud tool that moves the rover.** Stops when the turn is complete, the time is up, the gyro says nothing turns, the rover tips, or the link drops |
| CLI | [`local/tof_cloud.py`](../../local/tof_cloud.py) | `frame`, `stack`, `grab` (the spin cloud from the rings after a Deck scan spin), `replay FILE`, `compare A B`, `demo`, `view`. Writes `.ply`, `.pcd`, `.png` (four views) and `.json` (the rows, to replay) to `out/tof_cloud/`. Like `ir_tof_video.py`, it never sends a motion command |
| Viewer | Rover Console, its own [CLOUD page](../guides/rover-console.md#pages) | A view that turns with the mouse and three flat ones (from above, from the right side, from behind), painted with Qt alone: no PyOpenGL needed. LIVE, STACK, SPIN (GRAB SPIN reads the rings), LOAD, SAVE, colour by height, range, kind, warmth or spread. The PERCEPTION page was full, so the cloud has a page to itself |
| ROS | `wave_rover_driver`, `wave_rover_description` | `tof/points` (`sensor_msgs/PointCloud2`, frame `tof_link`, x y z range zone, up to 64 points, off unless `tof_stream_ms` is set) and a `tof_joint` in the URDF. Written, not run under ROS ⚠️. On the server it feeds a Nav2 obstacle or voxel layer, as the sensors doc already plans |
| Firmware | None | Frames and the IMU already come with board timestamps |

Files: ASCII PLY (opens in MeshLab and CloudCompare; coloured by height) and PCD, with the fields of section 5.

## 10. Order of work

| Step | Content | Touches the rover? | State 2026-12-28 |
|---|---|---|---|
| 1 | Geometry, tests on made-up frames, replay of the 2026-12-23 wall recordings | No | ✅ |
| 2 | `frame` and `stack` live, PLY out | Reads only | ✅ run on the rover |
| 3 | `grab` after a Deck scan spin; loop closing; frame age | The owner spins it from the Deck, or `tof_spin.py --spin` from the PC | ✅ two spins, from the PC. `grab` after a Deck spin not tried ⚠️ |
| 4 | Console views; warm points | Reads only | ✅ CLOUD page run on the rover; warm points built, not tried on a person ⚠️ |
| 5 | Step scan | New scripted move: owner's decision | Cloud side built; the move not |
| 6 | ROS `PointCloud2`, URDF joint, Nav2 layer | With the Orange Pi and the server | Publisher and joint written, not run ⚠️; no Nav2 layer yet |
| 7 | Drive clouds | After the LiDAR | Not started |

## 11. Tests on the rover

One at a time, the rover parked unless the test says otherwise.

| # | Test | Passes when | Result |
|---|---|---|---|
| 1 | Stack before a matt wall at a taped 1.000 m | Flat within 1 % rms, 1.000 m within 10 mm | Not run at 1.000 m. The recordings at 0.5, 0.8 and 1.2 m: [results](#results-so-far) |
| 2 | Stack with a box of known size 0.5 m ahead | Width and height within one zone width (66 mm) | Not run ⚠️ (passes on a made-up box) |
| 3 | Spin in a room with taped wall-to-wall sizes | Loop closes within 3°; sizes within 3 % plus a zone | Loop: ✅ 2.1° and 0.9°. Sizes: not run, nothing was taped ⚠️ |
| 4 | Spin clockwise, then counter-clockwise, same spot | Both give the same frame age, and `tof_cloud.py compare` lays one on the other | Run once 2026-12-28: 69 and 96 ms (the first turn was jerky); the clouds agree to 1.3° of bearing, 7.1 % of the range left. To repeat with two steady spins ⚠️ |
| 5 | Spin, then measure where the rover ended up | How far it wandered: a result, not a pass or fail | Not run ⚠️ |
| 6 | Poller at 100 ms for 15 s | Share of frames that are new: says whether 10 Hz is real | ✅ 2026-12-28: 141 frames in 14.5 s, every one new. 10 Hz is real |

## 12. Decisions for the owner

| # | Decision | Recommendation |
|---|---|---|
| 1 | Step scan: allow a new scripted move (12 turns of 30°)? | Still open. The moving spin closes its loop within 2° and lays a second spin on the first within 1.3°, so the step scan would buy less than expected; what it would still take out is blur, which has not been measured. If wanted: behind a held button on the Deck, like the scan spin. (`local/tof_spin.py --spin`, one turn from the PC, was made at the owner's request 2026-12-28; it is not a step scan) |
| 2 | A slower scan spin for clouds (say 15 °/s, 24 s)? | Try 40 °/s first; add a `deck.json` setting only if blur shows. Reading every 100 ms (test 6) halves the gap between frames at no cost in motion: 4° at 40 °/s. The ring then holds 16 s, still enough for a 9 s spin |
| 3 | Raw VL53L7CX data by replacing the module's RP2040 firmware (signal, status, sigma, up to four targets a zone, 15 Hz) | Not now. It would mark mixed and weak points properly, but it means writing and keeping module firmware, and whether DFRobot's firmware can be put back is not known ⚠️ |
| 4 | 4 × 4 at 60 Hz | No use for clouds: 16 beams of 15° |

## 13. Open points ⚠️

Listed as [open question 46](../ai-context/open-questions.md): the frame's age when it arrives, the ranging time
(blur), how far the rover wanders in a spin, whether the rover turns about its chassis centre and whether the sensor
sits where the CAD has it, ST's real zone angles against the even 7.5° assumed here, and dark, shiny and sunlit
surfaces. Settled 2026-12-28: the module gives new frames every 100 ms.
