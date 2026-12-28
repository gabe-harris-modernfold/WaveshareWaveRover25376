# Rover Console: the desktop developer console

A desktop app for the PC: telemetry, sensor check and diagnostics for the WAVE ROVER. It has every graph and
picture [Rover Deck](rover-deck.md) has, and the board's own health numbers on top (`T:160` to `T:163`, the event
log, crash records, loop task times, the sensor poller, the emote engine). Code: [`console/`](../../console/),
entry point [`console/rover_console.py`](../../console/rover_console.py).

**It reads; it does not drive.** Nothing in it sends a motion command unless you type one on the CONSOLE page with
ALLOW MOTION ticked.

**Status (2026-12-28):** run on Windows 11 against the pretend rover (`--demo`) and against the real rover over
Wi-Fi. On the rover: all 16 polls answered with none failed, round trip 15 to 50 ms (65 to 110 ms now and then with
P1 READS on), 14 to 17 commands a second at NORMAL, the board's loop at 3900 to 6400 passes a second meanwhile.
P1 READS switched the four sensors' background reads on and put them back on exit; FIND found the rover at its new
address. The CLOUD page showed the live frame as points and read the board's rings (155 frames) on the parked rover.
The rover stood parked: nothing was driven. Drills: 22 in `console/test_console.py`, 21 for the sensor
fusion (`console/test_fusion.py`), 12 for finding the rover (`console/test_find.py`). Serial (`--serial`) is
untested ⚠️.

## Install and run

