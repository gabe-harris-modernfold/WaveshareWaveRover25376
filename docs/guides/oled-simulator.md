# OLED simulator

Prototype animations and new screens for the driver board's 0.91" SSD1306 OLED (128 × 32, I²C 0x3C) on the PC,
before flashing. Code: [`firmware/oled_sim/`](../../firmware/oled_sim/).

## How it works

The simulator compiles the **same C++ the board runs** for the PC:

| Part | Source |
|---|---|
| Graphics and driver | The real Adafruit_GFX 2.0.1 and Adafruit_SSD1306 2.5.18 from `firmware/.arduino` (the versions the firmware builds with) |
| Firmware OLED code | `firmware/wave_rover/oled_ctrl.h`, unmodified: `display`, `init_oled()`, `oled_update()`, `oledCtrl()`, `setOledDefault()` |
| Display controller | An emulated SSD1306 (`host/ssd1306_chip.cpp`) that decodes the driver's I²C byte stream: GDDRAM, addressing modes, remap, start line, contrast, invert, display on/off, hardware scroll |
| Arduino core | A small host shim (`host/`): `String`, `Print`, `Serial`, `Wire`, `millis()`/`delay()` on a virtual clock |

Every I²C transaction advances the virtual clock by its bus time at the driver's 400 kHz, so the viewer shows the frame rate and
**I²C bus load** you would get on the board. One full `display()` is about 520 bytes on the wire, roughly 12–13 ms, so
30 fps uses close to 40 % of the bus. That bus also carries the INA219 and the IMU.

Scenes (`firmware/oled_sim/scenes/*.h`) are ordinary sketch code that uses the global `display` and the firmware's globals
(`loadVoltage_V`, `current_mA`, `icm_roll`, `icm_pitch`, `icm_yaw`). The simulator-only part of each file (scene registration,
knobs) sits in `#ifdef OLED_SIM`. The scenes were checked by compiling them into a scratch copy of the real sketch with
the ESP32 toolchain.

## Requirements

- `firmware\tools\setup.ps1` already run: it installs the Adafruit libraries the simulator compiles.
- A C++17 compiler: Visual Studio Build Tools with the C++ workload (found automatically through `vswhere`), or `g++`/`clang++` on PATH.
- Python 3.10+ with Pillow (`pip install pillow`); Tk ships with Python.

The first run builds `firmware/oled_sim/build/oled_sim.exe` (git-ignored). It rebuilds when a scene, the shim, `oled_ctrl.h`
or a library changes.

## Run it

From the repo root:

```powershell
python firmware/oled_sim/oled_sim.py
```

```powershell
python firmware/oled_sim/oled_sim.py view --scene eyes --scale 6 --color white
```

The viewer shows the panel with its pixel grid, the simulated time, fps, I²C load and contrast, a slider for every knob
and the scene's `Serial` output. Keys: **Space** pause (freezes simulated time), **R** restart, **S** save PNG.
**Record GIF** captures frames with their simulated timing. Captures go to `firmware/oled_sim/captures/` (git-ignored).

Headless, for quick checks, CI or documentation images:

```powershell
python firmware/oled_sim/oled_sim.py render battery --set voltage=9.6 --set current=850 --ascii
```

```powershell
python firmware/oled_sim/oled_sim.py render eyes --duration 4000 --gif eyes.gif --scale 3
```

`render` runs on the virtual clock as fast as the PC allows. `--at MS` picks a frame, `--png` writes it, and `--seed N` changes
the `random()` sequence (the default is fixed, so renders are reproducible). `list` prints the scenes and knobs, and
`build --clean` forces a rebuild.

## Scenes

