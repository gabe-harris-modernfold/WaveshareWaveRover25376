# Rover Deck: the Steam Deck app

Full-screen controller app for the WAVE ROVER. Spec: [deck-app-spec.md](../project/deck-app-spec.md). Code:
[`deck/rover_deck.py`](../../deck/rover_deck.py) and the modules beside it ([how it is put together](#inside-the-app)).
It reuses `core/wave_rover` and the mapping in `local/gamepad_map.py`.

**Status (2026-12-18):** installed and running on a real Steam Deck (SteamOS, Python 3.14, Desktop Mode) with the Deck's
own controls. All 47 safety drills and mapping tests pass on the Deck and on Windows. **Connected to the real rover over
home Wi-Fi**: LINK OK, with live battery voltage, roll, pitch and chip temperature (USB power only: NO BATTERY, 0.6 V; 12.6 V charger, no cells: 12.38 V, NO CELLS with the Power setting). `T:130` over HTTP answered in about 20 ms from the Deck. **Driven wheels up on the 12.6 V charger with no cells (2026-12-18):** RB plus the left stick drove forward and back, the right stick turned, and B stopped the wheels until RB was released and pressed again. **Driven on the floor on the charger alone (2026-12-18,
user report):** hard floor and thin carpet, including hard spins, with only the power cord connected. `v` was not
logged during those runs, so short dips are not ruled out ⚠️.

## Put the rover on your home Wi-Fi

The rover starts as its own access point (UGV, 192.168.4.1). For the Deck to reach it on your home network, join it once
over USB from a PC, then put the address it prints into Rover Deck's Settings:

```bash
python firmware/tools/wifi_join.py --port COM3        # /dev/ttyUSB0 on Linux
```

It asks for the network name (2.4 GHz only) and password; the password is not shown or saved on the PC. The rover keeps
its own access point too (mode 3, AP+STA), saves both to flash and rejoins on every boot. The address is also on the OLED
as `ST:<ip>` for the first minute after boot (then the screen goes dark). Give the rover a fixed address (DHCP reservation) in your router so Settings stays right. If the join
fails, the rover falls back to its own access point after 15 s and USB still works; run the script again. It uses one
`T:407` rather than `T:403` + `T:401` because of firmware defect F23 ([firmware](../subsystems/firmware/README.md)).

## What the Deck test found

Found and fixed on 2026-12-18:

- **Button mapping was wrong on the Deck.** SDL opens the Deck's controls as "Steam Deck" through its own HIDAPI driver,
  not as an Xbox 360 pad. It numbers them differently: R1 is button 10 (button 5 is the **Steam** button), View is 4,
  Menu is 6, the right stick's X axis is 2, and the D-pad is buttons 11–14 with no hat. The app now reads the names from
  SDL's game-controller database (`layout_from_sdl` in `local/gamepad_map.py`) and only falls back to the fixed tables
  for a pad SDL doesn't know. Confirmed by pressing every button on the Deck and logging what SDL reported. The pad name on
  the main screen says "(SDL mapping)" when this works.
- **pygame would not install.** SteamOS has no compiler and plain pygame has no wheel for Python 3.14, so the requirements
  now use **pygame-ce** (same `import pygame`) and add **pyserial** for the USB link. **numpy** was added later for the
  engine sound (2026-12-18); without it the app runs silent.
- **USB serial** can now be chosen in Settings (Connection row), and saving Settings keeps it. Before, saving always
  switched back to Wi-Fi.
- **NO LINK over USB:** a serial write succeeds even with the rover off, so over USB the link now counts only replies
  to the 1 s `T:130` poll. No reply for 3 s shows NO LINK ("no reply from rover"), and the heartbeat is set again when
  replies return.
- **The USB port list offered the wrong ports.** On the Deck, the built-in controller is itself a USB serial device
  (`/dev/ttyACM0`, Valve 28de:1205), and there are 31 motherboard `/dev/ttyS*` ports. Sending rover commands to either
  is wrong, so the list now shows only USB adapters and skips Valve's devices.
- **The 11.6 V in demo mode** is the fake rover's fixed value. The real rover reads about 0.6 V on USB power alone, so below 6 V the panel now says **NO BATTERY**, "Board on
  USB power", "Likely dev mode: motors off" instead of a red LOW BATTERY. Preview: `--scenario usbpower`.
- **The 12.6 V charger with no cells** reads a steady 12.38 V, which looks like a healthy pack (bench, 2026-12-18). The
  charger jack and the cells feed the same rail ahead of the board's INA219 (0x42), and the UPS board's own monitor
  (0x41), which could see pack current, is not wired to the ESP32. So the app cannot tell them apart: set
  **Settings → Power → Charger, no cells**, and the panel shows **NO CELLS**, "from the charger jack", "Drives on the cord
  alone". The setting is saved as `"power": "adapter"` in `deck.json`; set it back to Cells when cells go in.
  Preview: `--scenario adapter`.

## Install (on the Deck, Desktop Mode)

1. Get the repo onto the Deck (`git clone` or copy the folder), open Konsole in it.
2. Run the installer:

```bash
bash deck/install.sh
```

3. In Steam (Desktop Mode): Games, **Add a Non-Steam Game to My Library**, tick **Rover Deck**, Add.
4. Right-click it in the library, Properties, Controller: pick the **Gamepad** layout.
5. Switch to Gaming Mode. It is in your library under Non-Steam. Artwork can be added by hand or from SteamGridDB.

To update, `git pull` and run the installer again, or push the update from the PC (next section).

The installer also writes `~/.local/share/applications/rover-deck.desktop`. For an icon on the Desktop Mode desktop, copy
it to `~/Desktop/` and make it executable (`chmod +x`); the first launch asks whether to run it.

## Update from the PC (`deck/deploy.py`)

One command on the PC updates the Deck:

```bash
python deck/deploy.py                  # committed files (HEAD)
python deck/deploy.py --working-tree   # also uncommitted edits to tracked files
python deck/deploy.py --shot scope.png # and bring back the Deck's own frame of the SCOPE page
```

It sends the files the app needs (`deck/`, `core/wave_rover`, `local/{_common,compass,gamepad_map}.py`,
`local/requirements-gamepad.txt`) over SSH into the folder the Deck's launchers already run, reruns `install.sh`,
points the Desktop launcher at that folder, compiles everything and renders one headless SCOPE frame from the demo rover
(with a throwaway `HOME`, so `deck.json` is untouched). The Deck folder gets a `.deployed` file holding the commit. If
Rover Deck is open, it says so: close it and start it again. Host defaults to `steamdeck` (`--host` or
`ROVER_DECK_HOST` to change it). About 17 s on home Wi-Fi.

Why it works this way: it only connects **outward** from the PC, so a PC whose firewall blocks incoming connections
(a Public Wi-Fi profile without admin rights) is fine, and the Deck needs **no sudo** password.

### One-time setup on the Deck: key-only SSH on port 2222

`deck/setup_ssh.sh` runs the stock OpenSSH server as the `deck` user on port 2222 (ports below 1024 need root), as a
systemd **user** service, so it comes back at every boot. Passwords are off; only the PC's key gets in.

1. On the PC: `python deck/deploy.py --make-bootstrap setup.sh` writes `setup.sh` with this PC's public key inside.
2. Get `setup.sh` onto the Deck. With no SSH yet, either a USB stick, or **LocalSend** (install it from Discover in
   Desktop Mode, no sudo needed, and send the file to the Deck by its IP address; accept it on the Deck). It lands in
   `~/Downloads`.
3. On the Deck, in Konsole: `bash ~/Downloads/setup.sh`. It ends with `SSH on port 2222: active`.

Verified on a Steam Deck on 2026-12-20. Undo with `systemctl --user disable --now sshd-user.service`. The server has no
SFTP, so plain `scp` fails; `deploy.py` streams through `ssh` instead.

## Diagnostics and logs

**Session logs (always on).** Every run of Rover Deck writes
`~/.local/state/rover-deck/logs/rover-deck-<date>-<time>.log` (the newest 20 are kept; `deck/session_log.py`). It holds
what was installed and found at start (the deployed commit, Python, pygame, SDL, settings, controllers, serial ports),
everything the app prints, any crash with its traceback (Python and native), each change of link, page, status, stop,
controller or focus as it happens, and every 5 s the frame rate, battery volts, drive and wheel commands, plus the
link's numbers: the round trip (`rtt`, eased, and `peak`, the longest since the last line, ms), commands `sent`,
`failed` and transports `reopened` since the app started, and the Wi-Fi signal at both ends (`sig_deck` with its band,
`sig_rover`, dBm). So a run that felt laggy can be read back afterwards. Headless `--shot` renders and the tests write
none.

**One copy at a time.** Rover Deck holds a lock (`$XDG_RUNTIME_DIR/rover-deck.lock`) while it runs, and a second copy
started meanwhile prints "Rover Deck is already running" and closes at once, before it opens a window or touches the
rover. A diagnostics report on 2026-12-20 found two copies started in the same second from the desktop icon (a launcher
clicked twice): both held a link to the rover, and the hidden, paused one re-sends a stop after any Wi-Fi blip, which
would cut into the other's driving. `--demo` and `--shot` runs are not limited.

**Rover Deck Diagnostics icon.** `install.sh` puts it on the Desktop Mode desktop and in the app menu
(`deck/diagnose.sh`, opens in Konsole). It:

1. restarts the PC's SSH (port 2222) if it is down, so the PC can always get in;
2. writes `~/rover-deck-diag/report-<time>.txt` (`latest.txt` is the newest; 20 kept): SteamOS version, the install
   and its launchers, whether the app is running, SSH, Wi-Fi and addresses, the rover's ping and its reply to the
   feedback request `{"T":130}` (the only thing it sends), USB serial ports, the controllers pygame sees, `deck.json`,
   the crash and error lines of the last three session logs plus the end of the newest, and recent system errors;
3. prints a short summary and waits for Enter.

It never needs sudo. From the PC, `python deck/deploy.py --diag` runs the same report over SSH and prints it, so the
Deck does not even need to be touched.

## Use

There is one way to drive (until 2026-12-18 there were two, a two-stick RB mode and a one-hand mode, chosen in
Settings; they behaved slightly differently, so they were merged). A trigger is the throttle and the deadman, and a stick
only points the way:

| Input | Action |
|---|---|
| Squeeze **LT** or **RT** (L2 / R2) | Go. Harder is faster: the first touch asks for just enough to turn the wheels (0.08 m/s, or a 1.3 rad/s spin), rising to the maximum fully squeezed. The throttle is curved: half the pull gives a quarter of the way from start to top speed, so the slow end has fine control (2026-12-18). Top speed is reached at 85 % of the pull; the last 15 % is the overdrive zone |
| **Overdrive**: drive straight forward for 4 s, then ease off and push the trigger right to the end | Up to twice the top speed (0.60 m/s at the default 0.30). The dash turns orange and says OVERDRIVE. Steering, backing, letting go or B drops it at once |
| Left stick | Point the way: up forward, down back, left/right spin on the spot, diagonals curve. How far you push doesn't matter. Within 25° of straight it is exactly straight (or exactly a spin); in between it eases smoothly from a gentle curve into a spin |
| Right stick (optional) | Steer. Pushed more than 30 % sideways, it takes over the turn and the left stick only gives forward or back, so you can drive two-handed: left thumb forward, right thumb steers, finger on a trigger |
| Let go of the trigger | Glides to a stop in about 0.3 s |
| **B** | STOP at once, no glide. Let go of the trigger, then squeeze again to drive |
| **X** | Lights |
| Hold **A** on the SCOPE page | Scan spin: one slow turn on the spot while the ToF maps the openings round the rover. It turns only while A is held (see the SCOPE page below) |
| **Y** | Steps through the pages: dash, **DATA** (graphs), **SCOPE** (the rover's perception: radar, ToF, thermal, light, compass), **RECORDINGS** (record, keep and play back the thermal and ToF pictures on the Deck), dash. The header button does the same and says where the next press goes. The OLED message Y used to send is gone |
| **RB** | A recording on and off, on every driving page (see the RECORDINGS page below). It only writes to the Deck |
| **D-pad** up / down | Engine sound volume: OFF, LOW, MED, LOUD (saved). A tap on the D-pad row steps it round. On the RECORDINGS page the D-pad works the list and the playback instead |
| **D-pad** left / right | The rover's face on the JD eyes: **AUTO** (the rover picks its own emote, the default), then each of the 22 emotes held by hand (CALM … SPARKLE), round and round. A tap on the row steps to the next. Not saved: the Deck starts on AUTO and sends its choice whenever the link comes up. Needs the project firmware with `T:154` ([emote engine](../subsystems/payloads/jd-rgb-eyes.md#emote-engine-animated-emotes-2026-12-20)) |
| **View** (Back) | Settings: rover address, maximum speed and turn rate, floor (Auto, Carpet or Laminate: picks the tuned spin), connection (Wi-Fi or a USB serial port), power (cells or charger only). D-pad to edit, A saves, B cancels |
| Hold **Menu** (Start) 1 s | Quit |

**Spins need far more power than driving straight.** Spinning in place drags all four tyres sideways. At the old 2.5 rad/s
(0.156 m/s per wheel, about 18 % PWM, the same as driving straight at 0.15 m/s) the wheels turned in the air but the
rover would not spin on the floor, and 6.0 rad/s (about 44 %) was still weak on thin carpet (2026-12-18). The defaults
were doubled to 0.30 m/s (about 35 %) and 12.0 rad/s (about 88 %); 12.0 spun too hard, so the spin default is 9.0 rad/s (about 66 %). A gyro sweep on rug carpet then showed why the
first part of the trigger did nothing in a spin: the rover does not turn at all below about 45 % power, then breaks loose
([drivetrain](../subsystems/drivetrain/README.md)). The first touch of the trigger now asks for 6.0 rad/s (44 %), just
at breakaway, so the whole trigger range spins, from slow (about 10 °/s) to about 70 °/s at 9.0 rad/s. That still lurched: once
loose, carpet tyres whip round and grab again (stick-slip). **Spins on the spot are now held on the gyro:** the trigger asks
for a turn rate, 15 °/s at first touch up to the max turn rate × 7.8 (9.0 rad/s → 70 °/s, the rate that felt right), and
about 20 times a second the app reads `gz` (`T:126`) and sets the power: the measured carpet curve as a starting
point plus a PI correction, at most 80 %. The asked-for rate eases in and out at 250 °/s², so letting go stops in
about 0.3 s; B stops at once. Curves and straight driving stay open loop. The gains were then **evolved on the real rug carpet**
by `deck/spin_tune.py` (2026-12-18): the rover spun left and right in turn at 20 and 55 °/s while the gyro scored
each spin (tracking error, jitter, stalls, start-up overshoot), and an evolution strategy kept and mutated the best.
Over 85 spins the score fell from 0.91 (hand-set) to 0.43, and the old whip to about 3× the asked-for rate at the
start of a slow spin is gone. The magnetometer agreed with the gyro on how far each spin turned to within about 7 %.
A second carpet round (4 spins per controller) showed the scores
were noisy (one controller 0.14 to 2.7) and that every controller still whipped now and then at the start of a slow
spin: the integral winds up while the tyres are stuck. The controller now cuts that stored power the moment the gyro
sees the rover move. Clockwise spins were rougher on carpet (236 spins: stalled 17 % of the time at 20 °/s, against 3 %
counter-clockwise), so clockwise gets its own extra power. **Bare laminate** was then tuned the same way (144 spins):
mean 0.55 against 1.21 for the carpet set, worst start-up whip 1.6× instead of 3–4×; laminate wants about half the
power, a hard cut at break-loose, the slowest ease-in, and no clockwise extra. **Settings → Floor** (Carpet or Laminate)
picks the set; its default, **Auto**, picks it from the spins themselves: once a spin has settled, the power it needs
to keep going (with the part that buys the measured rate taken out) is about 0.27 on carpet and 0.14 on laminate, and
never overlapped across all tuning spins (carpet 10th percentile 0.226, laminate 90th 0.17; split at 0.20). Two of the
last three spins agreeing switch the gains; the dash shows the floor in use. The dash's turn line now shows the
**measured** turn rate from the gyro (read 5 times a second when idle). The dash keeps text short and large
(about the size of the BOOST label, 2026-12-18), so the asked-for rate is no longer shown beside it; the DATA page has the
detail. Curves can be trimmed on the gyro too (`CURVE_K` in `local/gamepad_map.py`), but stay
open loop until each floor's curve turn rate is measured ⚠️. The carpet set's break-loose cut and clockwise extra are not yet tried on real carpet ⚠️. Re-run it on a new floor with `python deck/spin_tune.py --host <rover> --start <best.json>`
(it runs the motors; lift the rover or pull the cord to stop it). Settings → Max turn goes up to 13.5 rad/s (full
power) in 0.5 steps, so tune it on your floor. On the 12.6 V charger with no cells it drove and spun on the floor
with only the cord connected (user report, 2026-12-18); the rail was not logged during the spins ⚠️.

**Smoothing (2026-12-18).** On the floor the rover felt like a few fixed speeds and powers, one per manoeuvre. Two changes
make it glide instead. The stick blends continuously from straight to a spin (it used to jump into a curve at the 25° edge),
and each wheel's speed changes by at most 1.5 m/s² (0 to 0.30 m/s in 0.2 s; straight into a 9 rad/s spin in about
0.4 s). Letting go or centring the stick glides to a stop over 0.3 s. B, NO LINK, the controller leaving and the app
losing focus still stop at once. The rates are first guesses, tuned by feel on the floor ⚠️.

Sticks centred also stops, and the screen says POINT A STICK. If a trigger is already squeezed when the app starts or
settings are saved, the screen says LET GO FIRST and nothing moves until it has been released once. LB does nothing
while driving and RB starts and stops a recording (in Settings they step the address by 10). On the Deck, Start is the **Menu** button (three lines). The
**…** button and the Steam button are not used.

The screen's two dials show the stick that points (POINT, which is the right stick's turn when that has taken over) and
the right stick (STEER). The readout under them is the commanded speed and turn rate, and the throttle in per cent.

**Touch.** The screen also answers taps, and a tap can never make the rover move (driving stays on the triggers), with
one exception: a tap on the SCOPE page's **CONTACT** card switches the [tracking spin](#tracking-spin) on:

| Tap | Does |
|---|---|
| **B / STOP**, **X / Lights**, **Y / Data page**, the header's **DATA** / **SCOPE** / **REC** / **DASH** button, **View / Settings** rows (marked ▸) | The same as the button |
| A settings field | Selects it. Its left end (−, ‹) steps down, its right end (+, ›) steps up; the middle of Connection or Power steps to the next choice |
| **SAVE** / **CANCEL** in Settings | Save and reconnect / cancel |
| The black button on the first-run warning | Clears it |
| The **ToF DEPTH** card on the SCOPE page | Opens it out over the page, and closes it |
| The **CONTACT** card on the SCOPE page | The tracking spin on and off. On, the rover moves by itself in a burst every 30 s |

The drill `test_taps_never_drive_and_reach_the_right_buttons` taps every 20 px of the main screen and checks nothing
moves. On the Deck, SDL sends each touch both as a finger event and as a copy marked as a mouse touch; the app acts on
the finger event and ignores the copy, so one tap is one press. Tried by hand on the Deck's screen (2026-12-18): one tap on X toggled the lights once.

**Look (2026-12-18):** an "under construction" job site in yellow and black, a nod to the bumblebee-striped muscle cars
of the late 60s: a yellow header titled **SUPER BEE** (the rover's nickname; the app is still Rover Deck) with a twin black band, caution-tape trim, yellow-framed panels with chrome bolts and a
caution cap on each title bar, and a small cartoon bee. Second pass, borrowed from an image-generator mock-up: condensed
bold type (DejaVu Sans Condensed Bold on SteamOS, Bahnschrift on Windows, pygame's own font if neither is there), the
stick gauges in chrome bezels like old dash dials, a segmented battery gauge, a big speed readout with speed and turn
meters either side, chunky keys, and an **attitude indicator** for roll and pitch (±30° scales). The mock-up's GO and
arrow buttons were left out on purpose (a tap must never drive), and so was its % capacity, which the rover cannot
measure. Green still means go or OK and red still means stop or fault. The colours are named in
`deck/theme.py` (`YEL`, `BLK`, …).

The attitude indicator assumes the firmware's `r` is positive with the left side down and `p` positive nose up, the
opposite of REP-103 (six-face check, 2026-12-18), so it tilts like an aircraft's: drop the rover's left side and the
horizon's right end goes down. Not yet checked by tipping the rover by hand ⚠️.

**Trigger curve (2026-12-18).** With the speed rising in a straight line, the trigger felt "too tight": the band of
useful speeds was too narrow. A log of the Deck's trigger (50 readings a second while squeezing slowly) showed the
reading itself is fine: it rises evenly over the whole travel (0.1 → 0.5 → 0.9 in 1.8 s) and does not jump to full
early. The travel is only a few millimetres, though, so each millimetre was a big step in speed. The throttle is now
squared (`TRIGGER_EXPO` in `local/gamepad_map.py`): half the pull asks for a quarter of the way from the first-touch
speed to the top, and the fast end comes in the last part of the pull. Spins use the same curve for their turn rate.
The dash's "Throttle %" shows the curved value.

**Overdrive (2026-12-18, the user's idea).** The last 15 % of the trigger's travel is a special zone. Normally it
just holds the top speed (so top speed now comes at 85 % of the pull). After 4 s of driving straight forward (the stick
within its 25° snap to straight, no right-stick steering), the zone becomes overdrive: the dash says "Overdrive ready",
and pushing the trigger into the zone eases the rover up to twice the top speed at the end of the pull (0.60 m/s at
the default 0.30, about 70 % PWM; never past full PWM, 0.85 m/s). Overdrive comes in at 0.75 m/s² (0.30 → 0.60 m/s in
0.4 s), half the normal rate, so it is a push rather than a jolt. Slowing down out of it uses the normal 1.5 m/s². If
the trigger is already in the zone when it arms, nothing happens until you ease out and push in again, so it never
kicks in by itself. Steering off straight, backing, letting go, B, losing the link or pausing drops it at once and
disarms it; it needs another 4 s straight. Constants `OD_*` in `local/gamepad_map.py`. On the charger cord, mind the
cord at that speed. Not yet driven on the floor ⚠️.

**Left panel: power, attitude, heading (2026-12-18).** Top to bottom:
- **Volts** and the 3S bar (or NO CELLS / NO BATTERY), as before.
- A **voltage graph**, one reading a second from `T:1001`, newest at the right. It zooms itself (`vgraph_view`):
  time covers the readings so far (at least 10 s, at most 3 minutes, labelled), and volts cover the lowest to highest
  reading with a fifth spare each side, down to 0.05 V tall. So on the charger cord (12.35–12.40 V) the small dips
  show, and on cells the whole sag and drain fit. The view eases to a new range over a few frames but widens at once,
  so the line is never cut off. Labels go to 0.01 V when the range is under 1 V. A dashed red line marks the
  low-battery level when it is in range.
- The **attitude indicator**, then roll, pitch and board temperature.
- A **compass**: a heading tape with N, E, S, W under a fixed pointer, and `HDG nnn° magnetic` below it. The
  firmware's own yaw is unusable, so the heading is worked out on the Deck (`local/compass.py`) from the raw
  magnetometer `mx`/`my` in each `T:1002` (the same readings the turn-rate display already polls, 5 a second, 25 a
  second in a gyro-held spin). The magnetometer shares the accelerometer's axes (x backwards, y right), so the nose's
  heading is atan2(−my, −mx) after the hard-iron centre is taken off. The centre starts at (−4, −28) µT, fitted from
  the 2026-12-18 floor spins (all five runs within about 2 µT, `data/chassis-baseline-2026-12-18`). The magnetometer
  reads whole µT only (about 3° a step), so the gyro carries the heading between readings and each reading pulls it
  10 % of the way back. Whenever the last readings cover most of a circle (any spin of a full turn), the centre is
  fitted again and saved as `mag_centre` in `deck.json`; until then the dash says "spin once to calibrate". Checked
  on the logged floor spins: the magnetometer heading turned opposite to `gz` in all 139 spins over 60°, at 0.98 of
  the gyro's rate. Magnetic north, not true north; indoors, steel and wiring bend it, and the absolute heading has not
  been checked against a real compass ⚠️.

**DATA page (2026-12-18, the user's request).** Y, or the **DATA** button in the header above the CONTROLS panel,
swaps the three panels for a page of graphs; the button then says **SCOPE** (the next page, below), and two more
presses of Y or the button go back to the dash. Driving carries
on underneath (the status and speed stay in the page's title bar, B still stops); taps on the page reach nothing but
that button. One card per group (ten, in two rows of five since 2026-12-22), each with the latest readings in the
line colours, **the last 2 s above and the last
10 minutes below**: volts; roll and pitch; heading (the Deck's compass and the firmware's own yaw); ESP32 chip
temperature; gyro x, y, z (°/s); accelerometer x, y, z (mg); magnetometer x, y, z (µT); the wheel power the Deck
sent, L and R (% of full PWM), so the readings can be read against what was asked; **WI-FI SIGNAL**; and **ROUND
TRIP**. Axes are x red, y green, z blue;
the channels of a card share one scale that fits the readings in view (at least 0.05 V, 2°, 10°, 0.5 °C, 5 °/s,
20 mg, 5 µT, 5 %, 10 dB, 40 ms tall). The 2 s graphs are the raw samples: while the page is up the Deck reads `T:126` every 0.08 s
(otherwise 0.2 s) and `T:130` every 0.5 s (otherwise 1 s). The 10 min graphs are one-second averages (compass-like
channels averaged round the circle); a pause in readings of more than 3 s breaks the line. The history is kept from
the app's start whichever page is shown (`deck/sensor_log.py`). Not yet looked at with the real rover ⚠️: how close
to 12 readings a second HTTP gets with the page up (the ROUND TRIP card now shows it: one command per round trip),
and whether the faster polling makes driving any less smooth. It should not: since 2026-12-22 the link sends motion
ahead of every poll ([inside the app](#the-link-one-writer-motion-first)).

- **WI-FI SIGNAL** (dBm, nearer 0 is stronger): two lines, one for each radio hop, because either can be the weak
  one. **deck** (yellow) is the Deck's own link to the router, read every 2 s from `/proc/net/wireless`, with the
  band from `iw` (`deck/wifi_signal.py`; nothing is sent anywhere). **rover** (cyan) is the rover's link to the
  router (or to the Deck, when the Deck has joined the rover's own access point), asked for every 2 s with
  `{"T":405}`. These arrive slowly, so the upper graph of this card covers **60 s** of one-second averages, not 2 s,
  and a reading counts as current for 8 s. On a USB link the rover line stays empty. The rover reports 0 when it has
  not joined a network (Arduino core behaviour, not tried ⚠️); the app shows that as no reading.
- **ROUND TRIP** (ms): how long each command took from sending to the rover's reply, every command the link sends.
  The scale starts at zero. A stall shows as a spike; no line at all means nothing got through. Over USB it is the
  time from the feedback request to its reply.
- **In the header**, under LINK OK: signal bars and the weaker of the two hops by name, for example `DECK -71 dBm`.
  Four bars from −55 dBm, three from −64, two from −72, one from −80; below −75 dBm the text turns amber. That hop
  is the one that will fail first as the rover drives away. Nothing is shown on a USB link or before the first
  reading.
- First readings (2026-12-22, rover and Deck both indoors on the home network, the rover in its usual room): Deck
  −71 dBm on 6 GHz (6615 MHz, `iw dev wlan0 link` over SSH), rover −47 and −51 dBm on 2.4 GHz (`T:405` from the PC).
  So in that spot the **Deck's** hop was the weak one, not the rover's. One reading each, not a survey ⚠️.

**RECORDINGS page: the Deck's own recordings (2026-12-23, the user's request).** The third press of Y (or of the
header button, which says **REC** on the SCOPE page and **DASH** here). The Deck records what the rover's sensors
show, keeps the recordings itself and plays them back: the thermal picture beside the ToF depth picture, drawn as on
the SCOPE page's cards, with the speed asked for, the gyro's turn rate, the heading and the battery under them.
Nothing is stored on the rover and nothing is sent anywhere: a recording is a file in
`~/.local/share/rover-deck/recordings/` on the Deck until it is deleted on this page. Driving carries on underneath
as on the DATA and SCOPE pages, and nothing on the page can move the rover.

| Do | With |
|---|---|
| Start and stop a recording | **RB** on any driving page, or a tap on **RECORD** / **STOP** here. A red lamp with the time shows on the header's black stripe on every page while it runs. It stops by itself after 10 minutes, and when the Deck's disk has under 200 MB left |
| Pick LIVE VIEW or a recording | D-pad up and down, or a tap on its row. LIVE VIEW is what the sensors show now; the recordings are newest first, each with its start time and length |
| Play and pause | **A**, or a tap on **PLAY** / **PAUSE**. From the end, A plays it again from the start |
| Move in it | D-pad left and right: 5 s back and on. A tap on the timeline jumps there |
| Delete | A tap on **DELETE**, then a second tap within 3 s while it says TAP AGAIN. For good: there is no bin. The recording being made cannot be deleted |

- **What is in a recording:** every thermal, ToF, light and radar reading the Deck received, as the rover sent it,
  with its arrival time, and ten times a second the speed and turn asked for, the gyro's `gz`, the compass heading
  and the battery voltage. About 4 kB a second, 15 MB an hour. The file is JSON lines (`deck/recorder.py` describes
  them); a recording cut short by a flat battery still lists and plays.
- **It records what the Deck receives,** about 5 readings a second per sensor over Wi-Fi, fewer when the link is
  slow, and nothing while there is NO LINK (the pictures say NO DATA there on playback). It does not read the
  board's own 30 s history (`T:158`); `local/ir_tof_video.py` on the PC does that.
- **While a recording runs the P1 sensors stay on** on every page (`T:152`, as for SCOPE), and the Deck polls as
  fast as on the SCOPE page, so the DATA page's graphs get slightly fewer gyro readings. On this page the sensors
  are on for LIVE VIEW whether or not anything is being recorded.
- **On this page the D-pad works the list,** not the engine volume and the face.
- **The range in the ToF card's corner** is the nearest thing in the way taken from the middle reading of three
  frames in a row, so one stray reading does not move it (two were seen in a 57 s drive on 2026-12-22, and the
  rover's own body spilling into the zone beside it four times). The picture itself shows every reading as it came.
- **The disk is worked by a thread of its own** (`recorder.Store`): writing, listing, reading back and deleting
  never hold up a frame, so a slow card cannot delay a stop.
- Drilled against the demo rover only (`deck/test_rec.py`, 12 drills) and looked at in `deck/preview.py --page rec`
  and `--page recording`. **Not yet run on the Deck or against the rover ⚠️**: how many readings a second it gets
  there, and what the page costs in frame rate, are not measured.

**SCOPE page: the rover's perception (2026-12-20, the user's request).** The second press of Y (or of the header
button, which says **SCOPE** on the DATA page and **REC** here) shows what the P1 sensors see, on one screen titled
PERCEPTION. Driving carries on underneath exactly as on the DATA page (status and speed in the title bar, B stops,
taps reach nothing but the header). Temperatures on this page are in °F.

| Part | Shows | From |
|---|---|---|
| **Plan** (centre) | What is ahead, from above and to scale. The rover is at the bottom with its nose up, drawn to the same scale (0.17 m over the tyres), so a gap can be judged against it. Green is open space out to the nearest thing in the way in each of the ToF's 8 columns, which is a thick yellow bar; behind a bar the plan stays dark, because that is not known. A line crosses every 0.5 m. The two white lines are the path the rover sweeps if it drives straight on (0.23 m: the rover and 30 mm each side); the red bar across them is where that path ends, with the distance beside it. A red patch is a drop, dashes are something overhead. It shows 4 m ahead, and 2 m once a wall is inside 1.5 m (back to 4 m past 1.8 m). A heading tape runs above it and `HDG 042° NE` is in its corner | SEN0628, `tof` in `T:1001`; compass: `local/compass.py` from `T:1002` |
| Radar arc | The target's range as an arc across the whole 100° beam, because the radar gives no bearing (`RADAR 5.2 m` at the top when it is past the view). In presence mode the beam's edges glow orange while someone is in it | SEN0610 C4001, `rad` |
| Hot-spot line | A dashed orange line at the bearing of the warmest blob in the thermal frame, with its temperature. It glides with the thermal card (below) | AMG8833, `amg` |
| Contact mark | Where the tracked person's range and bearing meet: a dot with the range beside it (`~` when the range is only from the warm blob's width), brackets round it when two sensors agree, steady green brackets and **LOCK** when all three do. The radar arc is its range smoothed over 1 s; the dashed line is the warm blob the tracker picked, which is not always the warmest spot. Past the view the mark is held at the top edge | `deck/person_track.py` `Tracker` |
| **THERMAL** (top left) | The 8×8 frame as a smooth picture in an iron palette (at least 4 °C across, so an empty room stays dark), a crosshair on the warmest spot, coldest and warmest pixel in the title. The picture flows at 60 fps between readings rather than jumping each time one arrives (below) | `amg`, `deck/heat_flow.py` |
| **ToF DEPTH** (bottom left) | The ToF's 8×8 frame as a smooth picture of distance, like the thermal card above it but in greys: **white is nearest, black is furthest**, and black too where a zone read nothing or read the rover's own nose. The scale is fixed, so a thing coming nearer gets brighter: white at the lens, mid grey at 1 m, black at 4 m, the sensor's reach (the greys follow the square root of the distance, so most of them go to the near distances). Row 0 looks up and the bottom rows look at the floor, which shows as a band that brightens toward the bottom. A crosshair marks the nearest thing in the way with its distance; the floor is not marked. Returns from the rover itself (nearer than `tof_self_m`, and close ones right beside them) are drawn black, as the other views leave them out: on the two frames recorded off the rover they would be a white band along the bottom ⚠️. The title says how far the rover's path is open (`OPEN` when nothing is in it). The picture is drawn from the steadied frame and each grey is eased, so it does not flash. Added 2026-12-20 at the user's request, in place of the small drive view; seen in the preview only ⚠️. **A tap opens the card out** (below) | `tof` |
| **LIGHT** (top right) | A stacked histogram of the AS7341: the eight colour bands (415 to 680 nm) stacked in one column in their own colours, violet at the bottom, each as tall as its share of the eight together, with the shares listed beside it in the same order. Clear and near-infrared are two reference bars against full scale. Also gain, the highest channel as a share of full scale (or SATURATED), and a swatch of the light's overall colour | AS7341, `as` |
| **CONTACT** (bottom right) | How many of the three people-sensors agree now, and the level held for 1.5 s (NO CONTACT, CONTACT, TRACKING, HUMAN LOCK). Also: the range and where it came from (TOF, RADAR, SIZE), what it is (HUMAN, WARM BODY, MOVEMENT, PRESENCE, HOT SPOT, LAST SEEN n s AGO, with "(n WARM)" for more than one warm blob), and the motion (APPROACHING / LEAVING from the range trend, CROSSING LEFT / RIGHT, STILL). One note line: RADAR PAUSED: DRIVING, RADAR SETTLING, LEARNING THE ROOM, ROOM TOO WARM FOR THERMAL or SOMETHING MOVED IN. Then each sensor's own word. A sensor with no reading says NO DATA, NOT FOUND (the board's bus scan did not find it) or ERROR n. How the tracker works and the trials that tune it: [human-sensing-trials.md](human-sensing-trials.md) | `Tracker` |

- **The votes.** Radar: it reports a target (speed mode) or presence (presence mode). Thermal: a blob at least 2.5 °C
  above the frame's median and no hotter than 40 °C (hotter is a HOT SPOT, not a person). ToF: something solid within
  0.4 m (or 30 %) of the radar's range in the columns at the hot spot's bearing, or, with no radar range, anything in
  those columns while the thermal sees a body. The ToF never votes alone: a wall is not a person. These thresholds are
  first guesses, not tuned on the rover ⚠️ (`HOT_DELTA_C`, `HUMAN_MAX_C` in `deck/perception.py`).
- **How the ToF frame is read (2026-12-20, `tof_zones` in `deck/perception.py`).** Each of the 64 zones is 7.5°
  square, and what its return means follows from where it looks. A zone that looks down meets the floor between a
  nearest and a furthest distance (the ToF is 0.096 m up): a reading there is **floor**, one nearer than 0.8 of the
  nearest is something standing on the floor (**in the way**), and one past 1.25 of the furthest means the floor is
  missing (a **drop**: a step, a table's edge). A zone that looks level or up sees a thing in the way, or **overhead**
  if all of it is higher than 0.25 m and nothing stands under it at the same distance. A return nearer than 0.10 m is
  the **rover itself** and is left out. Before this the floor's returns (0.2 m in the bottom row) drew as a wall right
  in front of the rover. What this rests on, none of it measured on the rover ⚠️:
  - The height, 0.096 m, is from the hood model (`tof_z` 94.0 mm + `tof_probe_b` 2.3 mm,
    `cad/wave_rover_cad/params.py`). Two frames read off the rover on 2026-12-20 agree with it: the bottom row read
    0.196 and 0.200 m, which puts the floor 0.097 and 0.099 m below. `"tof_height_m"` in `deck.json` overrides it.
  - The reading is taken as the distance along the sensor's axis, the way the VL53L7CX reports it, not along the zone's
    line of sight. Checked on the rover 2026-12-23 ([sensors § calibration](../subsystems/sensors/README.md#calibration-tooling-2026-12-23)). Level, that is the distance straight
    ahead; leaned up, `row_ahead` converts it row by row.
  - The pitch (2026-12-20). Level, the four lower rows (0 to 30° down) all meet the floor, from 0.2 m out to the
    horizon, so half the frame is floor. The next hood leans the board back 15° (`sensors.tof_tilt` in
    `cad/wave_rover_cad/params.py`), which leaves two rows on the floor, from 0.36 m out, and puts the top row 41° up.
    `"tof_pitch_deg"` in `deck.json` (default 0, `TOF_PITCH_DEG`) tells the app how far up it looks. **The leaned
    hood is on (2026-12-23) and measures 11.0 to 13.5°, not 15: the Deck's `deck.json` holds `"tof_pitch_deg": 13.0`
    and `"tof_height_m": 0.100`.** Left at 0 with that hood, the open floor's bottom row reads as a drop 0.17 m ahead.
  - The rover itself: in both frames the same few zones, low on the right of the picture, read 0.02 to 0.09 m in two
    different scenes, so part of the rover (the hood's edge, or a cable) sits in the ToF's view. The zones next to
    them read 0.10 to 0.17 m both times: a zone half blocked reads a mix of the block and what is behind it. So a
    return nearer than 0.10 m is the rover, and so is one nearer than 0.20 m right beside such a zone (`TOF_SELF_M`,
    `TOF_SPILL_M`). The cost: a real thing closer than 0.2 m in those few zones is not drawn. `"tof_self_m"` in
    `deck.json` moves the first limit. What is in the way of the sensor has not been looked at on the rover.
    **Measured with the leaned hood (2026-12-23):** the nose is one zone, bottom row, second from the right. It
    reads 3 to 49 mm, half the time under the 20 mm the app used to take as its least reading (so the zone counted
    as empty), and the zones left and right of it read 0.10 to 0.25 m in 5 to 38 % of frames. On an open floor that
    drew a wall 0.18 to 0.25 m ahead in 24 of 103 frames. Now a reading under 20 mm is the rover too, and the zone
    left or right of one, if it looks at the floor, is the rover up to where its floor begins (0.26 m at this
    lean). The cost grows with it: a real thing nearer than that, seen by those two zones only, is not drawn.
  - The foot of a wall (2026-12-23). A floor zone near a wall reads a mix of the floor and the wall's foot, past
    where its floor should end, which sorted as a drop: 0.8 m from a wall the path's end flipped between the wall
    and a drop 14 times in 20 s. A floor zone that reads past its floor, with a wall above it in the same column
    within 0.15 m (or 15 %) of that distance, now counts as floor. A drop with no wall there, or with the wall much
    further off, is still a drop.
  - A floor that reads nothing (2026-12-23). Parked 0.2 m back from a real edge, the bottom row past the edge read
    "no target", not a long distance, and that sorted as nothing: the path showed open in 110 of 142 frames. Now a
    zone whose floor begins within 0.45 m (`TOF_FLOOR_SURE_M`; the bottom row at this lean, floor from 0.33 m) and
    that reads nothing is a **drop**. On the floor and before three walls that row read in every frame (middle of
    three), so nothing new shows there; the row above (floor from 0.60 m) reads the floor in 1 % of frames and is
    left alone. Replayed, the edge is a drop in 142 of 142 frames. Where single frames are sorted (the tracking
    creep, the scan spin) the zone has to read nothing twice running, 0.2 s more: one reading in 600 is missed over
    a floor. **A floor too dark or shiny to give a return would show as a drop ⚠️ (one floor tested):**
    `"tof_floor_sure_m": 0` in `deck.json` switches the rule off.
  - The 0.25 m for overhead is a guess at what the rover passes under.
  - The row at the horizon cannot tell a low thing more than about 0.7 m away from the floor behind it. That is the
    sensor: 8 rows over 60°.
- **The ToF views are steadied and eased (2026-12-20, the user's request; `Steady` in `deck/perception.py`).** Drawn
  straight from the frames, five a second, the drive view and the plan flashed: readings jitter, and a zone at the
  edge of something flips between floor, wall and nothing. Two things are now kept apart.
  - *What is there.* Each zone takes the middle one of its last 3 readings, so one stray reading changes nothing. A
    zone takes up a wall at once, and a drop unless it holds a wall; it gives either up only after 0.6 s without it
    (`TOF_HOLD_S`). So a zone that flickers shows the thing steadily. While the rover turns faster than 20°/s the
    picture changes anyway, and readings are taken as they come.
  - *What is drawn.* Every frame of the screen moves a little toward what is there: a block or the plan's wall bar
    slides to its new distance, quicker coming nearer (0.12 s) than going away (0.35 s). A block rises out of the floor
    when it comes and sinks back when it goes; floor, drops and the plan's bars fade, over 0.25 s. The red stop bar
    slides too. The printed distance does not roll: it changes only when the reading has moved 2 cm, and then at once.
    A floor zone's own distance follows only once it is 10 % out (`TOF_FLOOR_PART`, 2026-12-23): the floor is seen
    at a shallow angle and jitters 11 to 19 mm (1 σ) at 0.39 m, where a wall jitters under 1 % of its range.
    The radar's arc and the contact mark slide the same way.
  - The price is time ⚠️ (reasoned from the code, not timed on the rover): a wall shows 0.2 to 0.4 s after the sensor
    first sees it, 0.2 s later than before, and one that has gone stays 0.6 s longer. At 0.5 m/s the rover covers
    0.1 m in that extra 0.2 s. The scan spin and the person tracker still use the frames as they come. The numbers are
    the `TOF_MEDIAN`, `TOF_HOLD_S`, `TOF_EASE_S` and `TOF_FADE_S` constants.
- **ToF DEPTH opened out (2026-12-20).** A tap on the ToF DEPTH card opens it over everything between the two caution
  tapes: the drive view on the left with the distance ahead in large figures and a key, the plan on the right. The
  drive view is the ToF's frame as you would see it from a seat raised just behind the rover, in perspective: the
  floor runs away to a horizon with a line across every half metre, and each zone's return stands on it where it is,
  as a block one zone wide. Near things are big, far things small and a little dimmer, all in one colour. Solid
  blocks are in the way; hollow ones are overhead. Green floor has been seen; a red patch is a drop. The white lines
  and the red bar are the rover's path and where it ends, as on the plan. A tap
  anywhere on it closes it. It changes only what is drawn: the header buttons, B and the trigger work as before, and
  the drive status stays in the title bar.
- **Scan spin: hold A (2026-12-20, the user's request).** On the SCOPE page, press and hold **A**: the rover turns
  on the spot, counter-clockwise at 40°/s (held on the gyro like any spin), while the ToF maps what is round it. After
  a full turn (about 9 s) it stops by itself. The plan then puts the rover in the middle and shows all round it, 4 m
  each way: what the spin saw in dimmer green and yellow, turning as the rover turns, and a bright green arc on the
  rim at each **opening**, with how wide it is. An opening is a run of bearings where nothing came back from as far
  as the ToF sees (4 m at best), wide enough for the rover's path between the things either side. The map is dropped
  once the rover has been driven about 0.5 m, because without encoders it cannot be moved along with the rover.
  - It is the one move the app makes for the driver, so it is held on a button like every other: it turns only while
    A stays down. Letting go, **B**, squeezing a trigger, NO LINK, losing the controller, leaving the page or the app
    losing focus each end it, and none of them starts it again: A has to be pressed afresh.
  - Rough ⚠️, and run only against the demo room so far: the map is drawn from the ToF's own position, which swings
    round a circle of about 0.1 m as the rover turns; a dark or far wall that sends nothing back looks like an
    opening; each frame's bearing is put back 0.15 s for the ToF's delay, a guess; widths come out small (the demo's
    0.9 m doorway reads 0.6 m).
- <a id="tracking-spin"></a>**Tracking spin: tap the CONTACT card (2026-12-20, the user's request).** The rover
  looks for a person and puts itself where it measures them best. It works in **bursts**, one every 30 s (start to
  start; the first comes 5 s after the tap), and stands still in between, because the radar is not believed while the
  rover moves and the thermal and ToF backgrounds are learned afresh after every move. The key in the card's corner
  says `TRACK OFF`, the seconds to the next burst (`TRACK 12 s`) or what the burst is doing (`TURNING`, `LOOKING`,
  `MOVING`); the card gets a green outline while it is on, the status chip says `TRACK ON` / `TRACK: TURN` /
  `TRACK: LOOK` / `TRACK: MOVE`, and the card's small line says what the last burst came to. One burst
  (`deck/track_spin.py`), never longer than 16 s:
  1. **Turn.** A person being tracked (a bearing from the thermal blob or the ToF) more than 8° off the nose: turn
     on the spot, at 40°/s down to 15°/s, held on the gyro, until they are on the nose, where the ToF, the thermal
     array and the radar beam overlap. Nobody tracked: turn to where the track was last seen (the tracker keeps that
     for 20 s), else one 50° step, always the same way round, so eight bursts (4 minutes) look all the way round.
  2. **Look.** Stand still 2.5 s for a fresh parked reading. Still off the nose: one more turn (two a burst at most).
  3. **Creep.** Only with two sensors agreeing (TRACKING or HUMAN LOCK), the person within 15° of the nose and a
     range from the ToF: nothing while they are 1.0 to 1.8 m off; further, straight toward 1.4 m; nearer, back
     toward it. At 0.15 m/s, 0.5 m and 5 s a burst at most.
  - **What keeps the creep safe.** Forward needs a ToF frame less than 0.7 s old on every frame and no drop
    anywhere in its path, and it ends the moment anything in its path or in the middle four ToF columns is 1.4 m off
    or nearer, so it comes no nearer than that to a person, a wall or a chair. **Backward is blind** (the only ToF
    looks forward), so it backs only over floor it has itself just crept forward over: at most half that distance,
    and only while it points within 15° of the way it crept. A turn, or the driver's own driving, empties that
    allowance. Somebody who walks up to a rover that has not crept is not backed away from: it holds and says
    `TOO CLOSE: HOLDING`.
  - **What ends it.** A second tap, **B**, NO LINK, a lost controller, another page, Settings or another window
    switch it **off for good** (the card says why in amber); only a new tap starts it. Squeezing a trigger, or a
    scan spin, takes the rover over at once and only **pauses** it (the owner's choice): a fresh 30 s starts when
    the driver lets go. It needs the SCOPE page up, because the P1 sensors are read only there.
  - The words on the card's line: `ARMED`, `TURNING TO PERSON`, `TURNING TO LAST SEEN`, `SEARCHING`,
    `NOBODY IN VIEW`, `PERSON OFF THE NOSE`, `ON TARGET: NO SURE RANGE`, `IN POSITION`, `CLOSING IN`, `BACKING OFF`,
    `MOVED CLOSER`, `MOVED BACK`, `PATH BLOCKED: HOLDING`, `DROP AHEAD: HOLDING`, `NO ToF: HOLDING`,
    `NO GYRO: HOLDING`, `LOST SIGHT: HOLDING`, `TOO CLOSE: HOLDING`, `PAUSED: YOU DRIVE`.
  - Not tried on the rover ⚠️. Every number above is a first guess, and so are the tracker's thresholds it leans on
    ([human-sensing-trials.md](human-sensing-trials.md)). Drilled only against a made-up rover and the demo room
    (`deck/test_track_spin.py`, and `test_tracking_spin_is_tapped_on_...` in `deck/test_deck.py`); the demo rover
    turns but does not travel, so no creep has closed a real range. Distances crept are what was asked of the wheels
    times the time (no encoders), and whether 0.15 m/s moves the rover on carpet is not known. The ToF sees a drop
    only out to about 1.5 m and nothing below a table edge it is already under. Measured 2026-12-23: parked
    0.2 m from a real edge, the zones past it read "no target", which the Deck sorted as nothing, so the creep's
    drop check would not have held it
    ([sensors § calibration](../subsystems/sensors/README.md#calibration-tooling-2026-12-23)). Fixed the same day:
    a near floor zone that reads nothing twice running is a drop. That is checked on the recording, not by a creep
    toward a real edge ⚠️, and the edge shows only once it is within about 0.33 m of the ToF: keep the tracking
    spin off tables and away from stairs. First run: wheels off the floor,
    then an open floor with a hand on **B**.
- **The thermal card flows (2026-12-20).** A new 8×8 frame arrives about every 200 ms; in between, the card draws
  computed frames at the app's 60 fps (`deck/heat_flow.py`). Each frame is split at its median into a still layer and
  a warm layer (what rises above the median). From the moment a frame arrives, the picture blends from what was on
  screen to that frame over the measured frame interval (the mean of the last 8 gaps, 0.05 to 0.6 s). The warm layer
  also slides by the distance the hot spot moved, so a walking person glides across the card instead of fading out
  in one place and in at the next; a hot spot that moved more than 3 cells is taken as a different one and is not
  slid. The crosshair, its temperature and the plan's dashed bearing line follow the same blend; the CONTACT verdict
  still comes from the newest real frame. The blend always ends on the newest real frame and stays there (no
  extrapolation). Nothing older than 1.5 s (`FRESH_S["amg"]`) is drawn: a frame after a longer gap, a new `amg_flip`
  or a new frame size is shown as it is, without a blend. The price is a lag of about one frame interval behind the
  newest reading. The colour scale still eases as before. Without numpy the card falls back to the newest frame as it
  is. Checked only against the demo rover ⚠️ (its walker now crosses at up to 17°/s, about half a cell per frame, so
  the flow shows): how evenly real frames arrive over HTTP, and how a real person's blob moves between frames, are not
  yet seen.
- **Sensor reads only while the page is up.** Opening it sends `{"T":152,"tof":200,"amg":200,"as":1000,"rad":200}`
  (again every 5 s, in case the board rebooted) and reads `T:130` every 0.2 s and `T:126` every 0.15 s: each new
  reading rides once in the next `T:1001` ([sensor_poll.h](../../firmware/wave_rover/sensor_poll.h)). Leaving the
  page, or quitting, sends all four intervals as 0. Needs the project firmware; on stock firmware the page says NO
  SENSOR DATA. If something else has the `T:1001` stream on (`{"T":131,"cmd":1}`, as `local/sensor_view.py` does), the
  readings ride there instead and a Deck on Wi-Fi sees few of them.
- **Radar mode.** The page wants speed-and-range mode. A mode change makes the board stop the motors and go deaf for
  about 1.5 s ([c4001.h](../../firmware/wave_rover/c4001.h)), so the Deck only sends `{"T":150,"m":1}` **while the
  rover stands still**; until then the plan says "RADAR: PRESENCE MODE, STOP FOR RANGE". If the Deck made
  the change, it sends `{"T":150,"m":0}` once the page is closed and the rover is still, or as the app quits; a radar
  found in range mode is left in it. On Wi-Fi the reply to a mode change comes after the 1 s HTTP timeout: the link
  worker waits it out without calling it an error.
- **Mounting options (`deck.json`, no settings screen yet).** `"tof_flip"` and `"amg_flip"`: any of `t` (swap rows and
  columns), `h` (mirror left-right), `v` (top-bottom), for example `"hv"`. `"tof_rows": [first, end]` picks the ToF
  rows the person tracker's ToF vote looks at (default `[0, 8]`, all of them; counted after the turn, row 0 at the
  top). It is no longer needed to keep the floor out: the plan, the drive view and the vote tell the floor apart
  themselves (above). The ToF's default is `"hv"` (`TOF_FLIP` in
  `deck/perception.py`, 2026-12-20, the owner): it sits upside down on the hood, probe edge at the bottom
  (`cad/wave_rover_cad/hood_sensors.py`), a half turn, so its rows and columns both arrive reversed. Not checked on
  the rover ⚠️: put a hand close in front of the rover's left; it should show on the left of the ToF DEPTH card and of
  the plan. If it shows on the right, set `"tof_flip": "v"`. The thermal default is `"v"`
  (`AMG_FLIP` in `deck/perception.py`, 2026-12-20, after the picture looked upside down): the Grid-EYE spec's pixel
  map (section 4-7, [datasheet](../../hardware/datasheets/AMG8833_GridEYE_Panasonic.pdf)) puts pixel 1, the first
  value read, in the bottom row, so drawn as read the scene is upside down. Left-right is not checked on the rover ⚠️:
  hold a warm hand to the rover's left; if it shows on the right of the card, set `"amg_flip": "hv"`. The demo rover
  sends both arrays' frames in the sensors' own order, so it stays upright with the defaults.
  `"tof_height_m"` (default 0.096) is how high the ToF sits, `"tof_pitch_deg"` (default 0; 15 for the leaned hood)
  how far above level it looks, and `"tof_self_m"` (default 0.10) how near a return has to be to count as the rover
  itself, and `"tof_floor_sure_m"` (default 0.45; 0 switches it off) how near a zone's floor has to begin for
  "reads nothing" to mean a drop: see "How the ToF frame is read" above.
- **Not yet looked at with the real rover ⚠️:** the whole page. It has only been run against the demo rover
  (`--demo`, a made-up person pacing in front of a wall), so the picture orientation, the vote thresholds, how many
  readings a second arrive over Wi-Fi, and whether the extra I²C reads make driving any less smooth are all open.

**BOOST (2026-12-18, the user's request).** A **BOOST** button in the header, left of DATA, raises the top speed by
70 %: 0.30 → 0.51 m/s at the default setting (about 60 % PWM; it started at ×1.5, 0.45 m/s, which felt a little weak). Tap it on and off; it glows orange while on, and the
drive panel's line says "Max 0.51 m/s BOOST". It starts off at every launch and is never saved. It only changes what
a squeezed trigger asks for, so the tap itself never moves the rover, and the change is eased in. Spins keep their
own turn rate. Overdrive still works on top, from 0.51 m/s up to the 0.85 m/s ceiling. Not yet tried on the floor ⚠️.

**Engine sound (2026-12-18, the user's request: "awesome over the top motor sounds ... you definitely know it when
you're in boost mode").** The Deck plays a synthesized big-block V8 ([`deck/engine_sound.py`](../../deck/engine_sound.py)).
Nothing is recorded: it is made from the controls 35 ms at a time, so the revs follow the trigger with no steps (about
70 ms behind). Eight cylinders fire in the cross-plane order, each bank panned to its side, with no two quite alike, so
the idle lopes.

- **Start**: when the link comes up, the starter cranks for 0.9 s, the engine catches with a bang and a flare, then
  settles to an 850 rpm idle. If the link is lost or the app goes to the background, the engine winds down and stalls.
- **Trigger**: revs it, standing or moving (standing still the rover does not move, it just revs). While driving the revs
  follow the speed sent. Off the trigger from high revs it pops and crackles on the overrun. Without BOOST the engine
  plays at 80 % of its BOOST level (toned down a bit at the user's request, 2026-12-18).
- **BOOST**: a backfire **BANG** and a rev flare on engage, a supercharger whine that climbs with the revs, a higher rev
  ceiling (about 4700 rpm without BOOST, 7200 with it), harder pops, and the rev limiter's brap-brap if the trigger is
  floored standing still. BOOST off: a blow-off valve hiss and a crackle. Flat out in BOOST is about twice as loud as
  flat out without it, with twice the share of sound above 1 kHz (drill `test_engine_sound_follows_the_trigger_...`).
- **Overdrive**: a shift (revs drop by a quarter and climb again) with a short tyre chirp (noise only).
- No brake squeal: it was a 2.7 kHz tone that pinged on every lift-off, and was taken out at the user's request
  (2026-12-18); the overdrive chirp lost its pure tone for the same reason.
- **Hard spins**: tyre squeal.

**Tap the bee** in the header to turn the whole muscle-car sound off and on: the V8 and everything with it (bangs,
pops, limiter, blow-off, supercharger whine, tyre sounds) go quiet at once, and "SOUND OFF" shows under the bee. Tap
it again and the engine cranks and catches at the volume set with the D-pad. The choice is saved (`engine_fx` in
`deck.json`). The first version (2026-12-18) only dropped the bangs, pops, limiter, blow-off and whine and left the V8
running, which still sounded like the muscle car, so the bee now silences all of it.

Volume: D-pad up and down, or tap the D-pad row (OFF, LOW, MED, LOUD; LOUD by default, saved in `deck.json` as
`engine`). The Deck's own volume buttons work as usual. To hear it on a PC: `python deck/engine_sound.py --wav
demo.wav` writes a 21 s scripted drive. It is made and played in a process of its own,
about 11 % of one core on the Deck. **Dropouts fixed (2026-12-18):** played from the app's own process, it cut out now
and then (user report), because the app's other threads kept Python busy just when the next 35 ms chunk was due.
Recorded off the Deck's speaker with the app's threads kept busy, the old way had hundreds of gaps in 12 s; in its
own process, none. The app writes the controls to a little shared memory each frame and never waits on the sound; if
the app stops writing for 1.5 s the engine stalls, and the sound process ends with the app. Not yet heard on the
Deck's speakers by the user ⚠️: they play little below about 150 Hz, so the body of each firing carries harmonics up to
about 400 Hz.

**Small print 2 px bigger (2026-12-18).** Every 16, 18 and 20 px label on the dash (graph ranges, horizon scale,
compass degrees, SPD and TURN, the readout labels, the battery caption) is now 18, 20 and 22.

Screens: the main screen shows link state, battery, a voltage graph, roll, pitch, board temperature, compass heading, stick positions and commanded speed.
The first launch shows a "wheels off the ground" warning. Settings are saved in `~/.config/wave-rover/deck.json`.

## Inside the app

Until 2026-12-22 the app was one 2,444-line file. It is now split by job, with the behaviour unchanged except where
this section says so. `rover_deck.py` is still what `install.sh`, the launchers and the tests start.

| File | What is in it |
|---|---|
| `rover_deck.py` | Settings file, controller reading (`RealPad`), the `App` class (input, driving logic, page switching, the frame loop) and `main()` |
| `link.py` | `Link`: the one thread that talks to the rover (below) |
| `theme.py` | Screen size, every colour, every tap rectangle |
| `widgets.py` | Drawing helpers shared by the pages: cached text, panels, keys, lamp, dials, the header, signal bars |
| `page_dash.py`, `page_data.py`, `page_scope.py`, `page_settings.py` | One page each, as a mixin of `App` |
| `wifi_signal.py` | The Deck's own Wi-Fi signal (a small background thread) |
| `demo.py` | The fake rover and fake pad of `--demo`, `--shot` and `preview.py` |
| `sensor_log.py`, `session_log.py`, `perception.py`, … | As before |

### The link: one writer, motion first

Over Wi-Fi every command is its own HTTP connection, and the board's web server takes one connection at a time. So
the number of commands a second is small and set by the round trip, and what matters is which command gets the next
slot.

Before, two threads wrote to the rover: the link worker (polls, spin steps, one-shots) and `core`'s `Rover`
keep-alive thread (the wheel command again, 5 times a second). They could put two connections on the board at once,
the keep-alive could send a wheel command it had read just before a stop went out, and a slow poll delayed whatever
was queued behind it. Now `Link` uses the transport directly and is the only writer. Each pass it sends, in this
order:

1. the firmware heartbeat (`T:136`, 1 s), once each time the link comes up;
2. **motion**: a stop or a changed wheel command at once (the UI wakes the worker, it does not wait out a nap), the
   next step of a gyro-held spin or curve, and the keep-alive (a non-zero wheel command again every 0.2 s, five per
   failsafe window);
3. **at most one** other command, then back to 2: a one-shot (lights, face, radar mode), the SCOPE page's sensor
   setting, or the poll that is most overdue (gyro `T:126`, feedback `T:130`, signal `T:405`).

So on a slow link the graphs thin out and the driving does not, and a stop waits for at most the one command already
on the wire. During a gyro-held spin or curve the signal poll is skipped altogether.

**Polls that ride (2026-12-23).** With the firmware build of 2026-12-23 a wheel command can bring a reading back
(`"fb":126` the gyro frame, `"fb":130` volts and sensors). While the rover is driven, a gyro or feedback poll that
is due no longer goes out on its own: the wheel command goes again with the poll on it, so the one round trip feeds
the failsafe and returns the reading. Open-loop driving on the dash then needs about 5 commands a second where it
needed 9 (counted against the fake rover at 20 ms a command). A stop is always sent plain. The gyro-held spin and curve still read
the gyro with a command of their own, as they were tuned; only their feedback poll rides. On a firmware that does
not answer `"fb"` the link notices at the first try and polls as before; it asks again after an outage of 1 s or
more, in case the board came back with a new build. The session log's TICK line counts them (`rode=`). The
firmware side is checked on the unit (zero-power commands); the Deck side only against the fake rover in
`test_link.py`, and **this version of the app is not on the Deck yet** ⚠️.

**When it fails:**

- One failed command (a blip) drops that command and starts the pass again from motion after 0.05 s. The heartbeat
  and sensor setup are sent again only if nothing has got through for 1 s, long enough for the board to have
  rebooted. Before, every single failure re-sent them.
- A one-shot (a tap on the lights, say) that fails is tried again while it is under 2 s old, then dropped, so a tap
  during a blip is not lost and an old tap does not fire late.
- Failing for 2 s closes the transport and opens a fresh one (over USB: no reply for 10 s), so a USB cable pulled
  and put back, or a serial port that changed, recovers without restarting the app. The log counts these
  (`reopened`).
- NO LINK is unchanged: 3 s with nothing from the rover. Driving input is ignored until it returns, and the rover's
  own failsafe (1 s) has stopped it long before.
- **Opening the connection.** A lost first packet used to cost 1 s (the operating system's retry) or the whole
  timeout. `HttpTransport` now starts a second connection attempt 0.35 s after the first if that has not opened, and
  uses whichever opens first; an attempt that is only slow is not thrown away. The per-command timeout is 1 s.
  (`connect_tries` and `connect_hedge` in `core/wave_rover/transport.py`; the default for other users of the class
  is still one attempt.)

**Measured (2026-12-22, from the PC over home Wi-Fi, read-only `T:126`/`T:130`, with the Deck app running and
polling the rover at the same time, so these are worse than a Deck alone would see ⚠️):** 80 commands: 31 ms best,
141 ms median, 328 ms p95, 500 ms worst, one connection needing a second attempt. A second run of 60 with the racing
connect: none failed, 36 ms best, 188 ms median, 405 ms p95, 443 ms worst. Ping at the same time: 4 ms best, 22 ms
average, 73 ms worst, 1 of 12 lost. A third run of 80 in the evening, the Deck app still running: none failed,
30 ms best, 70 ms median, 180 ms p95, 242 ms worst (rover −48 dBm, Deck −74 dBm). The firmware with Wi-Fi modem sleep
off was flashed the same day; which of the first two runs came before it was not noted ⚠️. The earlier figure from
the Deck was 63 ms median, 172 ms p95, 500 ms worst ([human sensing trials](human-sensing-trials.md)).

**Deployed 2026-12-22** (`1cf6b21+working-tree`): on the Deck, the installer ran, the headless SCOPE frame drew with
LINK OK and the signal reading, `deck/test_link.py` and `deck/test_deck.py` passed (Python 3.14.6), and `wifi_signal.py` read the Deck's own link (−70 dBm,
6 GHz, two bars). **Not yet done ⚠️:** the new link has only driven the simulated rover (`deck/test_link.py`,
`deck/test_deck.py`); it has not yet driven the real one. The long stalls
themselves (1 to 3 s with no reply) are a firmware matter: the fix on trial is Wi-Fi modem sleep off, flashed
2026-12-22, see [`firmware/wave_rover/CHANGES.md`](../../firmware/wave_rover/CHANGES.md).

### Drawing

The Deck draws 60 frames a second. Most of a frame used to go on things that never change: each rounded panel was
painted again every frame, and every word was rendered again from the font. Now:

- every string is rendered once and kept (`Widgets.text`, keyed by words, size and colour; two generations of at
  most 600 so it cannot grow without end);
- panels, the header band, the lamp, dial faces and the CONTROLS rows are painted once and copied after that
  (`Widgets.paint_once`).

Cost of one frame, headless (update plus draw, 300 frames against the demo rover, 2026-12-22). The Deck's figures
were taken on the Deck over SSH with the old and the new code side by side, while the app itself was open:

| Page | PC before | PC after | **Deck before** | **Deck after** |
|---|---|---|---|---|
| Dash | 4.3 ms | 1.3 to 1.5 ms | 3.3 ms | **2.1 ms** |
| DATA | 3.2 ms (8 cards) | 2.4 to 2.9 ms (10 cards) | 3.8 ms (8 cards) | **3.4 ms** (10 cards) |
| SCOPE | 17.5 ms | 2.8 to 3.4 ms | 5.0 ms | **4.4 ms** |
| SCOPE, ToF card open | 14.1 ms | 2.9 to 3.8 ms | 4.5 ms | **4.9 to 5.0 ms** |

The PC's big gain does **not** carry over. On the Deck (Linux) the rounded panels and the text were never as dear as
on the Windows PC, so the dash is about a third cheaper, DATA and SCOPE about a tenth, and the opened ToF view is
about a tenth dearer: copying the kept pieces costs a little more there than it saves. Every page was, and is, far
inside the 16.7 ms a frame has at 60 a second, so none of this shows on screen; it is a little less CPU on the pages
used most. What the opened ToF view spends is the scene itself (about 170 polygons a frame, eased every frame), not
the frame round it.

## Safety behaviour

- The firmware heartbeat is set to 1 s on connect, and again when the link returns after an outage of 1 s or more
  (a single lost command does not need it: the setting survives anything short of a reboot).
- Only one thread writes to the rover, and a stop goes ahead of everything else it has to send
  ([the link](#the-link-one-writer-motion-first)). While the rover is asked to move, the wheel command is repeated
  every 0.2 s; when that stops arriving, the firmware stops the motors 1 s later.
- The rover glides to a stop (0.3 s) when the trigger is released, and stops at once when B is pressed, the controller disconnects, the app loses focus (for example the Steam overlay), the
  link fails, or the app quits.
- While the screen says NO LINK, driving input is ignored.
- The scan spin (hold A on the SCOPE page) is a move the app makes for the driver. It turns only while A is
  held, stops by itself after one turn, and is ended by letting go, B, a trigger, NO LINK, a lost controller, another
  page or lost focus. None of these starts it again.
- The tracking spin (a tap on the SCOPE page's CONTACT card) is the only thing that moves the rover with nothing
  held: a burst every 30 s, a turn on the spot and then a creep of 0.5 m at most. B, NO LINK, a lost controller,
  another page, Settings or lost focus switch it off until the card is tapped again; a trigger pauses it. It never
  goes forward without a fresh ToF frame, toward a drop, or nearer than 1.4 m to anything ahead, and it backs only
  over floor it has just crept over. See [tracking spin](#tracking-spin) ⚠️ not tried on the rover.
- Speeds are open loop (no encoders), so the numbers are approximate.

## Try it without hardware

```bash
python deck/rover_deck.py --demo --windowed            # fake rover and fake pad
python deck/rover_deck.py --demo --shot out.png --scenario settings    # render one screen headless (also: adapter, usbpower, data, scope, tof, scan, rec, recording)
python deck/preview.py out.png --page tof --tof real1  # the same, with a ToF frame recorded off the rover (real1, real2, or a JSON file)
python deck/test_deck.py                               # safety drills
python deck/test_link.py                               # the link: order on the wire, blips, outages, signal
python deck/test_rec.py                                # the Deck's own recordings: the recorder and the RECORDINGS page
```

`deck/preview.py` is the way to look at a change without a rover or a Deck: it runs the real app headless against the
demo rover and saves the page as a PNG (`--page scope`, `tof` for the ToF card opened out, `scan` after a scan spin
of the demo room, `track` with the tracking spin switched on, `rec` for the RECORDINGS page playing a made-up recording, `recording` for it with a recording running, or any `--scenario` name). `--tof real1` or `real2` swaps in a frame read off the rover on
2026-12-20; `--tof frame.json` takes one of your own (64 mm values in the order the rover sends them). It needs
`pygame-ce` and `numpy` (`pip install -r local/requirements-gamepad.txt numpy`), and reads and writes a throwaway
settings file, never `~/.config/wave-rover/deck.json`.

## Known unknowns ⚠️

- Launched from Konsole or the desktop icon in Desktop Mode, the app sees the Deck's controls directly (verified
  2026-12-18). Launched from Gaming Mode as a non-Steam game, Steam may instead present its virtual Xbox pad. The SDL
  mapping should handle either, but that path is not yet tested ⚠️. If the screen says NO CONTROLLER, run
  `python local/teleop_gamepad.py --probe` to see what is visible.
- **Board temp** is the ESP32 chip's own sensor (`temp` in `T:1001`, project firmware only; stock v0.9 shows "--"). It
  reads about 70 °C at idle and is uncalibrated, so read it as a trend, not air temperature. The IMU's sensor (about
  31 °C) is only in `T:1002`, which the app does not poll.
- **Address clash:** the default rover address is 192.168.4.1, the rover's own access point. On a home network whose router
  is also 192.168.4.1, that address reaches the router, not the rover; set the rover's home address in Settings. With
  the router on 192.168.4.0/22, the rover's own AP subnet (192.168.4.0/24) overlaps the home one, yet replies from its
  home address (192.168.4.79) reached the Deck and the PC every time (2026-12-18). A Deck joined to the rover's own AP
  instead is not tested.
- Wi-Fi range is unknown ([open question 24](../ai-context/open-questions.md)). Test in the router's room first. The
  header's signal reading and the DATA page's WI-FI SIGNAL and ROUND TRIP cards are there to find it: drive away and
  watch which hop weakens, and read the numbers back from the session log.

## Releasing on Steam later

The non-Steam shortcut is level A. Packaging (Flatpak or AppImage) and a Steam store listing are levels B and C in the spec.
Only you can set up the Steamworks account, fee and store page.
