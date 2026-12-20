# EZ-Robot JD RGB Eyes (emote display, owned and wired)

A small 3.3 V I²C display of two 3 × 3 RGB LED matrices. It is a display, not a sensor. It is proposed as an emote channel
for the rover's "face" ([goals](../../project/goals.md#emotes-owner-confirmed-2026-12-16), BOM upgrade #19).

**Status:** owned and wired on the **ESP32 I²C bus** through the driver board's P1 header, on a Dupont splitter shared
with the OLED and the SEN0628 ToF (owner, 2026-12-19). It ACKs at 0x50 in the ESP32 bus scan (2026-12-19), and shows the first emote correctly (`{"T":147,"e":1}`, happy: a clean ^ ^, owner 2026-12-19, no NACKs). Not mounted, and the stock firmware never drives it. Every figure below comes from Synthiam and EZ-Robot published documentation (pasted by the owner on 2026-12-16),
not from a measurement of a unit ⚠️.

Sources:
- [Synthiam: RGB Eyes reference design](https://synthiam.com/Support/robot-hardware/rgb-eyes)
- [Synthiam: RGB Eyes Animator skill](https://synthiam.com/Support/Skills/I2c/Rgb-Eyes-Animator?id=23474)
- [Synthiam forum: reading RGB values from JD eyes](https://synthiam.com/Community/Questions/Is-it-possible-to-Read-the-RGB-values-from-JD-eyes-19334) (firmware excerpt)
- [EZ-Robot 18 RGB LED Block](https://www.ez-robot.com/store/p52/18-rgb-led-block.html)
- [EZ-B v4 datasheet](https://www.ez-robot.com/uploads/1/2/6/9/126941806/ez-bv4_datasheet.pdf)

## Mechanical

| Assembly | Width × length × height | Mass |
|---|---:|---:|
| RGB Eyes reference-design board | 65.8 × 33.0 × 9.4 mm | 8 g |
| Housed 18 RGB LED Block | 80 × 45 × 23 mm | 36 g |

The board and the housed block use the same type of electronics, but the sizes are not interchangeable. The sources give
no mounting-hole centres or diameters, PCB thickness, LED pitch or eye-centre spacing.

### The owned unit (owner photos and calipers, 2026-12-19)

The owned unit is the **bare board**: EZ-Robot "Revolution Eyes" (silkscreen "ezrobot", "Revolution", "Eyes").

| Item | Value | Source |
|---|---|---|
| Outline | **66 × 33 mm** | owner calipers |
| Mounting holes | **4 × Ø5.0**, one in each corner, plated | owner calipers |
| Hole centres | about 3.3 mm in from each edge (±29.7, ±13.2 from the board centre) ⚠️ | front photo, not measured |
| Front | 18 × 3528 RGB LEDs in two 3 × 3 grids, PIC16F1937 (TQFP-44) in the middle, 6-pad PROG row at the top edge | front photo |
| Eye centres / LED pitch | about ±19.5 mm from the centre (≈ 39 apart), LEDs about 7.7 mm apart both ways ⚠️ | front photo |
| Back | Flat apart from the cable connector (through-hole pads GND, VCC, SDA, SCL at the bottom edge's centre, 3.6 mm in) | back photo |
| Connector | 4-pin JST-PH-style housing on the back, plug entering from the side: the cable leaves parallel to the board. **Allow about 18 mm for the connector and cable** (owner) | back photo, owner |
| Thickness | PCB plus LEDs about 3.5 mm ⚠️ (standard 1.6 PCB, 1.9 LED). The published 9.4 mm likely includes the connector | estimate |

**Hood mount (CAD, 2026-12-19):** the board sits under the shell, upright (connector edge down), inside a bump on the
box hood's nose slope. The bump is part of the hood, not a separate cover. Its face stands 14 mm proud of the slope, and its
sides taper at 45° down into the slope (and, at the top, down onto the lid). It is hollow with 1.2 mm walls. The board
goes in from inside the hood, LEDs first, and four M3 screws through its Ø5 holes hold it to bosses hanging from the
face: M3 × 9 in the two upper holes (7.4 mm of thread; M3 × 8 also fits) and M3 × 5 in the two lower ones (3.4 mm),
which sit beside the roof-screw driver paths. The face sits 9.9 mm out from the board's back to give the upper screws
that thread, and the board's bottom edge is 22 mm up the slope so the lower pilots clear the driver paths (owner,
2026-12-20: bosses 1 mm taller). Between the LEDs and
the face the bump is solid, with a light tunnel up to each LED. There are no LED holes: each tunnel ends 0.6 mm under
the face, so the eyes glow through the shell, each LED as its own square (owner's choice). A light filament colour will
read best ⚠️ (untested). The connector and cable drop into the hood.
Sleeves carry the two front roof-screw driver paths through the bump's lower corners.

Why a bump rather than a flush slope: the board needs about 5.5 mm under the skin, and the battery holder's USB-A port is
only 2.8 mm under it. Model: `cad/wave_rover_cad/hood_sensors.py`, sizes in `params.HoodSensors`.

## Electrical and optical

| Parameter | Specification |
|---|---|
| Supply | 3.2–3.4 V DC, 3.3 V nominal |
| I/O | Listed as 5 V tolerant. That is not a 5 V supply rating: power it from 3.3 V and use 3.3 V bus pull-ups |
| Layout | Two 3 × 3 matrices, 9 RGB packages per eye, 18 in total |
| LED | 3528 common-anode RGB, listed part `PLCC4RGBCT-CA` |
| Controller | Microchip PIC16F1937, firmware PWM for brightness |
| Colour | 8 levels per channel (0–7), 512 combinations per LED including off |

Published current (at 3.3 V). All-white is the highest published test state, not a guaranteed maximum or a measured
start-up peak.

| Display state | Current | Power |
|---|---:|---:|
| All off | 6.0 mA | 19.8 mW |
| All blue | 8.4 mA | 27.7 mW |
| All green | 8.2 mA | 27.1 mW |
| All red | 12.0 mA | 39.6 mW |
| All white | 14.6 mA | 48.2 mW |

## I²C

| Parameter | Specification |
|---|---|
| Default address | `0x50` as a 7-bit address (Arduino `Wire`); `0xA0` in Synthiam's 8-bit write notation |
| Connector | 4-pin JST-PH, 2.0 mm pitch. EZ-B header order: GND, 3.3 V, SDA, SCL |
| Speed | Start at 100 kHz (the EZ-B v4 default). The module's own speed rating is not published ⚠️ |
| Direction | Write-only. No colour readback, so keep a copy of the last values sent if you want to fade |

### Per-LED write

Two payload bytes in one write (from the firmware excerpt in the Synthiam forum). LED index 0–17, channel values 0–7.

| Byte | Bits [7:0] | Encoding |
|---|---|---|
| 0 | `IIIII RRR` | `(index << 3) \| red` |
| 1 | `0GGG 0BBB` | `(green << 4) \| blue` |

For LED 0: red `07 00`, green `00 70`, blue `00 07`, white `07 77`, off `00 00`. These are payload bytes, and the target
address (`0x50`) is passed separately. **Do not write to index 30 in a pixel test:** it runs the command that changes the
I²C address in non-volatile memory.

## Fit with the WAVE ROVER

- **Bus (decided 2026-12-19): ESP32 bus, GPIO 32/33, P1 header, default address 0x50.** That avoids the clash with
  HUSKYLENS 2, which is fixed at 0x50 on Pi I²C bus 3. The ESP32 bus now holds 0x0C, 0x30 (SEN0628), 0x3C (OLED), 0x42,
  0x50 (eyes), 0x6B and 0x77: no clash. Drawing faces needs a firmware change. Leave the address alone: the change is
  written to non-volatile memory and the procedure is not documented here.
- **Bus sharing:** see [controller § P1 header](../controller/README.md#p1-expansion-header-what-is-plugged-in-owner-2026-12-19)
  for the pull-up total and `loop()` timing with the OLED and ToF on the same 100 kHz bus. An 18-LED update is 18
  two-byte writes, about 5 ms: update the eyes only when the emote changes, not every loop.
- **Never `i2c-1` from the Pi** (see the project rules): that is the ESP32's bus.
- **Power:** 3.3 V, about 15 mA at most, from P1's 3.3 V pin (the same rail as the bus pull-ups).
- **Emote split:** the server picks the emotional state, and the robot draws it locally from a small state code, so the
  face still animates if Wi-Fi drops ([goals](../../project/goals.md#emotes-owner-confirmed-2026-12-16)).
- **Versus the K10:** the owned K10 already has a 2.8" screen, speaker and 3 RGB LEDs ([K10](unihiker-k10.md)). The eyes
  are smaller, lighter (8 g) and need no extra computer, but they only give coloured pixels.

## Firmware (project build, 2026-12-19)

`firmware/wave_rover/tof_eyes.h`: `{"T":147,"e":n}` draws emote n, `{"T":148,"i":…,"r":…,"g":…,"b":…}` sets one LED
([command set](../communication/json-command-set.md)). The driver refuses any index above 17.

Emotes are 3 × 3 masks for the left eye, mirrored for the right: 0 off, 1 happy (^ arch, warm yellow), 2 sad (bottom
row and centre, blue), 3 angry (brows slanting to the centre, red), 4 surprised (white ring), 5 calm (full, soft cyan).
They assume LEDs 0–8 are the left eye and 9–17 the right, row-major from the top-left as seen from the front.
**Partly confirmed on the unit (owner, 2026-12-19):** the happy emote shows a clean ^ ^ on both eyes, so each eye is
row-major with row 0 at the top. Not yet confirmed: which eye holds 0–8, and left/right order within an eye (happy is
symmetric, so it can't show either). Check with the angry emote (`{"T":147,"e":3}`: brows should slant down toward the
nose) or light LED 0 alone with `T:148`.

**Custom frames and animations (`{"T":153}`, 2026-12-19).** The client sends its own faces instead of picking a
built-in emote. A frame is a string of octal digits, three per LED in r g b order (each 0–7):

- 27 digits: the left eye's 9 LEDs, row-major from the top-left, mirrored onto the right eye like the built-in emotes.
- 54 digits: all 18 LEDs by index (0–8 left eye, 9–17 right eye). Use this when both eyes must move the same way, for
  example pupils looking left.

`{"T":153,"p":"…"}` draws one frame. The driver remembers what each LED shows and writes only the ones that change
(`"f":1` rewrites all 18). On the unit a full 18-LED frame took 19 ms round trip, and repeating the same frame wrote
nothing (`"w":0`). `{"T":153,"a":[…],"ms":400,"n":0}` plays up to 8 frames in the background from `loop()`, so the
serial link and the motors carry on; `n` = 0 loops until the next eyes command. A four-frame look-left/centre/right
animation is 258 bytes on the wire. Bad requests get `{"T":1008,"ok":0,"err":"…"}` and change nothing. The custom
frames inherit the unchecked eye-order assumption above ⚠️.

## Measure on the unit before relying on it

- **Mechanical fit:** outline, hole Ø and connector allowance are measured (above). Still to take with calipers: the
  hole centres from one PCB corner, both eye centres, and the height off the back with the plug in.
- **Electrical load:** measure current in series with the 3.3 V supply with all pixels off, then all 18 white. Check the
  start-up peak separately if sizing a shared regulator.
- **Pixel map:** light one index at a time and record its row and column as seen from the front. That gives a reliable
  lookup table for animations without guessing how the firmware numbers the two eyes.

## Open questions

- Exact hole centres, eye spacing and connector height (CAD uses photo readings) ⚠️
