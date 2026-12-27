# EZ-Robot JD RGB Eyes (emote display, owned and wired)

A small 3.3 V I²C display of two 3 × 3 RGB LED matrices. It is a display, not a sensor. It is proposed as an emote channel
for the rover's "face" ([goals](../../project/goals.md#emotes-owner-confirmed-2026-12-16), BOM upgrade #19).

**Status:** owned and wired on the **ESP32 I²C bus** through the driver board's P1 header, on a Dupont splitter shared
with the OLED and the SEN0628 ToF (owner, 2026-12-19). It ACKs at 0x50 in the ESP32 bus scan (2026-12-19), and shows the first emote correctly (`{"T":147,"e":1}`, happy: a clean ^ ^, owner 2026-12-19, no NACKs). Not mounted, and the stock firmware never drives it. The project firmware has an [emote engine](#emote-engine-animated-emotes-2026-12-20) with 22 animated emotes (all flashed 2026-12-20). Every figure below comes from Synthiam and EZ-Robot published documentation (pasted by the owner on 2026-12-16),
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
2026-12-20: bosses 1 mm taller). There are no
LED holes: the eyes glow through 0.6 mm of shell. Behind it each eye has one open 20 × 20 mm chamber, closed off from the
other eye. Until 2026-12-23 each LED had its own light tunnel; the owner had that 3 × 3 pit grid removed, so neighbouring
LEDs now blend ⚠️ (how well the emotes still read is untested). A sun hood stands 12 mm out round each eye, like a
monitor's: flat top, two cheeks, open below ([picture](../../../cad/print/hood/eye_shades.png)). A light filament colour will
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
  HUSKYLENS 2, which is fixed at 0x50 on the Zero's add-on I²C bus. The ESP32 bus now holds 0x0C, 0x30 (SEN0628), 0x3C (OLED), 0x42,
  0x50 (eyes), 0x6B and 0x77: no clash. Drawing faces needs a firmware change. Leave the address alone: the change is
  written to non-volatile memory and the procedure is not documented here.
