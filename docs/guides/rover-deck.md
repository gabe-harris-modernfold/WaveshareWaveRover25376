# Rover Deck: the Steam Deck app

Full-screen controller app for the WAVE ROVER. Spec: [deck-app-spec.md](../project/deck-app-spec.md). Code:
[`deck/rover_deck.py`](../../deck/rover_deck.py). It reuses `core/wave_rover` and the mapping in `local/gamepad_map.py`.

**Status (2026-12-18):** installed and running on a real Steam Deck (SteamOS, Python 3.14, Desktop Mode) with the Deck's
own controls. All 27 safety drills and mapping tests pass on the Deck and on Windows. **Connected to the real rover over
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
as `ST:<ip>`. Give the rover a fixed address (DHCP reservation) in your router so Settings stays right. If the join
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
  now use **pygame-ce** (same `import pygame`) and add **pyserial** for the USB link.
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

To update, `git pull` and run the installer again.

The installer also writes `~/.local/share/applications/rover-deck.desktop`. For an icon on the Desktop Mode desktop, copy
it to `~/Desktop/` and make it executable (`chmod +x`); the first launch asks whether to run it.

## Use

There is one way to drive (until 2026-12-18 there were two, a two-stick RB mode and a one-hand mode, chosen in
Settings; they behaved slightly differently, so they were merged). A trigger is the throttle and the deadman, and a stick
only points the way:

| Input | Action |
|---|---|
| Squeeze **LT** or **RT** (L2 / R2) | Go. Harder is faster: the first touch asks for just enough to turn the wheels (0.08 m/s, or a 1.3 rad/s spin), rising to the maximum fully squeezed |
| Left stick | Point the way: up forward, down back, left/right spin on the spot, diagonals curve. How far you push doesn't matter. Within 25° of straight it snaps to exactly straight (or exactly a spin) |
| Right stick (optional) | Steer. Pushed more than 30 % sideways, it takes over the turn and the left stick only gives forward or back, so you can drive two-handed: left thumb forward, right thumb steers, finger on a trigger |
| Let go of the trigger | STOP |
| **B** | STOP. Let go of the trigger, then squeeze again to drive |
| **X** | Lights |
| **Y** | OLED message "Deck connected" |
| **View** (Back) | Settings: rover address, maximum speed and turn rate, connection (Wi-Fi or a USB serial port), power (cells or charger only). D-pad to edit, A saves, B cancels |
| Hold **Menu** (Start) 1 s | Quit |

**Spins need far more power than driving straight.** Spinning in place drags all four tyres sideways. At the old 2.5 rad/s
(0.156 m/s per wheel, about 18 % PWM, the same as driving straight at 0.15 m/s) the wheels turned in the air but the
rover would not spin on the floor, and 6.0 rad/s (about 44 %) was still weak on thin carpet (2026-12-18). The defaults
were doubled to 0.30 m/s (about 35 %) and 12.0 rad/s (about 88 %); 12.0 spun too hard, so the spin default is 9.0 rad/s (about 66 %). Settings → Max turn rate goes up to 13.5 rad/s (full
power) in 0.5 steps, so tune it on your floor. On the 12.6 V charger with no cells it drove and spun on the floor
with only the cord connected (user report, 2026-12-18); the rail was not logged during the spins ⚠️.

Sticks centred also stops, and the screen says POINT A STICK. If a trigger is already squeezed when the app starts or
settings are saved, the screen says LET GO FIRST and nothing moves until it has been released once. LB and RB do nothing
while driving (in Settings they step the address by 10). On the Deck, Start is the **Menu** button (three lines). The
**…** button and the Steam button are not used.

The screen's two dials show the stick that points (POINT, which is the right stick's turn when that has taken over) and
the right stick (STEER). The readout under them is the commanded speed and turn rate, and the throttle in per cent.

**Touch.** The screen also answers taps, and a tap can never make the rover move (driving stays on the triggers):

| Tap | Does |
|---|---|
| **B / STOP**, **X / Lights**, **Y / OLED message**, **View / Settings** rows (marked ▸) | The same as the button |
| A settings field | Selects it. Its left end (−, ‹) steps down, its right end (+, ›) steps up; the middle of Connection or Power steps to the next choice |
| **SAVE** / **CANCEL** in Settings | Save and reconnect / cancel |
| The black button on the first-run warning | Clears it |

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
measure. Green still means go or OK and red still means stop or fault. The colours are named at the top of
`rover_deck.py` (`YEL`, `BLK`, …).

The attitude indicator assumes the firmware's `r` is positive with the left side down and `p` positive nose up, the
opposite of REP-103 (six-face check, 2026-12-18), so it tilts like an aircraft's: drop the rover's left side and the
horizon's right end goes down. Not yet checked by tipping the rover by hand ⚠️.

Screens: the main screen shows link state, battery, roll, pitch, board temperature, stick positions and commanded speed.
The first launch shows a "wheels off the ground" warning. Settings are saved in `~/.config/wave-rover/deck.json`.

## Safety behaviour

- The firmware heartbeat is set to 1 s on connect, and again whenever the link returns.
- The rover stops when the trigger is released, the controller disconnects, the app loses focus (for example the Steam overlay), the
  link fails, or the app quits.
- While the screen says NO LINK, driving input is ignored.
- Speeds are open loop (no encoders), so the numbers are approximate.

## Try it without hardware

```bash
python deck/rover_deck.py --demo --windowed            # fake rover and fake pad
python deck/rover_deck.py --demo --shot out.png --scenario settings    # render one screen headless (also: onehand, adapter, usbpower)
python deck/test_deck.py                               # safety drills
```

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
- Wi-Fi range is unknown ([open question 24](../ai-context/open-questions.md)). Test in the router's room first.

## Releasing on Steam later

The non-Steam shortcut is level A. Packaging (Flatpak or AppImage) and a Steam store listing are levels B and C in the spec.
Only you can set up the Steamworks account, fee and store page.
