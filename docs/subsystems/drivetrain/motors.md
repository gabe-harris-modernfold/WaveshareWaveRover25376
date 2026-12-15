# Motors: N20 gear motors (stock and encoder upgrade)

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

## Downloads (in repo)

| File | Path |
|---|---|
| STEP model | `geometry/motor-n20/DCGM-N20-12V-EN-200RPM_GM12-N20-BBR-298-10D.step` |
| DXF / PDF drawing | `geometry/motor-n20/DCGM-N20-12V-EN-200RPM.dxf` / `.pdf` |
| Images | `docs/images/dcgm-n20-12v-en-200rpm/` |
| Demo | `reference/vendor-code/DCGM-N20_SpeedLoopCtrl/` |
