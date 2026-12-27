# Human-sensing trials

How to refine the rover's people sensing with real recordings. You set up a scene and record it, then
`deck/human_trials.py` replays it through the same tracker the Deck runs (`deck/person_track.py`). It scores the
result against what you measured with a tape, and searches the tracker's thresholds. No trial drives the rover except `drive-2s`, which needs `--drive` (below).

Every threshold in `person_track.py` is a first guess until these trials have run ⚠️. The tracker's tests
(`python deck/test_person_track.py`) run on made-up frames only.

## What the tracker does (2026-12-20)

`perception.assess()` judged one reading of each sensor at a time. `person_track.Tracker` follows a person over time:

| Problem with one-frame judging | What the tracker does |
|---|---|
| A radiator, monitor or mug reads as WARM BODY for as long as it is there | While parked, each thermal pixel learns the room (`BG_TAU_S` 30 s). Heat that does not move and that the radar does not back fades out in about a minute. A warm blob the radar backs learns 10× slower, so a seated person stays |
| The radar's range jumps 1–2 m between readings, and its speed does not match its range (Q41) | The radar is smoothed over 1 s: the share of readings with a target (`RAD_HIT`), and the median range and speed. Approaching and leaving come from the track's own range trend over 2 s, not from the radar's speed |
| A radar on a moving rover sees the whole room move | The radar is not believed while the wheels turn or the gyro reads above 4 °/s, or for 1.5 s after the rover stops. The card says RADAR PAUSED |
| The range is the radar's, which is the noisiest | The range comes from the ToF when it agrees (about ±5 %), then from the smoothed radar, then roughly from the warm blob's width (marked `~`) |
| A wall at the radar's range counts as agreement | The ToF must see something person-sized (0.15–0.9 m wide) at the thermal bearing, or something that moved in, at the radar's range |
| A warm room, or a coat, hides a person from the thermal array: no bearing | The ToF learns the room's depth too. A zone that is now much nearer is "something moved in", and with the radar that gives a bearing without thermal |
| The bearing is lost the moment a frame misses, and goes wrong when the rover turns | The track keeps its bearing and range for 20 s (LAST SEEN). The gyro turns the bearing while the rover turns |
| The level flickers between frames | A level steps up at once and steps down only after 1.5 s (`HOLD_S`) |
| Two people: the warmest wins, frame by frame | Every warm blob is found. The track stays on the blob nearest its bearing; the card says how many it sees |
| A crossing walker shows only as STILL | The bearing's rate gives CROSSING LEFT / RIGHT |

## Capability audit: what each sensor can do, and whether it is used

| Sensor | Capability | Used for people? |
|---|---|---|
| SEN0610 radar | Target yes/no, range, speed (speed mode) | ✅ smoothed. Speed is shown only as a fallback, marked `?` (Q41) |
| | Presence mode (still people, micro-motion) | ✅ when the radar is in mode 0. The `presence-seated` trial checks whether it sees a still person |
| | `energy` | ❌ It jumps 490–63 184 with no pattern (2026-12-19). The trials record it |
| | Detection settings (threshold, range window, micro-motion) | Tuned and saved 2026-12-20 (`thr` 40). Not changed by these tools |
| AMG8833 thermal | 64 pixels, 0.25 °C | ✅ background-subtracted blobs, every warm blob, width → rough range |
| | **Twice moving average** (AVE register, spec §7) | 🆕 `{"T":151,"ave":1}` (firmware 2026-12-20). Off by default until `empty` vs `empty-ave` shows it helps |
| | 10 fps | Partly: the Deck reads at 5 fps (200 ms) to spare the I²C bus (Q17). `record --amg-ms 100` tries 10 fps |
| | Thermistor `th` | Recorded and compared with the scene's median. Not used to detect: it reads the board, which the hood warms |
| | INT pin (threshold interrupt) | ❌ Not wired. Not needed: the ESP32 polls |
| SEN0628 ToF | 64 distances | ✅ object width, agreement with the radar's range, learned room depth (something moved in), the range itself |
| | 4×4 at 60 Hz | ❌ Too coarse for a person's width |
| IMU | `gz` | ✅ pauses the radar while turning; turns the track's bearing |
| AS7341 spectral | Light, colour, flicker | ❌ Not a people sensor. Room light does not change thermal or radar. A dark room could switch the camera to IR later |
| HUSKYLENS 2 | Person, face recognition (*which* person), pose (17 points), **fall detection**, gaze, hand gestures, emotion | ❌ **The largest unused capability.** It is not mounted or wired. It is planned for the Orange Pi Zero 2W's add-on I²C bus (pins 27/28, 0x50). It cannot share the ESP32's P1 bus: the JD eyes already use 0x50. See [huskylens2.md](../subsystems/sensors/huskylens2.md) |