| Scene | What it shows |
|---|---|
| `stock_boot` | The stock v0.9 boot screens, replayed with `oled_ctrl.h`, then the idle voltage line |
| `stock_oled_cmd` | What `{"T":3,"lineNum":n,"Text":"…"}` and `{"T":-3}` do (firmware `oledCtrl`, `setOledDefault`) |
| `eyes` | Robot eyes that blink, glance and show four moods (knob `mood`) |
| `battery` | Battery gauge: icon, voltage, percent, current, low-battery blink (knobs `voltage`, `current`) |
| `attitude` | Artificial horizon and roll/pitch/yaw readout with a tilt warning (knobs `roll`, `pitch`, `yaw`) |
| `hw_scroll` | The SSD1306's own hardware scroll: right, left, diagonal |

Notes on the new scenes:

- **Battery percent** is linear from 9.0 V (UPS cutoff) to 12.6 V (full), per [power](../subsystems/power/README.md). ⚠️ Li-ion discharge is not linear and the voltage sags under motor load, so the percentage is only a rough guide.
- **Attitude:** ⚠️ the sign convention of the stock roll/pitch is not checked on hardware (there are constants to flip it). The 30° tilt warning is an example threshold, not a measured limit. Yaw is unreliable on this robot ([known issues](../known-issues.md)).

What the `stock_boot` replay shows about the stock firmware:

- Text lines longer than 21 characters wrap, and anything past the 4th text row falls off the 32-pixel panel. Examples are `ServoCtrl init UART2TTL...` and `Reset joint torque to ST_TORQUE_MAX`.
- The bus-servo line shows `Bus servos: ` with nothing after it on a WAVE ROVER (defect F9 in the [firmware review](../subsystems/firmware/README.md#defects-found-by-source-review-v09-and-upstream)).
- ⚠️ The pauses between boot steps are guesses. Only the 1200 ms and 500 ms `delay()`s are in the source. The WiFi lines and MAC address are examples.

## Write a new screen

1. Create `firmware/oled_sim/scenes/<name>.h`. It is picked up automatically.
2. Write the screen as a **non-blocking** function called from `loop()`. Check `millis()` and return early until the next frame is due. The firmware `loop()` also handles serial commands and the 3 s motion heartbeat, so a `delay()`-based animation would stall them.
3. Register it for the simulator:

   ```cpp
   void oledMyScreenTick() {
     static unsigned long last = 0;
     if (millis() - last < 50) return; // 20 fps
     last = millis();
     display.clearDisplay();
     // ... Adafruit_GFX drawing on `display`, reading loadVoltage_V, icm_roll, ...
     display.display();
   }

   #ifdef OLED_SIM
   int myLevel = 0;                                        // a sim-only knob target
   OLED_SIM_KNOB(my_screen, level, myLevel, 0, 10, 5, "");  // slider shown for this scene
   static void myScreenSetup() {}
   OLED_SIM_SCENE(my_screen, "What it shows", myScreenSetup, oledMyScreenTick);
   #endif
   ```

4. Run the viewer and pick the scene. The simulator calls the firmware's `init_oled()` before the scene's setup, as `setup()` does.

To put a screen on the robot, `#include` the scene file in `firmware/wave_rover/wave_rover.ino` after `ugv_config.h`, which
declares `icm_*`. Call its tick from `loop()`, then build and flash with `firmware/tools/`. Stock `oledInfoUpdate()` redraws
the 4 text lines every 10 s while `screenDefaultMode` is true. Gate it, or set `screenDefaultMode = false`, so the two do not
fight. Record the change in `firmware/wave_rover/CHANGES.md`.

## Limits

- It emulates the display path only. Other firmware (WiFi, IMU, motors) does not run; their values come from the knobs.
- Timing is modelled, not measured: I²C bit time at the driver's clock plus an estimated 60 µs per transaction, and a nominal
  200 µs per empty `loop()` pass. The ESP32's real loop is slower while it serves commands, the web UI and the IMU. ⚠️
- Hardware scroll speed comes from the datasheet's nominal oscillator (about 370 kHz), so on a real panel it may run a little faster or slower. ⚠️
- Brightness from the contrast register is a visual approximation, and the pixel colour is an assumption (0.91" modules are usually white).
- Not emulated: SSD1306B fade/blink (`0x23`) and zoom (`0xD6`). Display offset and start-line behaviour are only checked with the
  stock init sequence.
