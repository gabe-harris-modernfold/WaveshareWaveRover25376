# Human-sensing trials

How to refine the rover's people sensing with real recordings. You set up a scene and record it, then
`deck/human_trials.py` replays it through the same tracker the Deck runs (`deck/person_track.py`). It scores the
result against what you measured with a tape, and searches the tracker's thresholds. No trial drives the rover.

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
| HUSKYLENS 2 | Person, face recognition (*which* person), pose (17 points), **fall detection**, gaze, hand gestures, emotion | ❌ **The largest unused capability.** It is not mounted or wired. It was planned for the Zero 2 W's I²C bus 3 (0x50). It cannot share the ESP32's P1 bus: the JD eyes already use 0x50. See [huskylens2.md](../subsystems/sensors/huskylens2.md) |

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

None yet.