## Running a trial

Rover parked, on cells or USB, project firmware, Deck app **closed** (one client at a time). From the PC:

```
python deck/human_trials.py list
python deck/human_trials.py record seated-2m --host 192.168.4.1
python deck/human_trials.py record seated-2m --port COM5 --truth range=1.95
```

`record` sets the radar mode the trial needs and starts the sensor stream (`T:152`). It waits for Enter, then polls
`T:130` at 10 Hz and `T:126` at 5 Hz. At the end it stops the stream and puts the radar back in speed mode. The file
goes to `data/human-trials/<date>/<trial>.jsonl`, and a score line is printed. Measure range with a tape from the
hood's front face and put the real value in `--truth`.

| Trial | Time | What it settles |
|---|---|---|
| `orient-left`, `orient-high` | 15 s each | Which way round and which way up the thermal and ToF arrays are on the rover (⚠️ open in `perception.py`). **Run these first**: the other scores depend on them |
| `empty` | 2 min | False contacts in an empty room; the radar's empty-room false targets (Q41); thermal noise as mounted |
| `empty-ave` (`--ave on`) | 1 min | Thermal noise with the sensor's own averaging, against `empty` |
| `heat-source` | 3 min | A mug or laptop is learned into the room, not tracked |
| `seated-1m`, `-2m`, `-3m` | 1 min each | Range accuracy of the ToF, the radar and the blob width; a still person is not learned away |
| `standing-left`, `-right` | 30 s each | Bearing accuracy at ±20° |
| `walk-toward` | 45 s | Approaching / leaving, and the radar's speed against the ToF's range change (Q41) |
| `cross` | 30 s | CROSSING, and the track following across the view |
| `two-people` | 30 s | Counting, and the track staying on one person |
| `turn-by-hand` | 30 s | The gyro turning the bearing (motors off, turned by hand) |
| `presence-seated`, `presence-empty` | 1 min each | Whether presence mode sees a still person, and its false rate |

About 15 minutes in all, plus setting up.

### The drive trial (`drive-2s`, added 2026-12-20)

