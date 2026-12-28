# Spec: Rover Deck (Steam Deck controller app)

**Status: v1 approved and built (2026-12-16). Runs on a real Steam Deck and links to the real rover over home Wi-Fi (2026-12-18); driven wheels up, then on the floor, on the charger with no cells and only the power cord connected. See [rover-deck.md](../guides/rover-deck.md).** The earlier script [`local/teleop_gamepad.py`](../../local/teleop_gamepad.py)
is the starting point; this spec says what the app adds and what it must not do.

## 1. Purpose

A full-screen app on the Steam Deck that drives the WAVE ROVER, shows its health, and later triggers emotes and views
video. It starts from Gaming Mode like any game, with no terminal.

Fits the goals in [goals.md](goals.md): teleop on top of the rover's autonomy, a way to rescue or reposition it, and a public tool for
the community.

## 2. Users and platform

| Item | Decision |
|---|---|
| User | The owner now. Community users later (the repo is going public) |
| Device | Steam Deck (SteamOS, Linux x86-64, 1280 × 800, built-in gamepad). Any PC with a gamepad should also work |
| Mode | Gaming Mode first, Desktop Mode also works |
| Input | Gamepad only. No keyboard or mouse needed for normal use |

## 3. Distribution levels

| Level | What it is | Cost / effort | Verdict |
|---|---|---|---|
| **A. Non-Steam shortcut** | An installer script adds the app to Steam's library. It shows up in Gaming Mode with a controller layout and artwork | Free, no approval | **Do this first** |
| B. Own package | Flatpak or AppImage built in CI, for one-click install by the community | Medium (CI, packaging) | After the app works |
| C. Steam store release | A real Steam listing through Steamworks | Steamworks account and a per-app fee (about $100 ⚠️ check), a store page, a Valve review, builds uploaded with SteamPipe, a separate Deck compatibility review | Only if you want it listed publicly. Only you can do the account and payment steps |

"A Steam app" in the sense of appearing in your Steam library and launching from Gaming Mode is level A. Level C adds a store
page and public distribution through Steam.

## 4. Functional requirements

### Driving (v1)

