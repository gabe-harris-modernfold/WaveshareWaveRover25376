# Per-motor current sensing (upgrade plan)

Both upgrades are built together on the [motor card](motor-card.md) (box designed, nothing built ⚠️).

Status: **planned, not built or tested.** Nothing here has been measured on hardware yet (⚠️).

## Why

There are no wheel encoders, so motor current is the only signal the robot has for wheel load. Per-motor current gives:

- **Stall / jam detection.** A motor pinned at stall (≈ 0.45 A) is pushing an obstacle the sensors missed, or a wheel is jammed.
- **Slip detection.** Both motors on one side get the same PWM. If one draws much less current, that wheel is unloaded or slipping.
- **Terrain hints.** Carpet and ramps raise the current; hard floor lowers it.
- **Energy budget.** Measured motor power, for better battery-life estimates.
- **A load signal for the reflex layer** in custom firmware (controller [section 11](../controller/README.md#11-spare-capacity-and-upgrade-paths)).

## Why the stock board can't do it

| Fact | Source |
|---|---|
| The TB6612FNG has no current-sense output | [chips.md](../../../hardware/chips.md), TB6612FNG datasheet |
| Each TB6612 channel drives **two motors in parallel** (A = left pair, B = right pair), on **two 2-pin ports per channel** (MOTOR-A1/A2 share nets MA1/MA2, MOTOR-B1/B2 share MB1/MB2); the 6-pin encoder port (H3/H4) is a third connection to the same channel | [General Driver schematic](../../../hardware/schematics/General_Driver_for_Robots.md) (MOTOR-x, H3, H4 rows); which motor sits on which port is open question 9 |
| The driver INA219 (0x42, 0.01 Ω) sits only in the 5 V-buck branch: **its current excludes the motors** | [robot-spec](../../ai-context/robot-spec.md) |
| The UPS INA219 (0x41, shunt 0.01 or 0.1 Ω ⚠️) measures the **total** battery current, motors included | [robot-spec](../../ai-context/robot-spec.md) |

So a per-motor reading needs a sensor **in each motor's own lead**, after the point where the channel splits to its two motors.

## Recommended design: 4 × INA219, one in each motor's M+ lead

```
TB6612 AO1 ──┬── [shunt INA219 #1] ── M+ motor FL ── M− ──┐
             └── [shunt INA219 #2] ── M+ motor RL ── M− ──┴── TB6612 AO2
TB6612 BO1 ──┬── [shunt INA219 #3] ── M+ motor FR ── M− ──┐
             └── [shunt INA219 #4] ── M+ motor RR ── M− ──┴── TB6612 BO2
```

### Part

Generic INA219 breakout (CJMCU-219 / Adafruit 904 style, usually a **0.1 Ω R100 shunt**, A0/A1 address jumpers), about $3–5 each.
INA219 datasheet: [`hardware/datasheets/`](../../../hardware/datasheets/) (same chip as the stock monitors).

**On hand:** 6 boards: 5 generic boards added on 2026-12-16 and 1 **Adafruit INA219** found afterwards (4 for the motors,
2 spare). The generic boards are CJMCU (below); seller and listing are not recorded ⚠️; see the
[BOM](../../bom.md#4a-owned-add-ons-this-unit).

**Generic board (owner photos and calipers, 2026-12-21):** blue **CJMCU** INA219 board, a copy of the Adafruit 904
layout. **25 × 22 mm**, the 25 mm side along the header (from the photo). Four corner holes **Ø2.6**, 1 mm from the top
and side edges. Read as 1 mm of material between hole and edge, that puts the centres 2.3 mm in, **20.4 × 17.4 mm apart** ⚠️
(the reading is assumed). Ø2.6 takes an M2.5 screw or a printed Ø2.4 peg. Tallest part **3.2 mm** above the PCB; PCB **1.6 mm** thick (owner calipers, 2026-12-21).

| Item | On the board |
|---|---|
| Header (6 × 2.54 mm, not fitted) | **Vcc, Gnd, Scl, Sda, Vin−, Vin+** |
| Shunt | 2512 resistor marked `R100` = **0.1 Ω** |
| Shunt terminal | 2-hole footprint for a screw terminal, **not fitted**, labelled Vin− and Vin+. Vin± are also on the header, so the motor lead can use either |
| I²C pull-ups | **Two 10 kΩ (`103`) resistors**, assumed to be the SDA/SCL pull-ups ⚠️ (not traced) |
| Address | A0 and A1 solder pads, each with a pull-down resistor; bridging a pad ties that pin to Vcc ⚠️ (standard for this layout, not checked with a meter). So pads alone give 0x40/0x41/0x44/0x45 |
| Back print | "Bus Voltage: 0–26V, Max Current: 3.2A, VCC/LOGIC: 3–5V" (3.2 A is ±320 mV ÷ 0.1 Ω at the widest gain) |

Four boards' pull-ups in parallel make 2.5 kΩ, on top of the pull-ups already on the ESP32 bus (the driver board's
and those on the other breakouts, open question 17). That is only a problem if the total gets too low: a 3.3 V bus
needs about 1 kΩ or more, because each chip sinks only 3 mA when it pulls a line low (I²C standard and fast mode).
**Measure first, and remove pull-ups only if needed** (owner decision, 2026-12-21):

1. Wire all four boards onto the bus with the rest of it connected, power off.
2. Measure SDA to 3V3 and SCL to 3V3 with a meter on Ω. The chips on the bus can skew the reading a little ⚠️.
3. **About 1.5 kΩ or more:** leave every resistor on. **Under that:** take the pair off one INA219 board at a time
   and measure again, until both lines read about 1.5 kΩ or more. 1.5 kΩ is a margin over the 1 kΩ floor, an
   estimate ⚠️.

To take a pair off: find them with the meter (about 10 kΩ from the Vcc pin to the Scl pin, and from Vcc to Sda).
The A0/A1 pull-downs are also marked `103`; leave those. Then put a blob of solder on the iron (650–700 °F, with
flux) that covers both ends of the part, and wipe it off. Lifting one end, or snipping the part, works as well. The
empty pads stay empty.

**Use the Adafruit board as the reference.** Wire and test it first, to prove the code, the 3.3 V supply and the
address, then compare a generic board's readings against it at the same load. It has the same chip and 0.1 Ω shunt,
so it adds no address options: 0x40/0x41/0x44/0x45 by pads, and 0x48 only with A1 wired to SDA ⚠️ (its pad layout is
from memory, so confirm it on the board).

### Why it works on an H-bridge lead

| Concern | Answer |
|---|---|
| Lead voltage swings between 0 V and the pack (9–12.6 V) | INA219 common-mode range is 0–26 V |
| Current reverses when the motor reverses | INA219 shunt measurement is bidirectional (signed); the sign gives direction |
| PWM chopping | Stock firmware drives PWMA/PWMB at **100 kHz, 8-bit** (`ugv_config.h:264` `freq = 100000`, `ANALOG_WRITE_BITS = 8`), with IN1/IN2 held static (`movtion_module.h`). In the PWM-low phase the TB6612 is in **short brake**, so the motor current keeps flowing through the motor lead and the shunt. The inline shunt sees the true motor current (smoothed by the motor inductance), not the pulsed supply current. Use INA219 averaging (≥ 8 samples, e.g. 12-bit × 32 = 17 ms) to remove residual ripple ⚠️ |
| Bus-voltage reading | Meaningless here (it reads the switching lead voltage). Read only the shunt/current register |
| Loss | 0.1 Ω × 0.45 A stall = 45 mV, 20 mW. Negligible against 9–12.6 V |

### Configuration

| Setting | Value | Gives |
|---|---|---|
| Shunt | 0.1 Ω (as fitted) | |
| PGA | ÷2, ±80 mV | ±0.8 A full scale. ±40 mV (±0.4 A) would clip at stall (0.45 A) |
| ADC | 12-bit, 32-sample average | ~17 ms per reading, 10 µV LSB → **0.1 mA** resolution |
| Calibration | `Cal = 0.04096 / (Current_LSB × R_shunt)` (datasheet) | e.g. Current_LSB 25 µA → Cal 16384 |

Expected readings: ≈ 55 mA rated per motor, 0.45 A stall ([robot-spec](../../ai-context/robot-spec.md)).

### Addresses

The INA219 has 16 addresses, set by tying A0 and A1 to GND, VS+, SDA or SCL
([datasheet](../../../hardware/datasheets/INA219_TI.pdf) §8.5.5.1, Table 1). **Generic breakouts normally give you solder pads
to VS+ only**, so the pad-only addresses are:

| A1 | A0 | Address | Pad-only? |
|---|---|---|---|
| GND | GND | 0x40 | yes (no jumpers) |
| GND | VS+ | 0x41 | yes (A0 pad) |
| VS+ | GND | 0x44 | yes (A1 pad) |
| VS+ | VS+ | 0x45 | yes (A0 + A1 pads) |
| SDA | GND | 0x48 | **no**: needs a wire from A1 to SDA ⚠️ |

- **Zero add-on bus (`pi-i2c2`):** 0x41 is the UPS INA219 and 0x42 is not on this bus, so only **0x40, 0x44, 0x45** are free with pads alone.
  The fourth needs the A1-to-SDA wire (0x48), or put all four on the ESP32 bus instead. Check your breakout's pads first ⚠️.
- **ESP32 bus:** 0x41 is free there (0x42 is the driver INA219), but 0x40 is the DFR0760 speech module (on the bus since
  2026-12-21), so pads give only **0x41, 0x44, 0x45**; the fourth is 0x48 (A1-to-SDA wire). The
  [motor card](motor-card.md) uses FL 0x48, FR 0x41, RL 0x44, RR 0x45.
- Never use 0x41 on the Zero's add-on bus or 0x42 on the ESP32 bus.

### Which bus

| Option | Use when | Notes |
|---|---|---|
| **Orange Pi Zero 2W add-on I²C bus `pi-i2c2`** (pin 27 SDA / pin 28 SCL) | Monitoring and logging on the server; no firmware change | Power the modules from **3.3 V**. It also holds the UPS INA219 (0x41) and the HUSKYLENS 2 (0x50), if wired; poll the four INA219s at **10–20 Hz**. **Never `pi-i2c1`** (pins 3/5) |
| **ESP32 I²C bus** (expansion 4-pin header, SDA 32 / SCL 33) | Fast stall cut-off inside custom firmware (reflex layer) | Needs custom firmware. Existing addresses 0x0C, 0x2A, 0x30, 0x39, 0x3C, 0x40 (speech), 0x42, 0x50, 0x69, 0x6B (bus scan 2026-12-21): use 0x41/0x44/0x45/0x48. The host's header pins 3/5 are also on this bus, so the host must keep off it |

Recommended: start on **the Zero's add-on bus** (zero firmware work). Move to the ESP32 bus when the reflex layer is written.

### Wiring and cables

- Make four short **PH2.0 2P pass-through pigtails** (plug ↔ socket) with the shunt (VIN+ → VIN−) in the M+ wire.
  On the motor that uses the **6P** port, cut only the M+ wire of the 6P cable.
- Common ground: the INA219 GND goes to the robot ground (same as the I²C host). The motor wires never connect to it directly.
- Keep the shunt wiring short and twisted with M−; route the I²C away from the motor leads.

## Alternatives

| Option | Verdict |
|---|---|
| **INA3221** 3-channel module (±163.8 mV, signed, 0x40–0x43) | Two boards cover four motors. Fewer modules; breakouts less common. Same reasoning as above |
| **Per side only** (2 × INA219, one per channel before the split) | Half the hardware, but cannot say which wheel of a pair is stuck |
| **ACS712 / ACS723 Hall sensors** | Not recommended: 0.1–0.4 V/A with tens of mA noise is too coarse for 55–450 mA, and they need analog inputs the ESP32 no longer has free |
| **Shunt + ADS1115** | No common low side per motor on an H-bridge, so it needs differential channels and level care. INA219 is simpler |
| **No hardware: UPS INA219 (0x41) − driver INA219 (0x42)** | Available once the host is fitted. Gives a **rough total for all four motors**, not per motor; the 0x42 branch excludes servo/IO loads only approximately ⚠️ |

## Software sketch (Zero add-on bus)

```python
from smbus2 import SMBus

BUS = 4   # /dev/i2c-4 = pi-i2c2 in the wiki's example. LOOK IT UP FIRST (5002800): 3 can be the ESP32's bus
MOTORS = {"FL": 0x40, "RL": 0x44, "FR": 0x45, "RR": 0x48}   # assign after wiring
CAL, CURRENT_LSB = 16384, 25e-6                            # 0.1 ohm, 25 uA LSB
# BRNG 32 V | PG /2 (±80 mV) | BADC 12-bit | SADC 12-bit x32 avg (17 ms) | MODE shunt continuous
CONFIG = (1 << 13) | (0b01 << 11) | (0b0011 << 7) | (0b1101 << 3) | 0b101   # = 0x29ED

def wr(bus, a, reg, v):
    bus.write_i2c_block_data(a, reg, [(v >> 8) & 0xFF, v & 0xFF])

def rd(bus, a, reg):
    hi, lo = bus.read_i2c_block_data(a, reg, 2)
    v = (hi << 8) | lo
    return v - 0x10000 if v & 0x8000 else v

with SMBus(BUS) as bus:
    for a in MOTORS.values():
        wr(bus, a, 0x00, CONFIG)
        wr(bus, a, 0x05, CAL)
    amps = {m: rd(bus, a, 0x04) * CURRENT_LSB for m, a in MOTORS.items()}
```

Derived signals to publish (local mode / ROS `diagnostic_msgs` or a `Float32MultiArray`):

- `stall[m]`: |I| > 0.35 A for > 300 ms while the commanded PWM is non-zero ⚠️ thresholds to tune.
- `imbalance_left / imbalance_right`: (I_front − I_rear) / mean, same side, same PWM.
- `motor_power_W`: I × pack voltage × |duty| (pack voltage from `T:1001.v`) ⚠️ approximate.

## Open items

- Which port carries the second motor of each pair (open question 9) decides where the pigtails go.
- Verify that readings are clean at 100 kHz PWM and in short brake (open question 18).
- Choose thresholds from logged data on the target floors.