The one trial that moves the rover. It exists because the wheels have no encoders: the ToF (against a wall) and the
gyro are the only record of what a drive did, and the tracker's radar pause and the IMU vibration work both need
recordings made while moving. A first hand-run on 2026-12-20 (2 s each way at `L`=`R`=0.15, polled over HTTP at
5-10 Hz): the ToF's wall came about 0.1 m closer on the forward leg and about 0.3 m further on the reverse leg, and the
firmware's fused yaw moved +9° then +36°. The gyro samples of the same run integrate to only -0.5° then +17°, and had
gaps up to 1.5 s, so a short turn between samples is missed: **which of the two is right is not known** ⚠️ (the
ToF's change is also inflated by the turn). Do not assume a straight, symmetric drive, and do not trust a turn
from point-sampled gyro data; the scorer prints both and marks the gyro's `?` when it had gaps.

```
python deck/human_trials.py record drive-2s --host 192.168.4.97 --drive
python deck/human_trials.py record drive-2s --port COM5 --drive --drive-power 0.2   # capped at 0.25
```

- Refuses without `--drive`. Legs have moved the rover 0.36 m forward and 0.45 m back in 2 s, so keep 0.6 m clear ahead
  (`--drive-clear` can lower the check, never under 0.45 m) and 0.5 m behind, on every side and hands off the wheels (the ToF only sees ahead).
- Before moving it asks the ToF for a frame and the board for the battery. It does not drive if a wall or a drop
  is within 0.6 m in the middle four columns, if no frame comes back, or under 10.5 V.
- Plan: still 3 s, forward 2 s, still 2 s, back 2 s, still 3 s. A motion command goes out at each phase change and every 0.5 s while moving, and
  three stops go out however it ends (Ctrl-C, an error). The firmware's own 3 s heartbeat is the last backstop.
- The file also holds each motion command (`cmd`), each phase change (`mark: phase`) and, over HTTP, every reply's
  round trip in ms (`rtt`, on every trial now), so a slow link shows in the score.
- `score` prints, per leg, the ToF's range change (the median over the zones that are a wall in both stills and read
  0.15-3.5 m, floor zones left out; forward at a wall is negative) and the turn, as the gyro's
  integral and the firmware's yaw side by side (degrees); the vibration (std of `az`, mg) moving against still; the
  radar's range span and hit share moving against still; the IMU and ToF sample rates; and the link's median, 95th
  percentile and worst round trip. `replay` on a drive file prints the same line.
- Over HTTP the board answers about 20 `T:126` or 26 `T:130` calls a second in all (measured 2026-12-20), so the
  trial polls `T:126` every loop and `T:130` (where the ToF, radar and thermal readings ride) every 0.2 s: the gyro
  got 9.5 Hz in the first run (a `T:130` reply with the sensor frames takes about 94 ms, a `T:126` about 47 ms). Far too slow for a vibration signature (see
  [imu-vibration-sensing.md](../subsystems/sensors/imu-vibration-sensing.md)): use `--port` for that.

**Not done:** `T:126` (the IMU) still carries no board clock, so the gyro is timed by when the PC received it. `T:1001`
does carry `utc` (ms, once SNTP is valid) and it is saved in every recording, so the sensor frames can be timed on
the board's clock. The ToF's own near readings (3-35 mm cells, the nose and hood) need no mask: `perception.tof_zones`
already tags them `self` and the bottom row `floor`.

## Scoring and tuning

```
python deck/human_trials.py score data/human-trials/2026-12-21
python deck/human_trials.py replay data/human-trials/2026-12-21/walk-toward.jsonl
python deck/human_trials.py tune data/human-trials/2026-12-21
```

`score` prints one line per trial:

- **right**: share of time at TRACKING or better with a person in view, or with no contact at all when nobody is there.
- **track** and **lock**: share of time at TRACKING and at HUMAN LOCK.
- **range err** and **bearing err**: median error against your tape.
- **people**: how many warm blobs it counted.
- **motion**: share of motion labels that match the trial.
- **radar hits** and its range error.
- **noise**: the median per-pixel thermal spread (meaningful only in a still scene).
- **orient**: whether the hand showed on the expected side for the thermal array and the ToF.

The first 5 s are not scored. `tune` searches `FG_C`, `BLOB_MIN_C`, `BG_TAU_S`, `RAD_HIT`, `HOLD_S` and `NEW_M`
against every recording in the folder, and prints the best values. It does not edit the code. Copy the values into
`person_track.py`, rerun `score`, and record the results in the sensors doc.

## Results

