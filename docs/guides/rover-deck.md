# Rover Deck: the Steam Deck app

Full-screen controller app for the WAVE ROVER. Spec: [deck-app-spec.md](../project/deck-app-spec.md). Code:
[`deck/rover_deck.py`](../../deck/rover_deck.py). It reuses `core/wave_rover` and the mapping in `local/gamepad_map.py`.

**Status (2026-12-16):** v1 built. Tested on a Windows PC with a simulated pad and a fake rover (8 safety drills pass,
screens rendered headless). **Not yet run on a real Deck or real rover** ⚠️.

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

## Use

| Input | Action |
|---|---|
| Hold **RB** | Drive (deadman) |
| Left stick | Forward / back |
| Right stick | Turn |
| **RT** | Speed, 35 % to 100 % of the maximum |
| **B** | STOP. Release and press RB again to drive |
| **X** | Lights |
| **Y** | OLED message "Deck connected" |
| **View** (Back) | Settings: rover address, maximum speed and turn rate. D-pad to edit, A saves, B cancels |
| Hold **Start** 1 s | Quit |

Screens: the main screen shows link state, battery, roll, pitch, board temperature, stick positions and commanded speed.
The first launch shows a "wheels off the ground" warning. Settings are saved in `~/.config/wave-rover/deck.json`.

## Safety behaviour

- The firmware heartbeat is set to 1 s on connect, and again whenever the link returns.
- The rover stops when RB is released, the controller disconnects, the app loses focus (for example the Steam overlay), the
  link fails, or the app quits.
- While the screen says NO LINK, driving input is ignored.
- Speeds are open loop (no encoders), so the numbers are approximate.

## Try it without hardware

```bash
python deck/rover_deck.py --demo --windowed            # fake rover and fake pad
python deck/rover_deck.py --demo --shot out.png --scenario settings    # render one screen headless
python deck/test_deck.py                               # safety drills
```

## Known unknowns ⚠️

- Whether Steam presents the Deck as a gamepad to a non-Steam shortcut with the Gamepad layout (expected, unconfirmed). If the
  screen says NO CONTROLLER, run `python local/teleop_gamepad.py --probe` to see what is visible.
- Axis and button numbers (`linux` layout in `local/gamepad_map.py`) are unconfirmed on the Deck.
- `T:130` over HTTP: from the v0.9 source, `/js` runs the command and returns the feedback frame (roll, pitch, yaw, `v`) as
  the HTTP body, so the battery should show. Not yet seen on a real rover. If it doesn't, the battery shows "no battery
  data yet" while the link still shows OK.
- **Board temperature will show "--"**: v0.9 does not send `temp` in the base feedback (`ugv_advance.h:398`).
- Wi-Fi range is unknown ([open question 24](../ai-context/open-questions.md)). Test in the router's room first.

## Releasing on Steam later

The non-Steam shortcut is level A. Packaging (Flatpak or AppImage) and a Steam store listing are levels B and C in the spec.
Only you can set up the Steamworks account, fee and store page.
