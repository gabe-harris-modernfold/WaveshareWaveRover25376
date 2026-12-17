# Motors: N20 gear motors (stock, Waveshare encoder upgrade, Pololu alternative)

## Is there a Waveshare page for the stock motor?

**No.** The stock WAVE ROVER motor (GF12-N20 12V200rpm, **no encoder**) has no dedicated Waveshare page.
`/wiki/DCGM-N20-12V-200RPM` and `/dcgm-n20-12v-200rpm.htm` both return 404. Its only spec is the motor table
on the [WAVE ROVER wiki](https://www.waveshare.com/wiki/WAVE_ROVER#Motor_Specifications), reproduced in
[drivetrain](README.md).

Waveshare does sell the **same-size N20 with a Hall encoder**, which is the natural upgrade:
[wiki](https://www.waveshare.com/wiki/DCGM-N20-12V-EN-200RPM) ·
[product page](https://www.waveshare.com/dcgm-n20-12v-en-200rpm.htm).

## Stock vs encoder motor

| Parameter | Stock GF12-N20 12V200rpm (WR wiki) | DCGM-N20-12V-EN-200RPM (SKU 26377) |
|---|---|---|
| Rated voltage | 12 V | DC 12 V |
| No-load speed | 66 ±10 % rpm (table) / 200 rpm (name) | 200 rpm |
| No-load current | n/a | ≤ 0.1 A |
| Start-up voltage (no load) | n/a | ≤ 3.0 V |
| Rated current / torque | 0.055 A / 0.09 kg·cm | n/a |
| Stall (locked-rotor) torque | 0.7 kg·cm | **≥ 1.2 kg·cm** (+70 %) |
| Stall current | 0.45 A | ≤ 1.1 A |
| Gear ratio | not published | **1:150**, all-metal gears |
| Encoder | none | AB quadrature magnetic Hall, 14-pole ring (7 PPR), **1050 pulses per output rev** (×4 = 4200 counts with quadrature decoding) |
| Encoder supply | n/a | 3.3 V or 5 V, pull-ups onboard, 100 kHz response |
| Connector | 2-wire lead to PH2.0 2P | **ZH1.5 6P**, L-shaped, on the motor's rear PCB |
| Weight | n/a | 18 g |
| Price | (part of rover) | $6.99 (tiers: $6.59 for 1–9, $6.39 for 10–49) |
| Base model (from the STEP filename) | n/a | `GM12-N20-BBR-298-10D` |

## Stock motor in the vendor rover STL

The rover STL models the stock motor as an open gear train: 2 mm front plate, 5.1 mm gap with two Ø3.8 posts and
three gear spindles, 4 mm rear plate (gearbox 11.1 mm overall, against 9.03 mm on the encoder motor's drawing),
then a 15 mm can and 2.8 mm end cap. Gearbox face at |y| = 44.6 mm from the centre line, axis at axle height.
Modelled in [`cad/wave_rover_cad/drivetrain.py`](../../../cad/wave_rover_cad/drivetrain.py)
(`--set drivetrain.encoder=true` adds the Hall encoder).

## Mechanical dimensions (DCGM-N20 drawing, mm)

Same N20 frame as the stock motor. Source: `geometry/motor-n20/DCGM-N20-12V-EN-200RPM.dxf` / `.pdf` / `.step` and
`docs/images/dcgm-n20-12v-en-200rpm/DCGM-N20-12V-EN-200RPM-details-size.jpg`.

| Feature | Value |
|---|---|
| Gearbox face | 12 ± 0.1 × 10 ± 0.1 |
| Gearbox length | 9 ± 0.1 |
| Motor + gearbox length (excluding shaft) | 24 ± 0.3 (encoder PCB adds to the rear) |
| Width across encoder connector | 18.5 |
| **Output shaft** | **Ø3 (0 / −0.03) D-cut, 2.50 (0 / −0.10) across the flat, 10 ± 0.2 long** |
| Bearing boss | Ø4 × 0.8 |
| Mounting holes (gearbox face) | 2 × M1.6, 9 ± 0.1 apart |
| Encoder magnet disc | Ø9.2 |

> The WAVE ROVER wiki's "output shaft 4 × 10 mm" is the Ø4 boss plus the 10 mm shaft length. The shaft itself is **Ø3 mm D**.

## Encoder connector pinout (ZH1.5 6P, motor side)

From the vendor "working mode" image (`DCGM-N20-Work.jpg`), in pin order:

| Pin | Signal |
|---|---|
| 1 | M1: motor power |
| 2 | Encoder GND |
| 3 | Encoder phase A |
| 4 | Encoder phase B |
| 5 | Encoder VCC (3.3 / 5 V) |
| 6 | M2: motor power |

Driver-board side (schematic H3 / H4, "Header6", PH2.0 6P per the sibling board):

| Pin | Motor (ZH1.5) | Driver H3 (motor A) | Driver H4 (motor B) |
|---|---|---|---|
| 1 | M1 | MA2 | MB2 |
| 2 | Enc GND | GND | GND |
| 3 | Enc A | A_C2 → GPIO 35 | B_C2 → GPIO 16 |
| 4 | Enc B | A_C1 → GPIO 34 | B_C1 → GPIO 27 |
| 5 | Enc VCC | 3V3 | 3V3 |
| 6 | M2 | MA1 | MB1 |

A **straight 1:1 ZH1.5-6P → PH2.0-6P cable** is electrically safe: GND meets GND and VCC meets 3V3. Motor polarity
and A/B both swap, which reverses motor and encoder direction together, so speed sign stays consistent. The encoder
runs at 3.3 V from the board, within its 3.3 / 5 V rating. ⚠️ The motor-side pin-1 position comes from the vendor
photo. Check continuity before powering, because VCC on a motor pin would damage the encoder.

## Vendor demo (`reference/vendor-code/DCGM-N20_SpeedLoopCtrl/speedLoopCtrl.ino`)

| Item | Value |
|---|---|
| Board | General Driver for Robots (ESP32 Dev Module) |
| TB6612 pins | PWMA 25, AIN1 21, AIN2 17, PWMB 26, BIN1 22, BIN2 23 |
| Encoder pins | A: 35/34, B: 16/27 (INPUT_PULLUP, RISING interrupts) |
| PWM | 100 kHz, 8-bit, LEDC ch 5/6, MIN_PWM = 51 |
| Encoder maths | `shaft_ppr = 150 × 7 = 1050`; `rpm = count / 1050 × 60 × (1000 / 100 ms)` |
| PID | Kp 0.05, Ki 0.05, Kd 0, 100 ms loop, target 100 rpm |

## Using encoder motors on the WAVE ROVER

| Consideration | Detail |
|---|---|
| Ports | The board has **2** encoder inputs, so fit one encoder motor per side (e.g. both front wheels). The other two can stay stock on the PH2.0 2P ports of the same channel |
| Current | 2 motors per TB6612 channel at stall ≈ 2.2 A: above the 1.2 A average rating, below the 3.2 A peak. Ramp commands and avoid sustained stalls |
| Speed | 200 rpm × 0.2513 m = **0.84 m/s** theoretical top speed |
| Odometry | 1050 PPR per wheel rev → 0.24 mm per pulse (80 mm wheel) |
| Firmware | Stock v0.9 runs `mainType 1` open-loop. Closed loop needs `mainType 3`-style PID with `WHEEL_D 0.080` and `ONE_CIRCLE_PLUSES 1050` (or 4200 with ×4 decoding), or custom / linorobot2 firmware |
| Mixing | An encoder motor and a stock motor on one channel won't match speed exactly, because the gear ratios may differ. Better to replace all four |

## Alternative: Pololu 150:1 Micro Metal Gearmotor HPCB 12V

A same-size N20 upgrade with more torque and more trustworthy specs than generic N20 motors. It costs much more than
the Waveshare encoder motor and needs a custom cable. Source: the RobotShop listing for "Pololu 150:1 Micro Metal
Gearmotor HPCB 12V w/ 12 CPR Encoder, Back Connector" (text pasted by the owner, 2026-12-17). RobotShop blocks
automated fetches, so values not in that text are marked ⚠️ and must be checked on pololu.com.

| Parameter | Stock GF12-N20 | DCGM-N20-EN (Waveshare) | **Pololu 150:1 HPCB 12V + encoder** |
|---|---|---|---|
| Gear ratio | not published | 1:150 | **150.58:1**, metal gears |
| No-load speed @ 12 V | 66 / 200 rpm | 200 rpm | **220 rpm** |
| Stall torque | 0.7 kg·cm | ≥ 1.2 kg·cm | **1.8 kg·cm** (2.6× stock, 1.5× Waveshare) |
| Stall current | 0.45 A | ≤ 1.1 A | ⚠️ not in listing (about 0.75 A for the 12 V HPCB line, from memory) |
| Encoder | none | 7 PPR × 150 = 1050 pulses/rev | 2-channel Hall, **12 CPR on the motor shaft** (all edges of A and B) → 12 × 150.58 ≈ **1807 counts per output rev** |
| Encoder supply / logic level | n/a | 3.3 or 5 V | **2.7–18 V**; A/B are driven low or pulled up to Vcc through 10 kΩ, so at the driver's 3V3 the outputs are 3.3 V logic and safe for GPIO 34/35. Source: [Pololu #5217](https://www.pololu.com/product/5217) (100:1, side connector, same integrated 12 CPR encoder); same rating assumed for the 150:1 back-connector version ⚠️ |
| Connector | PH2.0 2P | ZH1.5 6P | **6-pin JST SH-style male** on the back (carries motor power and encoder). Per #5217: pin 4 (blue) encoder Vcc, pin 5 (black) M2, pin 6 (red) M1; A = yellow, B = white, plus GND; pins 1–3 order ⚠️ and back-connector pinout ⚠️ check on the 150:1 product page |
| Gearbox face | 12 × 10 | 12 × 10 | 10 × 12 (same N20 frame) |
| Output shaft | Ø3 D | Ø3 D × 10 | **Ø3 D × 9** (1 mm shorter: check wheel-hub engagement) |
| Length | 24 (motor + gearbox) | 24 + encoder PCB | ⚠️ longer than stock because of the back-connector board; check against the chassis and [shroud](motor-shroud.md) |
| Price | (part of rover) | $6.99 | ⚠️ roughly $30+ each |

Pololu also sells the same gearmotor **without an encoder** (150:1 HPCB 12V, ⚠️ check the exact part on pololu.com).
Since the board has only two encoder inputs, the sensible set is **two encoder motors (one per side, on H3/H4) plus two
plain motors with the same gearbox**, so all four wheels share one ratio.

| Consideration | Detail |
|---|---|
| Speed | 220 rpm × 0.2513 m = **0.92 m/s** theoretical top speed (realistic lower under load) |
| Odometry | 1807 counts per wheel rev → **0.14 mm per count** (80 mm wheel). Firmware constant: `ONE_CIRCLE_PLUSES 1807` with ×4 decoding (the 12 CPR already counts every edge) |
| Current | If stall is about 0.75 A ⚠️, two motors per TB6612 channel draw about 1.5 A at stall: under the 3.2 A peak, closer to the 1.2 A average than the Waveshare motor (about 2.2 A) |
| Cable | JST SH 6P (motor) → PH2.0 6P (driver H3/H4). **Not a straight 1:1 cable**: re-pin to the driver order MA2/MB2, GND, enc A, enc B, 3V3, MA1/MB1 (see the driver table above). Map by function: Pololu M1 (pin 6, red) → driver pin 6 (MA1/MB1), M2 (pin 5, black) → driver pin 1 (MA2/MB2), Vcc (pin 4, blue) → driver pin 5 (3V3), GND (green ⚠️) → driver pin 2, A (yellow) → driver pin 3, B (white) → driver pin 4. Check continuity before powering: 3V3 on a motor pin would damage the encoder |
| Pulling | 4 × 1.8 kg·cm on a 40 mm radius ≈ 1.8 kgf at stall, more than the ≈ 0.7 kgf traction of an 860 g rover. The gain is less stalling and better hill-climbing, not more pull, unless you add weight ⚠️ derived estimate |
| Firmware | Same as for the Waveshare motor: encoders are disabled in stock v0.9 (`mainType 1`, `initEncoders()` commented out) |

### Budget variant: two Pololu motors on the rear only

Replace only the two rear motors with Pololu 150:1 HPCB 12V **encoder** versions and keep the stock motors on the
front. This gives one encoder per side, which is all the board can read, and most of the torque gain, for about half the cost. The
analysis below is reasoned from DC-motor behaviour, not measured ⚠️.

Each TB6612 channel drives one side's front and rear motor in parallel (A = left pair, B = right pair, see
[current-sensing](current-sensing.md)). So a stock and a Pololu motor always see the same voltage, and the ground
forces both wheels on a side to roll at about the same speed.

| Effect | Detail |
|---|---|
| Speed mismatch | 220 vs about 200 rpm no-load, about 10 %. That is close to the normal spread between cheap N20 motors |
| Load sharing | The rear (Pololu) motors carry most of the load. When they push the front stock motors above their no-load speed, the front motors resist slightly, acting as a mild brake: a small efficiency and heat loss, not damage ⚠️ |
| Torque per side (stall) | 0.7 + 1.8 = **2.5 kg·cm**, against 1.4 stock and 3.6 with four Pololu motors |
| Stall current per channel | About 0.45 + 0.75 ≈ **1.2 A** ⚠️, less than four Pololu (about 1.5 A) or four Waveshare encoder motors (about 2.2 A) |
| Driving straight | Unchanged: both sides have the same mixed motors, and left/right balance is still set by `T:138` trim |
| Encoders | Rear wheels on H3 (left, GPIO 34/35) / H4 (right, GPIO 27/16). Check that the cable reaches from the rear motors to the H3/H4 ports ⚠️ |

Rules:
- Use the same motor on both rear wheels, so left and right stay symmetric.
- With the [rear H-bridge](rear-h-bridge.md) (BOM upgrade 17), the rear motors get their own channels. The firmware can then
  match their speed to the front motors using the encoders, which removes most of the mismatch.
- Upgrading the front later is just a swap: buy two plain (no encoder) Pololu motors with the same 150:1 gearbox.
- To check the brake effect on the rover, compare front and rear motor current ([INA219s](current-sensing.md)) or
  motor temperature after a drive.

**Choice:** Waveshare DCGM-N20-EN for budget and a plug-in cable (about $28 for four). Pololu (2 × encoder + 2 × plain)
for 50 % more torque and reliable specs, at roughly $100+ ⚠️ plus cable work. Pololu rear-only (2 × encoder) for about half that.

## Downloads (in repo)

| File | Path |
|---|---|
| STEP model | `geometry/motor-n20/DCGM-N20-12V-EN-200RPM_GM12-N20-BBR-298-10D.step` |
| DXF / PDF drawing | `geometry/motor-n20/DCGM-N20-12V-EN-200RPM.dxf` / `.pdf` |
| Images | `docs/images/dcgm-n20-12v-en-200rpm/` |
| Demo | `reference/vendor-code/DCGM-N20_SpeedLoopCtrl/` |