**`drive-2s`, 2026-12-20, one run** (`data/human-trials/2026-12-20/drive-2s.jsonl`, Wi-Fi to 192.168.4.97, power 0.15,
facing open space: no wall in view, so the ToF's range change could not be scored):

| | |
|---|---|
| Vibration (std of `az`) | 91 mg moving against 2 mg parked: the tread/floor roughness signal is there even at 9.5 Hz |
| Turn, gyro against fw yaw | Net -11° against -11° once the torn gyro reads are taken out (below). Per leg they disagree (forward -3° against +5°, reverse -9° against -16°), and the reverse leg's gyro had a 0.39 s gap |
| Torn gyro reads | 5 of 116 `gz` samples: lone spikes of +15.1, +14.9, +15.1 and -16.5 while parked. 16 dps is 256 LSB at the stock ±2048 dps range, which fits a high byte that changed between the two bytes of a read (`QMI8658.cpp readWord_reg`) ⚠️ not proved on the board. The fused yaw takes them in too (a +0.7° step each). `despike_gz` removes them from the scorer, and the Deck's link filters them live (`deck/gyro_filter.py`, 2026-12-20): `replay` runs the same filter, and `person_track` counts a turn only after two distinct gyro samples |
| Radar | Range jumped between 1 and 8.8 m with nothing moving: 5.1 m span parked, 3.3 m moving. Unusable as a range in this room (Q41) |
| Link | `T:126` 47 ms median, `T:130` 94 ms, worst 391 ms; IMU 9.5 Hz, longest gap 0.39 s; ToF 3.6 Hz |

Second run, facing a flat wall measured at **24.0 in (0.610 m) by tape**, sensor to wall
(`drive-2s-wall.jsonl`, `--drive-clear 0.3` at the time; the floor is now 0.45 m):

| | |
|---|---|
| ToF against the tape | 0.608 m median over 5 frames (23.9 in), -0.3 %; 0.599 m in the trial's own still window, -1.8 %. One point, one wall ⚠️ |
| ToF range change | Forward **-0.36 m** (it ended 0.24 m from the wall), back **+0.45 m**: the two legs of one command differ by 25 %, and the net is 0.09 m backward. The first run's legs were 0.1 and 0.3 m, so a leg is 0.1-0.45 m at 0.15 for 2 s |
| Turn, gyro / fw yaw | -9.3° / -8.8° net; forward -2° / -4°, reverse -8° / -5° |
| Torn gyro reads | 0 of 93 this time (5 of 116 in the first run) |
| Vibration | 111 mg moving, 1 mg parked |
| Radar | Range spans 3.1 m moving and 2.8 m parked, in front of a wall: still no use as a range |
| Link | IMU 7.7 Hz (longest gap 0.34 s), ToF 3.4 Hz, round trip 63 ms median, 172 ms p95, 500 ms worst |

The preflight refused the first attempt on a floor-looking zone that read 0.28 m against a nearest floor of 0.36 m;
the rule now ignores floor zones unless they read under half the nearest floor distance, and takes three frames. Facing
the wall at 0.41 m it refused again on zones beside the rover's own hood (0.16-0.25 m, one frame in three): a "wall" under
0.3 m that touches a zone seeing the rover itself is now ignored as spill.

**`drive-2s --drive-power 0.09`, 2026-12-20, three runs** (`drive-2s-p09-1..3.jsonl`, wall 0.69 m ahead at the start): forward
-0.18, -0.19, -0.20 m, back +0.20, +0.20, +0.21 m by the ToF. Over the command time that is 0.093-0.100 m/s forward
and 0.104-0.106 m/s back (the wall starts to move about 0.4 s after the first command and keeps moving about 0.3 s
after the stop), much more repeatable than the legs at 0.15. Net turn -3° to -5°; torn gyro reads 0, 3, 3 of about 100.
These were the first `track_spin` creep speed (0.095 m/s; replaced by the hallway figures below; the 0.15 m/s it
asked for was 1.6× too fast) and kept `BACK_SHARE` 0.5 (real travel back is about 0.55 of the forward).


**Hallway creep rounds, 2026-12-20:** the tracking spin's creep speed is now counted per direction
(`track_spin.CREEP_FWD_MS` 0.058, `CREEP_BACK_MS` 0.100), the lower forward and higher reverse of the two floors measured, so
the leash is never overstated. Details and the round log: [drivetrain doc](../subsystems/drivetrain/README.md).
