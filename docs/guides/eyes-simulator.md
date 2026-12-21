# Eyes simulator (JD RGB Eyes emote engine on the PC)

`firmware/eyes_sim/` runs the firmware's emote engine on the PC and shows what the 18 LEDs would be told to show. The
engine file, `firmware/wave_rover/eyes_emote.h`, is compiled unchanged: it is plain C++ with no Arduino calls. The
harness applies the same rounding to 8 levels and the same limit of 8 LED writes per 40 ms step as
`eyes_emote_ctrl.h` does on the ESP32.

Needs a C++ compiler (Visual Studio Build Tools, g++ or clang++; found the same way as the
[OLED simulator](oled-simulator.md)) and Pillow for the pictures.

| Command | Result |
|---|---|
| `python firmware/eyes_sim/eyes_sim.py sheet` | `out/emotes.png`: one row per emote, frames 0.32 s apart |
| `python firmware/eyes_sim/eyes_sim.py gif happy` | `out/happy.gif`: one emote for 12 s (`--seconds`, `--seed`; a name or 1–20) |
| `python firmware/eyes_sim/eyes_sim.py gif cycle` | All 22 in turn, 4 s each: shows the blends |
| `python firmware/eyes_sim/eyes_sim.py gif tour` | Auto emote through a scripted day (12 minutes, a large file) |
| `python firmware/eyes_sim/eyes_sim.py gif alarmed --seconds 8` | The flashing red crosses shown while the rover is picked up |
| `python firmware/eyes_sim/eyes_sim.py gif sparkle --seconds 8` | The golden sparkle that goes with the light flashes |
| `python firmware/eyes_sim/eyes_sim.py timeline` | Which emote auto picks in that day, when and why, and each light flash it fires |
| `python firmware/eyes_sim/eyes_sim.py flashes` | The eight light-flash patterns for the AS7341 board's white LEDs: LED current at each 40 ms step |
| `python firmware/eyes_sim/eyes_sim.py stats` | Per emote: LED writes per second, bus share, distinct frames, repeated 2 s windows |
| `python firmware/eyes_sim/test_eyes.py` | The checks (names match firmware, simulator and `core`; bus budget; no loops; blends; auto triggers) |

The scripted day (`tour` in `eyes_sim.cpp`): idle, cruising, flat out, reversing, spinning, one bump, three bumps,
turned by hand, shaken, upside down, link lost while driving, pushing against a wall, a warm body, radar presence, low
battery, tipped over, then left alone until it sleeps, driven again, and at the end picked up (714 s), held and set down
(720.3 s).

## Limits

- It shows LED **levels**. Colour and brightness on a screen are only a guide: the unit's level-to-brightness curve is
  not measured, and the LEDs shine through the hood's printed skin.
- The simulator feeds the engine clean, made-up inputs. Real IMU vibration while driving, and the thresholds for a
  bump or being picked up, have to be tuned on the rover.
- I²C time is estimated (0.3 ms per LED write at 100 kHz), not modelled.