- **Bus sharing:** see [controller § P1 header](../controller/README.md#p1-expansion-header-what-is-plugged-in-owner-2026-12-19)
  for the pull-up total and `loop()` timing with the OLED and ToF on the same 100 kHz bus. An 18-LED update is 18
  two-byte writes, about 5 ms: update the eyes only when the emote changes, not every loop.
- **Never header pins 3/5 (`pi-i2c1`) from the host** (see the project rules): that is the ESP32's bus.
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

## Emote engine: animated emotes (2026-12-20)

`firmware/wave_rover/eyes_emote.h` (the engine, plain C++) and `eyes_emote_ctrl.h` (timing, I²C, `{"T":154}`).
**Status: flashed and running on the unit (2026-12-20).** Checked over USB serial: the eyes ACK at 0x50, `T:154` reports
and sets emotes as described here, all 20 emotes were played for 2.5 s each with **0 NACKs**, and the `T:130` round
trip is the same with the engine off and with the busiest emote (median 63 ms both ways, 15 samples each). **The owner looked at the eyes on the unit and
said they look good (2026-12-20)**; no emote was singled out, so that is an overall verdict, not a check of each of the
20. Pictures in this repo come from the [PC simulator](../../guides/eyes-simulator.md). The auto-emote thresholds are
still first values to tune on the rover ⚠️. Two emotes came later the same day and are flashed too: *alarmed* (the
pick-up reaction, [below](#picked-up-and-set-down-2026-12-20), tried on the unit) and *sparkle* (the attention
moment that the light flashes now belong to, [below](#light-flashes-on-the-spectral-boards-leds-2026-12-20); played
by hand on the unit, the auto moment not yet seen there ⚠️).

**How it works.** An emote is a *pose*, not a list of frames: an eye shape (a brightness for each LED), two colours,
how much of a moving bright pupil there is, lid droop, breathing depth and rate, blink rate, and a weight for each of
13 effects (sparkle, orbit, sweep, heartbeat, tear, spiral, drain, flicker, zzz, ripple, wave, nodding off, alarm). A change
of emote blends every one of those values from the old pose to the new one, so any emote fades into any other and two
effects overlap while one fades out and the other in. About half of the changes also blink at the midpoint.

**Why it does not look repeated.** On top of the pose run parts with random timers that are not tied to each other:
gaze (jumps to random targets, eased by a spring, so the pupil slides between LEDs through brightness), blinks (normal,
slow, double), breathing whose rate drifts, each LED drifting between the pose's two colours, gestures (glance, look
around, squint, widen, wink, eye roll, nod, head tilt, swell), and morphs between the two or three shapes each emote
has. The engine is seeded from the ESP32's random generator at boot. Simulator, 300 s per emote: 0 to 1 % of 2 s
windows repeat exactly (the sleeping faces hold still now and then).

**Brightness.** The engine works in 0–1 and rounds to the 8 LED levels with hysteresis, so a value between two levels
does not chatter. Brightness carries the pupil's position, breathing, lids closing row by row, comet tails, waves and
fades. The level-to-brightness curve of the unit is not measured (`EMO_GAMMA` = 1.0, straight) ⚠️.

| # | Emote | What the eyes do | Auto shows it when |
|---|---|---|---|
| 1 | calm | Soft round cyan eye, pupil wandering, slow breathing | Idle, and part of the time while cruising |
| 2 | happy | Yellow smiling arches, a wave of light through them, the odd wink | Cruising; a warm body in view while stopped; idle fidget |
| 3 | excited | Wide, sparkling, yellow and magenta racing, fast blinks | Driving off after 20 s or more idle |
| 4 | love | Pink hearts beating lub-dub | A warm body appears after 20 s without one |
| 5 | curious | One eye wide, one narrowed, quick looks; the wide eye swaps sides | Radar presence appears; after being turned by hand or set down; idle fidget |
| 6 | thinking | Dim violet ring, a bright dot circling it and sometimes turning back | Idle fidget (for the server to use while it plans) |
| 7 | scanning | Green bar sweeping across both eyes, with pauses and double takes | Part of the time while cruising; idle fidget |
| 8 | focused | Narrow, a sharp bright pupil, a ripple going out | Driving with a warm body in view (the gaze follows it) |
| 9 | surprised | White rings, a flash and a ripple | Turned by hand on the floor; set down after being picked up; woken from sleep |
| 10 | startled | Flash, then orange, shaking, glancing everywhere | A jolt (bump) |
| 11 | wary | Amber slits, the pupil sliding from side to side | Four or more ToF pixels within 150 mm; tilted over 22°; reversing |
| 12 | frustrated | Slanted orange brows, deep fast breaths | Driving forward for 2 s with something within 150 mm |
| 13 | angry | Red under hard brows, flickering like embers | A third bump within about 10 s |
| 14 | sad | Dim blue, drooping, a tear running down | Link lost for more than 45 s |
| 15 | sleepy | Lids sinking then jerking open, slow blinks | Idle for 2 minutes |
| 16 | asleep | Closed eyes, deep slow breathing, a dim "z" drifting up | Idle for 5 minutes; at power-on for a second |
| 17 | dizzy | Two arcs spinning round each eye in opposite directions | Spinning on the spot for 3.5 s; shaken; upside down |
| 18 | tired | The eye drains row by row like a gauge, then pulses dim red | Battery under 10.5 V for 15 s (clears above 10.9 V) |
| 19 | confused | Mismatched amber and blue eyes looking different ways, glitching | **Link lost**: the heartbeat stopped the motors while driving |
| 20 | determined | Lowered brow, bright core, pulsing, trembling a little | Wheels over 75 % |
| 21 | alarmed | Red crosses (X) flashing at about 3 Hz: both together, the eyes in turn, or the two strokes in turn; a dim ember between flashes | **Picked up**: the whole time it is off the ground, over every other emote |
| 22 | sparkle | Wide golden eyes full of glitter that peaks white, a warm wave through them, the odd wink | **Now and then** (at least 2 min apart) while awake, stopped and content, and **only with somebody in view** (thermal camera): "sparkling for you". With the light flash |

**Auto emote (on at boot).** The rover picks the emote itself, from the PWM last sent to the wheels, the heartbeat,
the IMU (jolts, turning by hand, being picked up, tilt, upside down), the battery voltage, and, only while the background poller
(`T:152`) is reading them, the ToF, thermal array and radar. The Deck runs the poller only on its SCOPE page, so most
of the time the first four decide. While driving the eyes look into the turn; with a warm body or an obstacle in view
they look toward it (left/right of the two arrays is taken from the Deck's default flips, not checked on the rover ⚠️).
**ToF obstacle rule (from the unit, 2026-12-20).** With the ToF loose on the bench and the scene 550 mm away, raw rows
0–2 read the floor at 50–190 mm and rows 6–7 had stray pixels at 14–57 mm, so "nearest pixel in the middle rows" showed
*wary* all the time. The rule is now the fourth-nearest valid pixel in raw rows 3–5 (`EMO_TOF_ROW0`/`ROW1`). After the
change the rover showed *happy / sees you* (thermal: warmest pixel 28.2 °C against a 22.7 °C frame average) with one
4 s *wary / obstacle* in a minute, cause not identified ⚠️. The rows will need setting again once the ToF is mounted.

A standing emote changes only after the new one has lasted 0.3 s and the old one 1.2 s; passing emotes (startled,
surprised, love, the idle fidgets) play over it and hand back. This follows the
[goals](../../project/goals.md#emotes-owner-confirmed-2026-12-16) split: the rover's face keeps running with no link, and
a server can still set an emote with `T:154`.

**Switching it off.**

| Command | Effect |
|---|---|
| `{"T":154,"auto":0}` | Auto emote off: the emote shown stays (still animated) until one is asked for |
| `{"T":154,"e":2}` or `{"T":154,"name":"happy"}` | Show an emote. Auto off: it stays. Auto on: it holds for `"ms"` (default 6000, 0 = until changed), then auto carries on |
| `{"T":154,"auto":1}` | Auto emote on again (the boot default) |
| `{"T":154,"on":0}` / `{"on":1}` | Engine off and eyes dark / on again |
| `{"T":154,"br":40}` | Master brightness, percent |
| `{"T":154,"fl":0}` / `{"fl":1}` | Light flashes on the spectral board's LEDs off / on (see below) |

On the Deck: **D-pad left / right** steps AUTO → the 22 emotes ([Rover Deck](../../guides/rover-deck.md)). From Python:
`commands.eyes_engine(...)`. `T:147`, `T:148` and `T:153` still draw exactly what they are told and switch the engine
off while they do; any `T:154` with `on:1`, `auto` or `e` hands the eyes back. The setting is not stored: after a
power cycle auto emote is on again.

### Light flashes on the spectral board's LEDs (2026-12-20)

Short patterns on the two white LEDs of the [AS7341 board](../sensors/README.md#as7341-11-channel-spectral-sensor-owned).
**What a flash means (owner, 2026-12-20): "hey, look at me" or "I'm sparkling for you".** So auto emote fires one only
with its **sparkle** moment: the eyes go golden and glittering for 4–6.5 s and the light twinkles, swells or beats
once. Bumps, landings, link loss, low battery and every other event show on the eyes alone. (Earlier the same day the
light marked each event, which the owner found far too often; then it was spaced 2 min apart; this replaces both.)
**Status: flashed 2026-12-20; `twinkle` and *sparkle* played by hand on the unit (`fln` counted it, 0 NACKs); nobody
has yet watched the LEDs light or seen an auto sparkle moment on the unit ⚠️.** Whether this generic board's LEDs are
wired to the AS7341's LED driver at all is not verified ⚠️: if they are not, nothing lights and nothing else changes.

**When a sparkle moment comes.** Only with **somebody in view**: the thermal camera sees a warm body right now
(radar presence alone does not count, nor somebody seen a minute ago). Owner, 2026-12-20: "someone has to be in view
before a sparkle emote will ever happen". Also only while the rover is awake, stopped and content (the standing emote
is *calm* or *happy*), not held, nothing else passing, and 20 s after boot. The wait is random, about 2.5 min on
average and never under 2 min (`EMO_SPARKLE_S`, `EMO_FLASH_SPACING_S`), and it counts down only while somebody is in
view: alone, it never sparkles and the wait is paused. The eyes look at the person. A warm body appearing ("hello",
*love*) takes over from a sparkle. The light picks twinkle (about half the time), swell or heartbeat.

| # | Flash | What the light does | Auto uses it |
|---|---|---|---|
| 1 | pop | One sharp pop, 80 ms, and a short afterglow | No (by hand only) |
| 2 | heartbeat | A soft pulse, then a stronger one that dies away | Sparkle moment (about 1 in 5) |
| 3 | triple | Three hard pops, the last held longer | No |
| 4 | swell | Comes up and goes down again over about a second | Sparkle moment (about 1 in 4) |
| 5 | flicker | Three uneven stutters, like a failing lamp | No |
| 6 | fade | On, then a long fade to dark | No |
| 7 | landing | A thud: full at once and falling away, then one small bounce, about 0.5 s | No |
| 8 | twinkle | Three quick glints at uneven times, the last the brightest, under 1.5 s | Sparkle moment (about half) |

- **Brightness is LED current, not PWM.** The AS7341 sinks the LED current itself: off, or 4 to 20 mA in 2 mA steps
  (nine levels; register 0x74, [datasheet](../../../hardware/datasheets/AS7341_amsOSRAM.pdf)). Both LEDs share the one
  sink, so they always show the same level. 20 mA is the project limit for this board (`AS_LED_MAX_MA`), see the
  [3.3 V note](../sensors/README.md#integration-of-both-both-on-the-esp32-bus-since-2026-12-19). Master brightness (`br`) dims the flashes too.
- **Variation.** Each play draws its own timing (and, for flicker and twinkle, its own levels), so two plays of a
  pattern differ.
- **Limits.** A pattern has at most three pulses and lasts under 2 s, and 0.6 s of dark follows every pattern. Auto
  flashes start **at least 2 minutes apart** (`EMO_FLASH_SPACING_S`, the owner's floor) and draw on a budget of 2 with
  one earned back every 60 s. Checked in the simulator, including a run that asks for flashes as fast as they are
  accepted.
- **When they run.** Only with auto emote on, the eyes engine on and no emote held by hand. `{"T":154,"fl":0}`
  switches them off, `{"fl":1}` on (the boot default, not stored). `{"T":154,"flash":2}` or `"flash":"heartbeat"`
  plays one now, whatever the switch says. From Python: `commands.eyes_engine(flashes=False)`, `eyes_engine(flash="pop")`.
- **Spectral readings stay clean.** A flash ends a background AS7341 reading in flight (it is taken again as soon as
  the pattern ends), the poller starts no reading while a pattern plays, and `T:149` switches the LEDs off for its own
  reading. So the Deck's LIGHT card can stall for up to 2 s around a flash but never shows the flash. A level change
  is three short register writes, about 1 ms of bus (estimate, not measured ⚠️).
- **Simulated** (`test_eyes.py`): the 12-minute scripted day has no light at all (its person is in view only 10 s).
  In the harness's `company` run (sitting still, a person in view 400 s then gone 400 s, radar on throughout), seeds
  1, 4 and 7 give 5–8 sparkles in 40 min, every one while the person is in view and at least 2 min apart.

### Picked up and set down (2026-12-20)

Lift the rover and the eyes turn to **flashing red crosses** (*alarmed*) for as long as it is off the ground; when it
is set down the eyes look surprised for a second and curious for three. Asked for by the owner (2026-12-20), first
with a *landing* light flash on set-down; that flash was dropped the same day when the light became the sparkle
moment's alone. Everything comes from the IMU samples the emote engine already reads every `loop()` pass
(`emoImuFeed()`, decided in `emoAutoStep()` in `eyes_emote.h`).

**On the unit (2026-12-20, owner lifting it, watched over USB serial at about 6 polls a second):**
- First rule (\|a\| over 1 g + 100 mg without a break for 0.1 s): a tilted lift was caught by the tilt rule 0.6 s
  after the grab; a straight, level lift was missed (its push came in short bursts). Set-down came 0.5–0.8 s after
  touchdown, mostly from the rover rocking on its tracks at 3–5 °/s.
- Second rule (below): **5 of 5 straight lifts caught**, each ending in *set down*; about 0.5–0.7 s from touchdown to
  *set down* where the log shows the touchdown (the serial poll adds up to 0.16 s). Turning it on the floor still reads as *handled*, not picked up.
- Measured for the thresholds: on the floor the turn rate read 0.1–0.7 °/s and \|a\| 976–983 mg; held level in a hand
  0.7–2.5 °/s at its quietest and 15–45 mg of spread between reads.

**Slow lifts (2026-12-27, recorded on the unit over Wi-Fi by polling `T:126`):** a slow, gentle lift stays under
0.25 m/s, and one was missed on the rover. Of three recorded slow lifts, the rule of the day missed one and saw another
about 3 s after it began to move. They tipped the rover 9°, 23° and 75°, so a small tilt that goes on now counts too.
Replayed on the PC, the 6° rule catches all three and stays quiet through a minute of knocks, pushes, turns and
fiddling on the floor (a 3° limit raised a false alarm there, 8° missed a lift). ⚠️ One person, one floor.
**A slow lift kept level is still missed**: the first one tried on the rover with this rule (2026-12-27) tipped 4.3° at
most. Upward speed does not separate such a lift from handling on the floor either (0.07 against up to 0.24 m/s). Check:
`python firmware/host_tests/run.py` (`test_pickup.cpp`, recordings in `firmware/host_tests/data/`).

| Step | Rule (all thresholds `EMO_*` in `eyes_emote.h`) |
|---|---|
| Picked up | Wheels not commanded for a second, and one of: upward speed, built up from the acceleration along "down" at rest with gravity taken off and leaking away over 0.5 s, over 0.25 m/s (a bump pushes both ways and adds up to almost nothing); \|a\| under 400 mg for 60 ms (dropped or thrown); turned more than 20° from how it last rested while not still, for 0.3 s; or (2026-12-27, a slow lift) turned more than 6° while not still, for 0.5 s |
| While held | *alarmed* over every other emote and passing emote; bumps, shakes and turning by hand are not reported and no light flash fires. `T:1013` `why` reads `picked up` |
| Set down | Not in the first 0.4 s of a hold. Still (mean turn rate under 1.5 °/s, no accelerometer axis spreading more than 20 mg in a 40 ms step, \|a\| within 50 mg of rest) for two 40 ms steps within 0.5 s of a jolt over 80 mg, or still for 1 s (put down gently). Then *surprised* ("set down") and *curious* |
| False alarm | Held for less than 0.6 s: no surprise |
| Driving | A drive command ends it at once; it is not detected while the wheels are driven (they shake the IMU too much to tell) |

- Resting \|a\| and attitude are learned whenever the rover is still, so a tilted floor or the boot offsets do not
  matter. The gyro's torn-read spikes (lone ±16 °/s samples, [IMU notes](../sensors/README.md#9-axis-imu-qmi8658c--ak09918c);
  5 in 90 s on 2026-12-20) are averaged into the step's mean, so at most they cost one still step (40 ms).
- Simulated (`eyes_sim.py timeline`): lifted at 714.0 s → *alarmed* at 714.1 s; touched down at 720.3 s → *set down*
  at 720.5 s.
- Spent in a hand perfectly still for a second, it counts as set down (the IMU cannot tell a still hand from a table).
- Edge: the cross has 10 LEDs and the engine writes at most 8 a step, so on a flash edge one or two corner LEDs
  follow 40 ms late (simulator).

**Bus load.** One engine step every 40 ms; at most 8 LED writes a step (about 0.3 ms each at 100 kHz), biggest changes
first. Simulator: 7 to 190 LED writes a second depending on the emote, 0.2 to 6 % of bus time (not measured on the
unit ⚠️). A NACK ends the step and the engine waits 1 s (10 s after five in a row). Nothing blocks, and the engine
never touches the motors or the heartbeat.

## Measure on the unit before relying on it

- **Mechanical fit:** outline, hole Ø and connector allowance are measured (above). Still to take with calipers: the
  hole centres from one PCB corner, both eye centres, and the height off the back with the plug in.
- **Electrical load:** measure current in series with the 3.3 V supply with all pixels off, then all 18 white. Check the
  start-up peak separately if sizing a shared regulator.
- **Emote engine** (the look is accepted by the owner, 2026-12-20; the eyes are not yet behind the hood): colours behind the hood, whether fades read as smooth on 8 levels (`EMO_GAMMA`),
  the bump / picked-up / tilt thresholds while driving on carpet, and loop timing with the poller running.
- **Pixel map:** light one index at a time and record its row and column as seen from the front. That gives a reliable
  lookup table for animations without guessing how the firmware numbers the two eyes.

## Open questions

- Exact hole centres, eye spacing and connector height (CAD uses photo readings) ⚠️
