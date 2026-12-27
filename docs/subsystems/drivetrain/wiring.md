# Motor system: module and wiring diagram

How the modules that move the rover connect: battery, driver board, host, H-bridge and motors. Part 1 is the
module overview, part 2 the pin-level wiring on the driver board (stock), and part 3 the planned upgrades.

Sources: [General Driver schematic](../../../hardware/schematics/General_Driver_for_Robots.md) (pins, nets, power
tree), [power](../power/README.md), [BOM connectors](../../bom.md), [controller GPIO map](../controller/README.md#3-esp32-gpio-map),
[rear-h-bridge.md](rear-h-bridge.md), [current-sensing.md](current-sensing.md).
**Open question 9:** which of the three ports on each channel (2P, 2P, 6P) carries which motor of the pair is not
known yet. Inspect the harness ([open-questions](../../ai-context/open-questions.md)).

![Motor system modules and wiring](../../images/drivetrain/motor-wiring.svg)

The same wiring as text diagrams follows (searchable, and readable without an image viewer).

## 1. Module overview (stock)

```
   12.6 V 2 A CC/CV Li-ion charger only (DC5521)
                    │
┌───────────────────▼────────────┐   XH2.54 2P ↔ XH2.54 2P    ┌──────────────────────────────────┐
│ UPS Module 3S                  │   battery V, 9.0–12.6 V    │ General Driver for Robots        │
│ 3 × 18650 in series            ├───────────────────────────►│ ESP32-WROOM-32UE                 │
│ S-8254AA protection            │   (BOM #11: inline e-stop  │ TB6612FNG dual H-bridge          │
│ INA219 @0x41: TOTAL current,   │    switch goes here)       │ INA219 @0x42: 5 V branch only,   │
│ motors included                │                            │ motors NOT included              │
└───────────────┬────────────────┘                            └───┬──────────────┬─────────┬─────┘
                │ I²C header (3V3/SDA/SCL/GND)                    │ 40-pin       │ ch A    │ ch B
                │                                                 │ UART0 + 5 V  │ PH2.0   │ PH2.0
                ▼                                                 ▼              ▼         ▼
     Zero add-on I²C (pi-i2c2)        ┌───────────────────────────────┐   ┌──────────┐ ┌──────────┐
     (pin 27 SDA / pin 28 SCL) ──────►│ Orange Pi Zero 2W             │   │ LEFT     │ │ RIGHT    │
                                      │ serial bridge, sends T:1/T:13 │   │ FL ║ RL  │ │ FR ║ RR  │
                                      │ keep-alive < 3000 ms          │   │ parallel │ │ parallel │
                                      └───────────────────────────────┘   └──────────┘ └──────────┘
                                                                           4 × GF12-N20 12 V, no encoders
```

- Both motors of a side get the same voltage: channel A = left pair, channel B = right pair, wired in parallel.
- The host never drives the motors directly. It sends JSON over UART0; the ESP32 turns it into PWM
  ([drivetrain README](README.md#how-speed-commands-become-pwm-firmware)).
- The only sensor that sees motor current today is the UPS INA219 at 0x41 (total for the whole robot).

## 2. Driver board wiring, pin level (stock)

```
 from UPS XH2.54 BAT out
        │
┌───────▼────────────────────────────── General Driver for Robots ─────────────────────────────────────────┐
│                                                                                                          │
│ POWER                                                                                                    │
│ H1 XH2.54 2P ─► M3 AO4407 ─► SW1 ─► DC_IN ─┬─► TB6612 VM1/2/3 (motors)                                   │
│ (6–12 V)        reverse-       power        ├─► H5/H6 servo bus power (pin 2)                            │
│                 polarity FET   switch       └─► R11 0.01 Ω ─► MP8759 buck ─► 5 V rail ─┬─► 40-pin 5 V    │
│                                                 INA219 @0x42 senses this               └─► AMS1117 ─► 3V3│
│                                                 branch only, NOT the motors                              │
│                                                                                                          │
│ SIGNALS                                                                                                  │
│  ESP32-WROOM-32UE                           TB1 TB6612FNG                                                │
│ ┌──────────────────┐                       ┌───────────────────────────┐                                 │
│ │ GPIO25  LEDC     ├──── PWMA ────────────►│ 23 PWMA     VM1/2/3 ◄─────┼─── DC_IN                        │
│ │ GPIO21           ├──── AIN1 ────────────►│ 21 AIN1     Vcc ◄─────────┼─── 3V3                          │
│ │ GPIO17           ├──── AIN2 ────────────►│ 22 AIN2     STBY (19) ◄───┼─── 3V3 (always enabled)         │
│ │ GPIO26  LEDC     ├──── PWMB ────────────►│ 15 PWMB                   │                                 │
│ │ GPIO22           ├──── BIN1 ────────────►│ 17 BIN1     AO1/AO2 ──────┼─── nets MA1/MA2 ──► channel A   │
│ │ GPIO23           ├──── BIN2 ────────────►│ 16 BIN2     BO1/BO2 ──────┼─── nets MB1/MB2 ──► channel B   │
│ │                  │                       └───────────────────────────┘                                 │
│ │ GPIO3  U0RXD     │◄─── 40-pin pin 8  (host UART0 TX) ┐ UART0 115200, shared with the CP2102N           │
│ │ GPIO1  U0TXD     ├───► 40-pin pin 10 (host UART0 RX) ┘ USB-C bridge (1 kΩ, so the host wins)           │
│ │                  │                                                                                     │
│ │ GPIO34 / GPIO35  │◄─── H3-4 / H3-3  encoder A (10 Ω series, input-only)   unused on stock              │
│ │ GPIO27 / GPIO16  │◄─── H4-4 / H4-3  encoder B (10 Ω series)               unused on stock              │
│ └──────────────────┘                                                                                     │
│                                                                                                          │
│ MOTOR PORTS                                                                                              │
│  Channel A (all three on nets MA1/MA2)             Channel B (all three on nets MB1/MB2)                 │
│   MOTOR-A1  PH2.0 2P  2 = MA1, 1 = MA2               MOTOR-B1  PH2.0 2P  2 = MB1, 1 = MB2                │
│   MOTOR-A2  PH2.0 2P  2 = MA1, 1 = MA2               MOTOR-B2  PH2.0 2P  2 = MB1, 1 = MB2                │
│   H3        PH2.0 6P  6 = MA1, 1 = MA2               H4        PH2.0 6P  6 = MB1, 1 = MB2                │
│                       5 = 3V3, 2 = GND                                   5 = 3V3, 2 = GND                │
│                       4 = A_C1, 3 = A_C2                                 4 = B_C1, 3 = B_C2              │
│                                                                                                          │
└───────────┬────────────────────────────────────────────────────┬─────────────────────────────────────────┘
            │ 2 of the 3 channel-A ports (open question 9)       │ 2 of the 3 channel-B ports
            ▼                                                    ▼
     FL motor  M+/M−   RL motor  M+/M−                    FR motor  M+/M−   RR motor  M+/M−
     (N20 solder tabs → PH2.0 2P or 6P lead)              (same)
```

Pin facts, all from the schematic transcription:

| Signal | ESP32 | TB6612 pin | Notes |
|---|---|---|---|
| PWMA | GPIO25 | 23 | LEDC 100 kHz, 8-bit (`ugv_config.h:264`) |
| AIN1 / AIN2 | GPIO21 / GPIO17 | 21 / 22 | Direction, held static while PWM runs |
| PWMB | GPIO26 | 15 | LEDC 100 kHz, 8-bit |
| BIN1 / BIN2 | GPIO22 / GPIO23 | 17 / 16 | Direction |
| STBY | n/a | 19 | Tied to 3V3: the driver is always enabled, so only the firmware heartbeat stops the motors |
| VM1/2/3 | n/a | n/a | `DC_IN`, upstream of the INA219 shunt (C23 10 µF + C28 0.1 µF) |

In the PWM-low phase the TB6612 is in short brake (IN1/IN2 static, PWM low), so stock PWM is drive/brake.

## 3. Planned upgrades (⚠️ nothing built or tested)

Two owned parts change the wiring: a generic TB6612FNG module for the rear motors ([rear-h-bridge.md](rear-h-bridge.md))
and four INA219 breakouts in the motor leads ([current-sensing.md](current-sensing.md)). With both fitted:

```
 DC_IN (driver board, after SW1) ──┬──► onboard TB6612 VM ── front motors only
                                   └──[fuse ⚠️ rating TBD]──► rear TB6612 module VM ── rear motors

┌─ General Driver ─────────────┐          ┌─ Rear TB6612FNG module (generic, VM max 15 V) ─┐
│ P3-4  GPIO16 (no series R) ──┼─────────►│ AIN1                                           │
│ P3-1  GPIO5  (10 Ω, strap) ──┼─────────►│ AIN2          AO1/AO2 ──► RL motor             │
│ P3-5  GPIO27 (no series R) ──┼─────────►│ BIN1          BO1/BO2 ──► RR motor             │
│ H2-1  GPIO4  (10 Ω)        ──┼─────────►│ BIN2                                           │
│ P1    3V3 (I²C splitter)   ──┼─────────►│ VCC, PWMA, PWMB, STBY, by way of the INA219s   │
│ H5-3  GND ───────────────────┼─────────►│ GND (motor return; the splitter GND joins too) │
└──────────────────────────────┘          └────────────────────────────────────────────────┘
   10 kΩ pull-down to GND on each of the four IN lines (boot safety; GPIO5 is a strapping pin)

 Onboard TB6612 ch A ──► FL motor only        ch B ──► FR motor only        (rear motors moved off)

 Per-motor current sensing: one INA219 shunt (VIN+ → VIN−) in each motor's M+ lead,
 on a PH2.0 2P plug ↔ socket pass-through pigtail:

   bridge output ── VIN+ [INA219 0.1 Ω] VIN− ── M+  motor  M− ── bridge output

   INA219 VCC 3.3 V, GND to robot ground, SDA/SCL to:
     Zero add-on bus pi-i2c2 (pin 27 SDA / pin 28 SCL): 0x40, 0x44, 0x45 by pads, 4th = 0x48 (A1-to-SDA wire)
     or the ESP32 bus (SDA 32 / SCL 33, 4-pin expansion header): 0x41, 0x44, 0x45 by pads, 4th = 0x48
       (0x40 is the DFR0760 speech module there)
```

Rules for the upgrade wiring (details in the linked docs):

- GPIO5 and a non-strapping pin drive the **same** motor, so a reset glitch on GPIO5 alone only coasts or brakes it.
- The firmware heartbeat stop and any e-stop must also drive GPIO16/5/27/4 low, or the rear wheels keep running after a link loss.
- The generic module's pin order and header type are not recorded yet ⚠️; check the silkscreen before wiring.
- Never put 0x41 on the Zero's add-on bus (UPS INA219) or 0x42 on the ESP32 bus (driver INA219). Never enable `pi-i2c1` (pins 3/5).
- Bench-test with the wheels off the ground first.