It needs its own Python environment (Qt is not in the Deck app's one):

```powershell
python -m venv console\.venv
```

```powershell
console\.venv\Scripts\python.exe -m pip install -r console\requirements.txt
```

Then:

```powershell
console\.venv\Scripts\python.exe console\rover_console.py --demo
```

| Start it with | It talks to |
|---|---|
| (nothing) | the address `firmware/tools/ota.py` last used (`~/.wave_rover/ota.json`), else `192.168.4.1` |
| `--host 192.168.4.88` | that address, over Wi-Fi (`/js?json=`) |
| `--serial COM3` | USB serial at 115200; the port is opened without resetting the board |
| `--demo` | a pretend rover ([`console/fake_rover.py`](../../console/fake_rover.py)); no hardware |
| `--demo --shot out/console/shots` | the pretend rover, then saves a PNG of every page and quits (`--warm 30` gathers 30 s first) |
| `--cloud out\tof_cloud\FILE.json` | opens on the CLOUD page with that saved cloud or recording (`.ply`, `.json`, `.jsonl`) |
| `--find` | the PC's network: it searches it for the rover, prints what it found and quits ([Finding the rover](#finding-the-rover)) |

CONNECT in the top bar changes the target while it runs; FIND searches for the rover when its address is not known.
Settings are kept in `~/.config/wave-rover/console.json` (address, the rover's MAC address, the compass centre from its last spin, graph columns, time span, poll rate, `temp_unit` `"F"` or `"C"`, `tof_pitch_deg` 13.0 and `tof_height_m`
0.100 for the leaned hood).

## The top bar

Link lamp and word (LINK OK, NO LINK, PAUSED), round trip, commands a second, battery, current, loop rate, free
heap, the rover's and this PC's Wi-Fi signal, uptime and build. Then:

- **SHOW THE LAST 2 s / 10 s / 60 s / 10 min / 1 h**: the time every graph on every page shows. Up to 2 minutes a
  graph draws each sample; longer spans draw one-second averages (kept for an hour).
- **POLL FAST / NORMAL / SLOW**: how often the rover is asked (half, one, three times each poll's period).
- **P1 READS**: keeps the ToF, thermal, light and radar read in the background (see [What it sends](#what-it-sends)).
- **PAUSE**: stops asking. Typed commands still go out.
- **SNAPSHOT**: every status frame as it is now, to `out/console/snapshot-<time>.json`.
- **CSV**: the one-second averages of every channel, to `out/console/history-<time>.csv`.
- **FIND**: search this PC's network for the rover ([below](#finding-the-rover)). **CONNECT**: type an address, a
  serial port or `demo`.

## Finding the rover

The rover gets its address from the router, and the router may give it another one. The firmware announces no
network name (no mDNS), so the console looks for it ([`console/find_rover.py`](../../console/find_rover.py)).
When an address has not answered for 6 s, the status line says so and points at FIND.

FIND opens a dialog that names the network and what will be sent. Nothing goes out until SEARCH is pressed. Then:

1. **The likely ones.** The last address, then the devices in the PC's neighbour table (`arp -a`; `ip neigh` on
   Linux), the one with the rover's remembered MAC address first. Reading the table sends nothing. The console
   remembers the rover's MAC from its `T:405` reply while it is connected.
2. **The sweep,** only if step 1 did not find it: every other address of the network, once each.

Each device is asked for one status read, `{"T":130}` on port 80: the read the console polls with. It moves
nothing, and its reply carries no password. A device is the rover when it answers with a `T:1001` frame. The dialog
lists what it found (address, MAC, pack volts, which step found it); CONNECT TO IT switches the console over and
keeps the address for next time.

From the command line:

```powershell
console\.venv\Scripts\python.exe console\rover_console.py --find
```

It prints what it found. With exactly one rover found it keeps the address as the console's. It does not change
`~/.wave_rover/ota.json`: the firmware tools take the new address with `--host` once and remember it.

Limits built in (drilled in `console/test_find.py`):

- Only a network this PC is itself on, and only private addresses (192.168.x.x, 10.x.x.x, 172.16-31.x.x).
- At most the 254 addresses of the /24 round the PC's own address. On a larger network the rover can sit outside
  that part; step 1 still finds it if the PC has heard from it.
- A PC on several networks (a VPN, a virtual machine's): the one the rover was last on is picked. If the rover was
  on none of them, `--find` stops and asks for the network by name (`--find 192.168.4.0`), and the dialog says to
  pick one. A sweep never starts on a network nobody picked.
- Every device is asked once. One that takes the connection and says nothing is asked a second time (the rover
  serves one connection at a time and may be busy with Rover Deck).
- A sweep is a port-80 request to every device on the network. Run it on your own network only.

A sweep takes about 5 s. When no rover answers, it says how many other devices are on the network, which tells a
rover that is off from a wrong or empty network.

Run on the home network 2026-12-28. With the rover off: 253 addresses in 5 to 6 s, 12 other devices counted, and
the one that answers on port 80 with something else was correctly not taken for the rover. With the rover on: found
in step 1 (it was in the neighbour table) at the new address the router had given it; no sweep was
needed. Finding it by the sweep alone, and by its remembered MAC, are not yet seen ⚠️. The Linux and macOS
neighbour-table formats are parsed from written-down samples, not from a run ⚠️.

## Pages

| Page | What is on it |
|---|---|
| OVERVIEW | HEALTH (15 checks, each OK / WARN / FAIL with what was found; SENSORS AGREE sums up the fusion page's cross-checks), SENSOR CHECK (the ten I²C devices with address, part and reading), newest event-log lines, twelve number tiles with a small trace, six graphs, attitude horizon and compass (the fused estimate, with its error), the eyes, thermal and ToF pictures, the plan |
| GRAPHS | all 34 graphs in a grid: POWER, IMU, LINK, BOARD, SENSORS groups switch on and off, 2 to 8 across. A sixth group, FUSION, adds the 18 fusion graphs (off at the start: they have their own page) |
| PERCEPTION | thermal and ToF frames with each cell's number, the top-down plan, the light spectrum, what the person tracker makes of it (CONTACT), the poller's state, ten sensor graphs |
| CLOUD | the ToF's readings as points in space: a view that turns with the mouse and three flat ones (from above, from the right side, from behind). LIVE (the newest frame), STACK (the middle of 16 frames while parked), SPIN (GRAB SPIN reads the board's 30 s rings after a scan spin made from the Deck and builds the all-round cloud), LOAD and SAVE (`.ply`, `.pcd`), colour by height, range, kind, warmth or spread. A recording keeps the mounting it was made with. See [ToF point clouds](tof-point-clouds.md). A real spin has been shown on it from its saved recording (`--cloud FILE`); GRAB SPIN straight after a real spin has not been tried ⚠️ |
| FUSION | what the sensors add up to when read together, and whether they agree ([below](#fusion-what-the-sensors-add-up-to)) |
| DIAGNOSTICS | everything in the `T:160` reply as values, loop tasks (average, longest, share of the time), this console's own polls, I²C scan, chips switched on, poller rings, Wi-Fi, build and update state, clock, serial line, speech, wheel trim, eight board graphs |
| EMOTES | the eyes now, the engine's state, all 22 emotes playing, and the history (below) |
| LOG | the board's event log (level filter, follow), crash records in flash and one record in full |
| CONSOLE | type any JSON command; every frame out and back (TRAFFIC); a list of useful commands |

Point at any graph for the values at that moment. Each graph has one scale; values with different scales get
separate graphs. x, y and z are blue, orange and aqua everywhere. Temperatures show in °F unless `temp_unit` is `"C"`.

The pictures use Rover Deck's own code (`deck/perception.py`, `deck/person_track.py`, `local/compass.py`), so both
apps sort a ToF frame and find a person the same way. The compass is worked out on the PC from the raw magnetometer
and gyro, and needs one slow spin of the rover to calibrate, as on the Deck. The console does not spin the rover
itself: spin it from Rover Deck (the scan spin) or by hand, with the console connected.

### Emotes: now and over time

- **EYES NOW** is played from the firmware's own emote engine, not read off the LEDs: the board reports which emote
  is showing and why (`T:154` → `T:1013`), not the LED colours. The console runs the shared `eyes_emote.h` through
  the PC simulator ([eyes-simulator.md](eyes-simulator.md), `firmware/eyes_sim/build/eyes_sim`) and plays that
  emote from the moment it came on. The pattern is the engine's; the exact frame is not what the unit shows at that
  instant. If the simulator is not built, the panel says so and the rest of the page still works.
- **HISTORY** is a timeline: one lane for the emote, one for the reason (idle, sees you, obstacle, picked up, ...),
  a ▼ at each light flash. Below it: every change as a line, the time each emote showed, and the time by reason.
- The board keeps no emote history, so the console's starts when it connects and is lost when it closes. It asks
  once a second: a change shows up to 1 s late, and an emote that came and went inside a second is missed. A gap in
  the link shows as a dotted stretch.
- A click on an emote in the gallery shows it on the rover for 6 s (`{"T":154,"e":n,"ms":6000}`); AUTO EMOTE sends
  `{"T":154,"auto":0|1}`.

### Fusion: what the sensors add up to

The FUSION page shows estimates that no single sensor gives. They are worked out on the PC
([`console/fusion.py`](../../console/fusion.py)) from frames the board sends anyway: the page costs the rover no
extra command. Every estimate comes with how sure it is (± is one sigma).

| Estimate | Made from | How |
|---|---|---|
| Roll, pitch, heading, gyro bias | gyro + accelerometer + magnetometer | Three two-state Kalman filters (angle and that gyro axis's bias). The accelerometer corrects roll and pitch; the compass, levelled with the fused tilt, corrects the heading |
| Motion state: still, driving, turning, handled | accelerometer shake, turn rate, rocking rate, tilt | A four-state hidden Markov filter over the last second |
| Forward speed and a dead-reckoned track | accelerometer + ToF + "still" + heading | The accelerometer (gravity taken out with the fused pitch) carries the speed between fixes. The fixes: standing still (speed zero), the ToF's closing speed on what is ahead (the middle one of eight columns, so a person walking through does not count), and a wheel command sent from this console (weak) |
| Chance that a person is in front, with one range and bearing | radar + thermal array + ToF | A Bayes filter over the three votes of `deck/person_track.py`, each weighed by how often that sensor is right. Range and bearing are averaged by each sensor's error; one far from the best is left out |
| Battery rest voltage, pack resistance, charge drawn | volts + amps (`T:160`) | Recursive least squares on volts against amps. The resistance shows only once the current changes (a motor starting) |

The estimators lean on each other. "Still" from the motion filter lets the gyro read its own bias, sets the speed to
zero, and lets the radar be believed (a radar on a moving base sees the whole room move). The fused tilt levels the
compass and takes gravity out of the accelerometer.

A reading is trusted less when it cannot be right:

- **Accelerometer:** while the rover shakes or its total reading is off its resting value (it is accelerating).
- **Compass:** when the field's strength or dip moves off what it has been (steel, a motor, a cable). Past twice
  the usual spread it is not used at all, and the heading holds on the gyro. A reading more than 3 sigma from what
  the filter expects is refused; if every reading is refused for 8 s, the filter takes its own heading as lost.
- **ToF closing speed:** while the IMU says the rover is still (then what moves is the world) or while it turns.
- **Radar:** while the rover moves and for 1.5 s after. **Thermal:** a miss counts for nothing in a room as warm as skin.

On the page:

- **FUSED STATE:** the numbers, with their error and which sensors carried them.
- **CROSS-CHECKS:** pairs that should tell the same story, each OK or WARN with the figures: accelerometer total
  against 1 g, gyro at rest against zero, accelerometer against gyro, compass against gyro, the magnetic field
  against its usual strength and dip, the board's own tilt and yaw against the fused ones, the board's "picked up"
  against the motion filter, ToF against radar on a person, ToF closing speed against the IMU, the IMU's thermometer
  against the thermal array's, volts against amps, and the two ends of the Wi-Fi link.
- **HEAT × RANGE:** the ToF and the thermal array as one picture, from above. Each of the eight bearings is a wedge
  as long as the nearest solid thing there, coloured by the warmest thermal pixel there. The white ellipse is the
  fused person estimate, one sigma across; the dashed arc is the radar's range.
- **TRACK:** the dead-reckoned path, north up. The dashed circle is the drift the speed's own error adds up to.
  The track waits while nothing fixes the speed, and FUSED STATE says for how long ("blind").
- **EVIDENCE FOR A PERSON:** each sensor's vote in decibels, for or against. **MOTION STATE:** the four chances.
- **MOTION STATE OVER TIME**, then 18 graphs. Each "BY SOURCE" graph sets the fused value beside what each sensor
  says alone. The rest show the filters at work: their error, measured minus predicted, how much each reading
  counted, and whether the errors are as large as modelled (FILTER CONSISTENCY: 1 is as modelled).

Limits ⚠️:

- **Checked on the parked rover only (2026-12-28); nothing is checked while it drives.** Parked, it settles in
  about 2 s: state still, tilt within 0.2° of the accelerometer's, heading ±0.5°, the compass used every time. The
  thresholds for "still" and for a disturbed compass are set from the noise measured then (gyro 0.2 to 0.3 °/s,
  accelerometer 1.3 to 1.8 mg, compass 0.9 to 1.4 µT an axis, at ten samples a second). Every other noise figure
  and likelihood in `fusion.py` (driving, turning, handled, the speed, the person votes, the battery) is a first
  guess. The 21 drills use made-up readings whose truth is known.
- **A gyro zero taken while the rover was moved.** The board measures the gyro's zero in the first second after
  power-on (`QMI8658.cpp` `autoOffsets`). Switched on while being carried, the rover's x gyro read −33.8 °/s parked
  for that whole boot, and the board's own roll was 8° off. The fusion finds such an offset (up to 100 °/s) because
  "still" is judged by how steady the readings are, not how small; GYRO AT REST then says to restart the rover
  standing still, and BOARD TILT ↔ FUSED shows how far the board's own attitude is off. After a restart standing
  still the same day: gyro at rest +0.02, +0.28, +0.02 °/s, the board's tilt and the fused tilt 0.0° apart, and 8 of
  9 cross-checks agree (the ninth is the compass centre, below).
- **The compass centre.** The centre from 2026-12-18, (−4, −28) µT, no longer fits this build. Three spins on
  2026-12-28 (held on the gyro at 29 °/s) give (−11.7, −14.9) µT parked, with a level field of 20.2 µT (21.2 on the
  bench); that is what the settings hold now. The console fits a centre when the rover turns full circles and keeps
  it in its settings (`mag_centre`); the heading and the usual field then begin again. MAGNETIC FIELD warns when the level part of the
  field is more than 5 µT from the bench's: spin the rover once.
- **The motors move the compass.** In a spin their current shifts the reading by about 5 µT along the board's x
  axis, one way counter-clockwise and the other way clockwise (measured 2026-12-28: centres (−7.1, −14.1) and
  (−17.0, −14.9), parked (−11.7, −14.9)). So the console fits each direction's readings apart, and a full circle each
  way gives their midpoint (0.5 µT from the parked centre in that test). A spin one way only does not move a centre
  already kept, unless the new one is more than 8 µT away; with nothing kept it is used, and the status bar asks for
  a spin the other way. While the rover is not standing still the heading filter gives the compass a sixteenth of
  its usual weight. Straight driving is not measured ⚠️.
- **Clockwise was the rougher spin.** Same gains (the Deck's carpet set), same 29 °/s: counter-clockwise the rate
  varied by 5.6 °/s and power peaked at 0.31; clockwise by 10.2 °/s, with four break-loose power cuts, a peak of
  59 °/s and power at the 0.40 cap. The owner saw at least twice the wheel slip. Both circles still fitted to
  0.8 µT.
- **The z centre is not fitted.** The vertical part of the field reads 31 µT against 50 on the bench. A level spin
  cannot fit it. The heading is right while the rover is level and goes off as it tilts (about 1° for each degree
  of tilt ⚠️ worked out, not measured).
- The board is asked for the IMU about ten times a second, so these filters see a tenth of the samples the board's
  own filter does. They are for seeing what the sensors add up to, not for control.
- With no wheel encoders, speed is only known while the rover stands still or the ToF sees something to close on.
  The accelerometer alone carries it for under a second.
- The ToF's closing speed is a slope over the last second, so the track starts and stops about half a second late.
- Roll and pitch come from single-axis filters: good for a rover on a floor, rough when it is turned over in the hand.
- The state of charge uses a generic Li-ion curve, not this pack's. The pack's capacity is not known, so no run time
  is given.
- The person votes' weights are guesses until the trials in
  [human-sensing-trials.md](human-sensing-trials.md) give real hit and false-alarm rates.

## What it sends

Unasked, the console sends only these, one command at a time over one connection:

| Command | Every | For |
|---|---|---|
| `{"T":130}` | 0.25 s | volts, attitude, chip temperature, the P1 readings riding along |
| `{"T":126}` | 0.1 s | raw accelerometer, gyro, magnetometer |
| `{"T":160}`, `{"T":154}` | 1 s | board health; the emote engine |
| `{"T":405}`, `{"T":152}`, `{"T":161,"since":n}` | 2 s | Wi-Fi signal; the poller; new log lines |
| `{"T":156}`, `{"T":158}` | 5 s | chips switched on; the 30 s rings (summary only) |
| `{"T":158,"s":"tof"}`, `"imu"`, `"amg"` | when GRAB SPIN is pressed | the ToF, IMU and thermal rings whole, a page at a time (about 20 reads, 2 to 3 s; the other polls wait) |
| `{"T":155}`, `{"T":157}`, `{"T":159}` | 10 s | clock; build; speech |
| `{"T":163}`, `{"T":145,"q":1}`, `{"T":162}`, `{"T":139}` | 15 to 60 s | serial speed; quick I²C scan; crash list; wheel trim |

FIND, when SEARCH is pressed, sends `{"T":130}` to other addresses of the PC's network
([Finding the rover](#finding-the-rover)).

All of these are reads. The one write is **P1 READS**: `{"T":152,...}` sets the background read interval (ToF,
thermal, radar 200 ms, light 1000 ms) of each sensor it finds at 0. A sensor somebody else already switched on is
left as it is, and on exit the console switches off only the ones it switched on.

Rules built in (drilled in `console/test_console.py`):

- **Motion** (`T:1`, `T:11`, `T:13`, arm, gimbal, missions) is refused until ALLOW MOTION is ticked. A stop (all
  zeros) always goes through. If a wheel command was sent from here, the console sends a stop when it closes; the
  firmware's 3 s heartbeat stops the wheels anyway.
- **`T:136`** is refused outside 200 to 3000 ms. Zero or less would switch the firmware's motion failsafe off.
- **Commands with side effects** ask first: restart (`T:600`), erase settings (`T:604`), Wi-Fi changes (`T:401` to
  `T:408`), `T:146`, a crash test, clearing the log or crash records, a serial speed change, radar mode or save,
  clock settings, wheel trim, file and mission edits.
- **Passwords are never kept.** The `T:405` reply carries both Wi-Fi passwords in plain text; the console keeps only
  the address, signal, MAC, mode and network names from it. In TRAFFIC, snapshots and frames every `password`, `key`
  and `nonce` value shows as `***`, also in a command you type.
- **No link**: only `{"T":130}` is tried until the rover answers. A poll the firmware does not answer three times
  running (stock firmware, an older build) is asked eight times less often.

### With Rover Deck at the same time

The board's HTTP server takes one connection at a time
([communication](../subsystems/communication/README.md)), so the console's polls and the Deck's motion commands
share it. Use POLL SLOW or PAUSE while driving from the Deck. How much the console at NORMAL slows the Deck's link is
not measured ⚠️.

## Inside the app

| File | Job |
|---|---|
| `feed.py` | the one thread that talks to the rover: polls most overdue first, typed commands ahead of polls, `classify()` and `redact()`, emote history |
| `history.py` | every channel twice: samples for 130 s, one-second averages for an hour; CSV export |
| `fusion.py` | the sensor fusion: attitude, motion state, speed and track, person, battery, cross-checks. No Qt, no numpy |
| `checks.py` | the HEALTH and SENSOR CHECK rows |
| `plots.py` | the strip chart and the list of all 52 charts (34, and 18 for the fusion) |
| `widgets.py`, `theme.py` | hand-painted widgets (tiles, horizon, compass, pictures, plan, heat × range fan, track, eyes, timelines, bars) and colours |
| `eyes.py` | plays emotes through `firmware/eyes_sim` |
| `pc_wifi.py` | this PC's Wi-Fi signal (`netsh` on Windows, `/proc/net/wireless` on Linux) |
| `page_*.py` | one file per page (`page_cloud.py`: the CLOUD page; the geometry is `core/wave_rover/tof_cloud.py`) |
| `find_rover.py`, `find_dialog.py` | finding the rover on the network: neighbour table, then a sweep (no Qt); the FIND dialog |
| `fake_rover.py` | the pretend rover: Rover Deck's demo transport plus made-up replies to the diagnostics commands. Every 48 s it turns right and back, drives 0.9 m and back, and is picked up; its IMU, compass, ToF room, board attitude and battery current all follow that one motion (gyro bias, a piece of steel by the compass for 3 s, a pack resistance of 0.18 Ω), so the fusion has something true to find |
| `test_console.py`, `test_fusion.py`, `test_find.py` | the drills: what may be sent and kept; the fusion on made-up readings with known truth; the search on a made-up network |

The console's folder has its own `theme.py` and `widgets.py`, as `deck/` does; `console/_paths.py` puts the
console's first on the import path.

Run the drills:

```powershell
console\.venv\Scripts\python.exe console\test_console.py
```

```powershell
console\.venv\Scripts\python.exe console\test_fusion.py
```

```powershell
console\.venv\Scripts\python.exe console\test_find.py
```

Look at a change without a rover:

```powershell
console\.venv\Scripts\python.exe console\rover_console.py --demo --shot out\console\shots
```

## Not yet verified ⚠️

- Anything while the rover drives: the fusion's driving, turning and speed estimates, and how much the console's
  polling slows Rover Deck's link.
- The sensor fusion beyond a parked rover: see the limits under [Fusion](#fusion-what-the-sensors-add-up-to).
- FIND by the sweep alone and by the remembered MAC: see [Finding the rover](#finding-the-rover).
- The LOG, EMOTES and CONSOLE pages were drawn against the real rover but not worked by hand; no command was typed.
- The CLOUD page's GRAB SPIN straight after a real spin (a real spin was shown from its saved recording only). Its mouse turning and LOAD were not
  worked by hand.
- `--serial`: written against `SerialTransport`, never run.
- Linux and macOS: only Windows 11 was run. `pc_wifi.py` reads nothing on macOS.
- Which eye is left and which is right in the eye pictures (as in the eyes simulator).
- The horizon's roll direction by tipping the rover by hand (as on Rover Deck).
- The numbers the pretend rover shows are made up. Nothing in a `--demo` screenshot is a measurement.
