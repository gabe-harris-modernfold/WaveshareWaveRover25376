# Second (rear) H-bridge

**Status: plan only, nothing built or tested (⚠️).** It needs custom firmware, see [firmware](../firmware/README.md).

## Why

The General Driver has one TB6612FNG with two channels. Channel A drives both left motors in parallel and channel B
both right motors ([mecanum.md](mecanum.md#why-the-stock-board-cant-strafe)). A second bridge on the rear motors makes
all four wheels independent.

| Feature | Notes |
|---|---|
| Independent front/rear wheel control | Different speed or direction per wheel. The stock board cannot do this |
| Mecanum strafe and diagonals | Only with mecanum wheels. [Not recommended](mecanum.md#recommendation) on this chassis |
| 2WD modes | Front-only or rear-only drive: less skid-steer scrub when turning, lower battery use, limp-home if one motor fails |
| Per-wheel diagnostics | Spin one motor at a time to find a dead or binding gearbox. With the [INA219s](current-sensing.md), detect stall or slip per wheel |
| Current headroom | Each TB6612 channel is 1.2 A avg / 3.2 A peak. Splitting the pair halves the load per channel (N20 stall 0.45 A each), which helps with bigger motors |
| Redundancy | One failed bridge no longer takes out a whole side |

**Pulling force: no gain from the bridge itself.** Torque comes from the motors and the grip from the tyres. Rough
estimate: 0.7 kg·cm stall on an 80 mm wheel is about 0.17 kgf per wheel, about 0.7 kgf for all four, and 860 g on rubber
limits traction to a similar figure (under 1 kgf) ⚠️. Running near stall also overheats the N20s and loads the small gear train.
Derivation and the open measurement: [robot-spec](../../ai-context/robot-spec.md#drivetrain), [open question 22](../../ai-context/open-questions.md).
The extra current headroom only pays off with higher-torque motors ([BOM #2](../../bom.md#5-upgrade-suggestions)).

**Not included:** encoders (the board still has only two encoder inputs, and the preferred control path below uses
encoder B's pins), or any `T:` command (`T:1` and `T:13` are left/right only).

## Part on hand: 3 × generic TB6612FNG modules (ordered 2026-12-16)

The owner bought three generic TB6612FNG driver modules instead of the Adafruit board below, and checked the listing:
**VM max 15 V**, which covers the 12.6 V pack. Seller, pin order and header type are not recorded yet ⚠️; record them
in the [BOM](../../bom.md#4a-owned-add-ons-this-unit) when the parts arrive. Before wiring: confirm STBY is pulled
high or driven, tie grounds with the driver board, power VM from `DC_IN` through a fuse, and test with no wheels on the
ground. Nothing is built or tested (⚠️).

## Candidate part: Adafruit TB6612 breakout (product 2448)

Source: <https://www.adafruit.com/product/2448>, read 2026-12-16.

| Item | Value (from the product page) |
|---|---|
| Name | TB6612 1.2A DC/Stepper Motor Driver Breakout Board |
| Price / stock | $6.95 for 1–9, in stock on 2026-12-16 |
| Chip / channels | TB6612, two full H-bridges. Two digital inputs per bridge, one PWM input per bridge, a STBY enable pin with a pull-up |
| Motor supply (VM) | 4.5 V to 13.5 V, separate from logic. Polarity-protection FET on VM, built-in kickback diodes |
| Logic (VCC) | 2.7 V to 5 V |
| Current | 1.2 A per channel continuous. Peak about 3 A for roughly 20 ms |
| Size / mass | 27 × 19 × 3 mm, 1.8 g. Header strip supplied, **not soldered** |
| Not on the page | PWM frequency limit, pin names and order, explicit 3.3 V statement |

Fit for this robot:

- **Same chip as the onboard driver**, so the limits match (1.2 A avg per channel) and the firmware pattern is the same
  (AIN1/AIN2/PWMA, BIN1/BIN2/PWMB).
- **VM headroom is thin, the same as the onboard driver.** A full 3S pack is 12.6 V against a 13.5 V maximum (0.9 V
  margin). Adafruit's 13.5 V is the chip's recommended operating maximum; 15 V is the absolute maximum
  ([datasheet](../../../hardware/datasheets/TB6612FNG_Toshiba.pdf) p. 3), so the onboard TB6612 has the same margin.
  Charger overshoot or regen spikes matter ⚠️.
- **3.3 V logic** is inside the 2.7–5 V range, so the ESP32 can drive it directly. The page does not say so explicitly ⚠️.
- Get the pin names and order from the Adafruit Learn guide before wiring, since the product page doesn't give them.
- Power VM from the `DC_IN` rail (the same one the onboard TB6612 uses) and fuse it. Share ground with the driver board.

## Control path

The usual wiring needs 6 signals plus STBY. Two ways to get them from the ESP32.

### Preferred: 4 direct GPIO, two-pin drive (no extra boards) ⚠️ not built

**Spare pins.** Four output-capable pins are idle on the WAVE ROVER with stock features, and all are on headers
([schematic](../../../hardware/schematics/General_Driver_for_Robots.md), [GPIO map](../controller/README.md#3-esp32-gpio-map)):

| GPIO | Header pin | Series R | Normally used for | Cost of taking it |
|---|---|---|---|---|
| 16 | P3-4 (also H4-3) | none on P3 (10 Ω on H4) | Encoder B phase 2 | None: WAVE ROVER has no encoders |
| 27 | P3-5 (also H4-4) | none on P3 (10 Ω on H4) | Encoder B phase 1 | None: WAVE ROVER has no encoders |
| 5 | P3-1 | 10 Ω (R19) | `T:132` IO5 PWM | Lose IO5 for lights or buzzer. **Boot strapping pin**, see below |
| 4 | H2-1 (servo header) | 10 Ω (R46) | PWM servo, `T:132` IO4, optional LiDAR RX jumper | Lose the PWM servo port and the LiDAR jumper option |

P3 also carries 3V3 (pin 2) and GND (pin 3), so one 7-pin lead plus H2 covers it. The encoder clamp zeners D4–D7 are
not fitted, so nothing loads 16/27 except the firmware's optional pull-ups.

**Two-pin drive.** The TB6612 truth table ([datasheet](../../../hardware/datasheets/TB6612FNG_Toshiba.pdf) p. 4) gives,
with PWMx and STBY held high:

| IN1 | IN2 | Output |
|---|---|---|
| H | L | CW |
| L | H | CCW |
| L | L | Off (high impedance, coast) |
| H | H | Short brake |

So tie **PWMA, PWMB and STBY to 3V3** on the breakout, and drive each motor with two GPIO. To go forward, hold IN2 low
and send LEDC PWM on IN1: the output alternates drive and coast. Reverse swaps the pins. Both low is stop, both high
is brake. That is 4 pins for the two rear motors. The datasheet's fPWM limit is 100 kHz; use the same 100 kHz as the
onboard driver or lower (e.g. 20 kHz). The ESP32 has 16 LEDC channels and the stock firmware uses 5–8, so four more fit.
Drive/coast PWM gives a slightly different speed curve from the front's drive/brake PWM at the same duty, so expect
to trim front against rear ⚠️.

**Boot safety (important).** The TB6612 inputs have only 200 kΩ internal pull-downs (datasheet p. 2). During reset the
ESP32 pins float, and GPIO5 is a strapping pin with an internal pull-up that wins against 200 kΩ, so its motor could
twitch at power-up and during every reset or flash ⚠️. Fit **10 kΩ pull-downs to GND on all four IN lines** and
put GPIO5 on the same motor as a non-strapping pin. That keeps both inputs low (coast) until the firmware takes over.
GPIO5's strap only selects SDIO slave timing, which this board doesn't use, so pulling it low is harmless.

**Failsafe.** The heartbeat stop and any emergency stop in the firmware must also drive these four pins low.
Otherwise the rear wheels keep running after a link loss.

### Fallback: I²C expansion

If IO4/IO5 must stay free (PWM servo, lights), put a PCA9685 I²C PWM board (3 channels per bridge) or a PCA9685 plus
an I²C GPIO expander on the ESP32 I²C bus. Check the addresses against the existing devices first (0x0C, 0x3C, 0x42,
0x6B, 0x77). This costs a board, a bus that the IMU already shares, and slower updates.

## To do

1. Check on the board with a meter that P3-4/P3-5 reach GPIO16/27 and that the firmware leaves them unclaimed.
2. Wire the breakout with PWMx/STBY tied high and 10 kΩ pull-downs on the IN lines. Scope the IN lines through a reset
   and a flash to confirm they stay low.
3. Set up the firmware toolchain. This is in progress under [`firmware/`](../../../firmware/README.md).
4. Add a four-wheel command in firmware, include the rear pins in the heartbeat stop, and update
   `core/wave_rover/kinematics.py` and the ROS driver.
5. Bench-test with the wheels off the ground before driving on the floor.
