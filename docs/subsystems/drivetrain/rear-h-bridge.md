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

**Not included:** encoders (the board still has only two inputs), ESP32 GPIO (free GPIO is about 0, see
[controller §11](../controller/README.md#11-spare-capacity-and-upgrade-paths)), or any `T:` command (`T:1` and `T:13` are
left/right only).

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
- **VM headroom is thinner.** A full 3S pack is 12.6 V against a 13.5 V maximum (0.9 V margin). The onboard chip allows 15 V.
  Charger overshoot or regen spikes matter more here ⚠️.
- **3.3 V logic** is inside the 2.7–5 V range, so the ESP32 can drive it directly. The page does not say so explicitly ⚠️.
- **Control needs about 7 signals** (6 plus STBY, which could be tied high) and the ESP32 has no free GPIO. Options:
  a PCA9685 I²C PWM board (3 channels per bridge), or an I²C GPIO expander for the direction pins plus the PCA9685
  for PWM. Both sit on the ESP32 I²C bus. Check the addresses against the existing devices first (0x0C, 0x3C, 0x42, 0x6B, 0x77).
- Get the pin names and order from the Adafruit Learn guide before wiring, since the product page doesn't give them.
- Power VM from the `DC_IN` rail (the same one the onboard TB6612 uses) and fuse it. Share ground with the driver board.

## To do

1. Settle the control path (PCA9685 plus GPIO expander, or other) and check bus addresses.
2. Set up the firmware toolchain. This is in progress under [`firmware/`](../../../firmware/README.md).
3. Add a four-wheel command in firmware and update `core/wave_rover/kinematics.py` and the ROS driver.
4. Bench-test with the wheels off the ground before driving on the floor.