| ID | Requirement |
|---|---|
| D1 | Deadman: the rover moves only while LT or RT is squeezed past 10 %. A trigger already held when the app starts or settings are saved must be released once first. (Until 2026-12-18 there was also a two-stick mode with RB as the deadman; merged into one scheme at the user's request because the two behaved slightly differently) |
| D2 | The left stick points the way (direction only; dead zone 30 %; within 25° of straight is exactly straight or a spin; between, an S-curve blend from straight to spin with no step, 2026-12-18). Each wheel's speed changes by at most 1.5 m/s², so speed and manoeuvre changes glide (user: floor driving felt like a few fixed speeds, 2026-12-18). The right stick, once more than 30 % sideways, takes over the turn while the left stick gives forward/back |
| D3 | The trigger sets speed: first touch = the slowest that moves the rover (0.08 m/s, the wheels-up start; 6.0 rad/s, about 44 % PWM, the spin breakaway measured with the gyro on rug carpet 2026-12-18; it was 1.3 rad/s, which did nothing on the floor), fully squeezed = the configured maximum, on a squared curve (half the pull = a quarter of the way up; 2026-12-18, the straight line felt too tight on the Deck's short trigger). Default maximum 0.30 m/s and 9.0 rad/s (user reports, 2026-12-18: 0.3 m/s was first cut to 0.15 as too fast wheels up; spins went 1.5 → 2.0 → 2.5 rad/s wheels up; 2.5 rad/s, about 18 % PWM, would not spin the rover on the floor; 6.0, about 44 %, was weak on thin carpet; both maximums then doubled to 0.30 m/s, about 35 % PWM, and 12.0 rad/s, about 88 %; 12.0 was too much on the spin, so 9.0, about 66 %). Adjustable in settings: speed up to 0.6 m/s, turn rate 0.5 to 13.5 rad/s in 0.5 steps (13.5 rad/s is 0.84 m/s per wheel, full PWM). The floor value that spins reliably is not measured ⚠️ |
| D3b | Overdrive: the last 15 % of the trigger holds top speed; after 4 s straight forward, pushing into it (a fresh push) eases up to 2 × top speed, capped at full PWM, at 0.75 m/s². Steering, backing, release, B, link loss or pause drops and disarms it (2026-12-18, user request) |
| D3a | Spins on the spot (stick within 25° of sideways) are held on the gyro: the trigger asks for 15 °/s at first touch up to max turn rate × 7.8 °/s per rad/s; the link reads `gz` with `T:126` and sets `T:1` ±u from feed-forward (0.201 + 0.00158 × target) plus PI (kp 0.00097, ki 0.0056), u ≤ 0.40, at most 25 times a second; the asked-for rate eases at 153 °/s²; no gyro reading for 0.5 s stops it. Gains evolved by `deck/spin_tune.py` on rug carpet (2026-12-18, 85 spins; score 0.91 → 0.43) and bare laminate (144 spins; 1.21 → 0.55), one set per floor chosen in Settings → Floor (Auto by default: the settled hold power of each spin, split at 0.20, 2 of the last 3 agreeing). When gz first shows motion the integral is cut to `drop` (stops the start-up whip); clockwise adds `cw` (rougher on carpet) |
| D4 | Speeds are open loop (no encoders), so show "approx." beside m/s values |
| D5 | Stop when the trigger is released or the stick centred: a glide to zero over 0.3 s (user choice, 2026-12-18). Stop at once, with no glide, on B, when the controller disconnects, the link fails, the app loses focus, or the app exits |

### Safety (v1, non-negotiable)

| ID | Requirement |
|---|---|
| S1 | On connect the app sets the firmware heartbeat (`T:136`) to 1000 ms, never outside 200–3000 ms ([defect F1](../subsystems/firmware/README.md)) |
| S2 | A visible **NO LINK** banner when no reply or successful send in 3 s. Driving input is ignored while it shows |
| S3 | A large **STOP** button (B): sends stop and requires releasing and re-squeezing the trigger before driving again |
| S4 | The app never starts motion by itself, with two exceptions the owner asked for: this one and S4a. One scripted move (the owner's request, 2026-12-20): the **scan spin** on the SCOPE page, one slow turn on the spot while the ToF maps the openings round the rover. It turns only while **A** is held; letting go, B, a trigger, NO LINK, a lost controller, another page or lost focus end it, and it never restarts without a fresh press of A |
| S4a | One move with nothing held (the owner's request, 2026-12-20): the **tracking spin**, switched on and off by a tap on the SCOPE page's CONTACT card. One burst every 30 s (the first 5 s after the tap), still in between: a turn on the spot to put a tracked person on the nose (else toward where they were last seen, else a 50° search step), 2.5 s still, then a creep toward 1.4 m if two sensors agree, the range is the ToF's and the person is outside 1.0 to 1.8 m. Forward only with a ToF frame under 0.7 s old, no drop in the path and nothing ahead nearer than 1.4 m; backward only over floor it has itself just crept forward over (half of it, same heading). 0.15 m/s, 0.5 m and 16 s a burst at most. **Off for good** on a second tap, B, NO LINK, a lost controller, another page, Settings or lost focus; a trigger or a scan spin **pauses** it and a fresh 30 s starts on release. `deck/track_spin.py`; every number a first guess ⚠️, drilled in simulation only |
| S5 | A first-run warning: "wheels off the ground for the first test" |
| S6 | Commands are rate-limited: send only on change, plus a keep-alive (a non-zero wheel command again every 0.2 s). One thread is the only writer to the rover, and motion (a stop first) goes ahead of every poll and one-shot (`deck/link.py`; until 2026-12-22 the keep-alive was `core`'s `Rover` thread, a second writer) |

### Status screen (v1)

| ID | Requirement |
|---|---|
| H1 | Link state (OK, connecting, no link), rover address. Under LINK OK, signal bars and the weaker Wi-Fi hop in dBm (`DECK` or `ROVER`; added 2026-12-22) |
| H2 | Battery voltage from `T:1001` `v`, with a bar for a 3S pack (about 9.0 V empty to 12.6 V full, ⚠️ rough) and a low-battery warning |
| H3 | Roll, pitch and temperature from `T:1001` |
| H3a | A voltage graph from `T:1001` `v` (1 reading a second) that zooms itself to the readings: 10 s to 3 min wide, at least 0.05 V tall, and a compass heading tape: magnetic heading from the raw `T:1002` `mx`/`my` with the hard-iron centre removed, blended with `gz`, recalibrated whenever a spin covers most of a circle (`local/compass.py`; added 2026-12-18) |
| H3b | A DATA page (Y, or the header's DATA button): one card per sensor group (volts, roll and pitch, heading, chip temperature, gyro, accelerometer, magnetometer, wheel power sent, and since 2026-12-22 Wi-Fi signal at the Deck and at the rover, and the link's round trip), each with a 2 s graph of raw samples (60 s for the signal, which is read every 2 s) above a 10 min graph of one-second averages. Driving carries on underneath. The Deck reads `T:126` every 0.08 s and `T:130` every 0.5 s while it is up (`deck/sensor_log.py`; added 2026-12-18) |
| H3e | A SCOPE page, the rover's perception (the second press of Y or of the header button; a third goes on to RECORDINGS, H3f): one top-down plan to scale under a heading tape (the rover at the bottom, open space out to the nearest thing in the way in each of the SEN0628 ToF's 8 columns, the rover's own path with a bar and the distance where it ends, drops and overhead things marked), the C4001 radar's range as an arc across its beam, the AMG8833 hot spot as a bearing line, and a contact mark that brackets and locks when radar, thermal and ToF agree. Corner cards: smooth thermal picture (°F) that flows at 60 fps between the ~5 Hz readings (blend over the measured frame interval, the warm blob slid by the hot spot's shift, ending on the newest frame and never drawing data older than `FRESH_S`; the hot-spot crosshair and bearing line glide with it; `deck/heat_flow.py`, demo only ⚠️), the ToF frame as a smooth grey picture of distance (white nearest, black furthest and where a zone read nothing or read the rover itself; a fixed scale out to the sensor's 4 m; a crosshair on the nearest thing in the way; the user's request, 2026-12-20; a tap opens out, between the caution tapes with the plan beside it, the drive view: in perspective from a seat raised behind the rover, each zone's return a block standing on a floor grid, sorted into in the way, overhead, floor, drop and the rover itself, in one colour), the AS7341's colour bands as a stacked histogram, and the CONTACT verdict (0 to 3 sensors agree, range, approaching or leaving). Holding A makes a scan spin (S4): one turn on the spot, after which the plan shows all round the rover with the openings marked, until the rover drives off. The P1 sensors are read in the background (`T:152`) only while the page is up. The radar is put in speed-and-range mode only while the rover stands still (the change stops the motors for 1.5 s) and put back afterwards. Driving carries on underneath. Run only against the demo rover so far ⚠️ (`deck/perception.py`; added 2026-12-20) |
| H3f | A RECORDINGS page (the third press of Y or of the header button; a fourth returns to the dash; the user's request, 2026-12-23): the Deck records what the rover's sensors show and keeps the recordings itself, in `~/.local/share/rover-deck/recordings/`; nothing is stored on the rover or sent anywhere. **RB** (any driving page) or the page's RECORD key starts and stops one; a red lamp with the time shows in the header meanwhile; it stops by itself after 10 min or with under 200 MB of disk left. A recording holds every thermal, ToF, light and radar reading as received, and 10 times a second the speed and turn asked for, the gyro's `gz`, the heading and the battery (JSON lines, about 4 kB/s). The page lists LIVE VIEW and the recordings newest first (D-pad up and down, or a tap), plays the picked one (A, or PLAY; D-pad left and right 5 s; a tap on the timeline) as the thermal picture beside the ToF depth picture with the motion under them, and deletes it on two taps of DELETE within 3 s. The P1 sensors are read while the page is up or a recording runs. All disk work is on a thread of its own. Driving carries on underneath and nothing on the page moves the rover. Run only against the demo rover so far ⚠️ (`deck/recorder.py`, `deck/page_rec.py`, drills in `deck/test_rec.py`) |
| H3c | A BOOST button in the header (tap only): top speed ×1.7 while on (first ×1.5, a little weak), off at every start, never saved, spins unchanged (added 2026-12-18) |
| H3d | Engine sound: a synthesized V8 that follows the trigger and the speed sent; starts when the link comes up, stalls when it is lost or the app is in the background. BOOST is unmistakable: a bang on engage, supercharger whine, higher revs, the limiter, a blow-off when it ends. Overdrive shifts, hard spins squeal (no brake squeal or tonal chirp: they pinged, removed 2026-12-18); without BOOST the engine is at 80 % (toned down 2026-12-18). A tap on the header's bee turns the whole muscle-car sound off and on ("SOUND OFF" under the bee; the D-pad volume is kept; saved). A sound fault makes the app silent, never stops the driving (added 2026-12-18) |
| H4 | Stick positions, deadman state, commanded speed and turn rate |
| H5 | Last error text (for example "timeout") in plain words |

The v1 poll uses `T:130` once per second. Whether the ESP32 returns that JSON in the HTTP reply is **unverified** ⚠️. If it
does not, the screen shows link state from request success only and hides the battery figure until the serial or bridge path is used.

### Other controls (v1)

| Input | Action |
|---|---|
| X | Toggle IO4/IO5 lights |
| Y | Next page: dash, DATA, SCOPE, RECORDINGS, dash (replaced the OLED message, 2026-12-18; SCOPE added 2026-12-20, RECORDINGS 2026-12-23) |
| RB | A recording on and off, on every driving page (H3f, 2026-12-23). In Settings LB and RB step the address by 10 |
| D-pad | Up and down: engine sound volume (OFF, LOW, MED, LOUD, saved; 2026-12-18). Left and right: the rover's face on the JD eyes, AUTO (default) then the 22 emotes by hand (`T:154`, 2026-12-20; not saved). On the RECORDINGS page: up and down pick a row of the list, left and right move 5 s in the recording (H3f) |
| A | On the SCOPE page, held: the scan spin (S4). On the RECORDINGS page: play and pause (H3f) |
| Back (View) | Settings |
| Hold Start 1 s | Quit |

Touch (added 2026-12-18): tapping the STOP, Lights, OLED and Settings rows does the same as the button. A tap can never
make the rover move, except by switching the tracking spin on (S4a, 2026-12-20). Tried by hand on the Deck (2026-12-18).

### Settings (v1)

- Rover address, edited with the D-pad (four numbers, up/down changes, left/right moves). USB serial port as an alternative.
- Maximum speed and turn rate.
- By touch as well: tap a field to select it, its ends to step it, and SAVE or CANCEL.
- Saved to `~/.config/wave-rover/deck.json`.

### Later (not v1)

| Feature | Needs |
|---|---|
| Emotes on the D-pad | A rover face or emote channel ([goals](goals.md#emotes-owner-confirmed-2026-12-16)) |
| Camera view | The Orange Pi bridge and a video stream (about 1–3 Mbit/s) |
| LiDAR or map view | The bridge and server |
| Gyro aiming for a gimbal or sensor | A pan-tilt on the rover |
| Autonomy controls (start roam and collect, send home) | Server-side autonomy |
| Mission and trailer status | Hardware and server |

## 5. Architecture

```
Steam Deck (Rover Deck)
  UI thread:  gamepad, drawing                      reads controls, draws at 30–60 fps
  Link thread: the only writer to the rover          never blocks the UI
               motion first, then one poll or one-shot
  Signal thread: reads the Deck's own Wi-Fi signal   sends nothing
  Store thread: the Deck's recordings on disk        writes, lists, reads back, deletes; sends nothing
        |
        v   HTTP GET /js?json=...  (v1)   |   USB serial (bench)   |   Orange Pi bridge (later)
   ESP32 General Driver
```

- Reuses `core/wave_rover` (transports, command builders, `kinematics`) and `local/gamepad_map.py` (mapping, dead
  zone). It no longer uses `core`'s `Rover` class: its keep-alive thread was a second writer on a board that takes
  one connection at a time (2026-12-22).
- The code is split by job: `rover_deck.py` (app logic), `link.py`, `theme.py`, `widgets.py`, one `page_*.py` per
  page, `wifi_signal.py`, `demo.py`. See [the guide](../guides/rover-deck.md#inside-the-app).
- All network I/O runs on a worker thread. A dead link must never freeze the screen or the stop button.
- The transport is behind one interface so the Orange Pi bridge can replace HTTP later without changing the UI.

## 6. Tech choice

| Option | For | Against |
|---|---|---|
| **Python + pygame (recommended)** | Reuses the working code. Gamepad support built in. Runs on SteamOS and Windows. Fast to build | Plain look. Video needs extra work later |
| Godot 4 | Polished UI, native gamepad, easy export to Linux | A second language and engine. Rewrites the `core` logic, or needs a bridge to it |
| Web app (browser as a Steam shortcut) | Works on phones and PCs, the server can host it | The ESP32 probably blocks cross-origin requests. Needs the Orange Pi bridge first |

## 7. Packaging and install (level A)

- `deck/install.sh`: creates a virtual environment (SteamOS's system folders are read-only), installs `pygame-ce` and `pyserial`, writes a
  `.desktop` entry and icon so the app appears in Steam's **Add a Non-Steam Game** list.
- Steam steps (once): Desktop Mode, Games, Add a Non-Steam Game, tick Rover Deck, set the controller layout to **Gamepad**.
- Artwork (grid, hero, logo, icon) is added by hand or from SteamGridDB, as for any non-Steam game.
- No auto-update in v1: `git pull` and rerun the installer.

## 8. Testing

| Test | How |
|---|---|
| Mapping and safety logic | Unit tests (the existing ones plus new): `deck/test_deck.py`, `deck/test_link.py` for the link (order on the wire, blips, outages, reopening, signal), and `deck/test_rec.py` for the recordings |
| UI layout | A `--demo` mode with a fake transport and simulated sticks, rendered to PNG without a display |
| Real pad on the Deck | `--probe` and a checklist on the Deck: does Steam Input expose a gamepad, are axis numbers right |
| Real rover | Bench test over USB with wheels up, then WiFi in the router's room (Wi-Fi range is unknown, [open question 24](../ai-context/open-questions.md)) |
| Failure drills | Pull power from the router, switch off the pad, kill the app: the rover must stop each time |

## 9. Out of scope for v1

Autonomy, video, maps, multiple rovers, remote (off-LAN) control, firmware flashing from the app.

## 10. Risks and unknowns ⚠️

- Steam Input in Desktop Mode may hide the gamepad. Fixed by launching as a non-Steam game with a gamepad layout (unconfirmed on your Deck).
- `T:130` over HTTP may not return the feedback JSON.
- HTTP polling over Wi-Fi adds latency (not measured). The default speed cap is low for that reason.
- Open-loop speed: the numbers on screen are approximate.
- Monitoring features (camera) added later need the consent design in [goals.md](goals.md).

## 11. Decisions for you

1. **Distribution:** start with level A (non-Steam shortcut), and decide on B and C later? (Recommended.)
2. **Tech:** Python and pygame for v1? (Recommended.)
3. **First link:** direct HTTP to the ESP32 for v1, or wait for the Orange Pi bridge so battery and video come for free?
4. **Name:** "Rover Deck" as the working name.
5. **Licence for the app:** decided 2026-12-28: MIT, like the rest of the project's own code.
6. **Anything missing from v1?** For example an on-screen e-stop, a lights slider, or a "go home" button.

## 12. Milestones

1. Spec approved.
2. App skeleton with demo mode, status screen, driving and safety (S1–S6).
3. Installer and Steam shortcut. Test on the Deck with the rover on the bench.
4. Real-floor test in the router's room. Update docs with what was verified.
5. Later: emotes, video, bridge.
