# Drive the rover with a Steam Deck

> The full-screen app is the main route: [Rover Deck](rover-deck.md). This page covers the simpler terminal script.

Script: [`local/teleop_gamepad.py`](../../local/teleop_gamepad.py). The mapping logic and the safety rules are tested on a PC
with a simulated pad (2026-12-16). **Not yet tried on a real Deck or rover** ⚠️.

## Controls

| Input | Action |
|---|---|
| Hold **RB** | Deadman. The rover only moves while RB is held |
| Left stick up/down | Forward / back |
| Right stick left/right | Turn |
| **RT** | Speed: 35 % at rest, 100 % fully pressed (full speed is `--linear`, default 0.3 m/s) |
| **X** | Toggle the IO4/IO5 lights (`T:132`). Does nothing on the project firmware from 2026-12-22: the [motor card](../subsystems/drivetrain/motor-card.md) uses those pins |
| **Y** | Show "Deck connected" on the OLED |
| **Start** | Stop and quit |

Reserved for later: D-pad and the Deck's back buttons for emotes, gyro for aiming a gimbal or sensor.

Safety: releasing RB, losing the controller, losing WiFi or quitting all stop the rover. At start the script shortens the firmware
heartbeat (`T:136`) to 1000 ms, so the motors also stop if the script or the link dies. The script refuses heartbeat values
outside 200–3000 ms (a value of 0 or less disables the firmware failsafe, defect F1). Speed is open loop: no encoders, so
the m/s figures are approximate.

## Setup on the Deck

1. Hold the power button, choose **Switch to Desktop**, and open Konsole.
2. Get the repo onto the Deck (`git clone`, or copy the folder).
3. SteamOS's system folders are read-only, so use a virtual environment:

```bash
cd WaveshareWaveRover25376
python -m venv .venv
.venv/bin/pip install -r local/requirements-gamepad.txt
```

4. Check what the script sees:

```bash
.venv/bin/python local/teleop_gamepad.py --probe
```

If it reports **0 controllers**, Steam is presenting the Deck's controls as a keyboard and mouse. Add Konsole (or a shortcut that
runs the script) as a **non-Steam game**, give it a **Gamepad** controller layout, and launch it from there. This is how Steam
Input normally works, but I have not confirmed it on your Deck ⚠️. The script reads button and axis numbers from SDL's
controller database when SDL knows the pad (it prints "SDL mapping"), so the numbers in `LAYOUTS` are only a fallback. The
Deck's own controls are not numbered like an Xbox pad (R1 is button 10, verified 2026-12-18; see
[rover-deck.md](rover-deck.md)).

5. Drive:

```bash
.venv/bin/python local/teleop_gamepad.py --http <rover-ip>
```

## Connecting

| Option | How | Notes |
|---|---|---|
| **WiFi to the rover's own AP** | Join the rover's access point, use `--http 192.168.4.1` | Simplest, but the Deck then has no home WiFi or internet while connected (one radio) |
| **Rover on your home WiFi** | Set the rover's STA credentials once (`T:404`, builder `wifi_apsta` in `core`), then use the rover's IP on your network | Best for daily use. Find the IP from your router. The stock OLED may also show it ⚠️ unverified |
| **USB-C cable** | Plug the Deck into the driver board's ESP32 USB-C, the one nearest the TF slot (CP2102), use `--serial /dev/ttyUSB0` | Good for first tests on the bench. Wheels off the ground |
| **Through the Orange Pi bridge** | Planned: the Zero's bridge and server ([architecture](../project/architecture.md)) | Not built yet. Needed for video and server-side autonomy |

Wi-Fi range from inside the house is **unknown** ([open question 24](../ai-context/open-questions.md)). The first drive test should
stay in the same room as the router.

## Next steps

- Show the rover's camera or LiDAR view on the Deck's screen (needs the bridge and a viewer).
- Emotes on the D-pad once the rover has a face ([goals](../project/goals.md#emotes-owner-confirmed-2026-12-16)).
- Switch the Deck to drive through the server so the same controls work for teleop on top of autonomy.
