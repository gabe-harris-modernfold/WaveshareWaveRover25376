# Construction to-do

Hands-on build work still to do on the rover: wiring, mounting, printing. Unknown facts go in
[open questions](../ai-context/open-questions.md) instead.

## 1. Connect the UPS battery monitor to the ESP32

**Why:** the UPS Module 3S has its own INA219 at **0x41** that sees the whole battery current, motors included, both
charging and discharging. The driver board's INA219 (0x42) sees only the 5 V branch. Nothing reads 0x41 today.

**Wiring**

- [ ] Find the 4 × 2 I²C header on the UPS board. It is at the end opposite the power connectors
      ([pinout picture](../images/ups-module-3s/UPS-Module-3S-details-inter.jpg)).
- [ ] Check that the UPS solder jumper marked "I2C" is on **3V3**, before connecting anything. Waveshare lists 3.3 V as
      the default ([product page](https://www.waveshare.com/ups-module-3s.htm)), so it should need no change.
- [ ] Read the marking on the shunt, the large resistor beside the INA219 (chip 4 in
      [this picture](../images/ups-module-3s/UPS-Module-3S-details-intro.jpg)): **R010** = 0.01 Ω, **R100** = 0.1 Ω.
      Waveshare's sources disagree, and the wrong value makes every current reading 10 times off
      ([power](../subsystems/power/README.md#ups-monitor-shunt-001-or-01-ω)).
- [ ] Rover off, cells and charger disconnected: run three wires to the ESP32 I²C bus (SDA 32 / SCL 33, the P1
      expansion header): **SDA, SCL, GND**. Leave the UPS 3V3 and 5V pins empty; both boards make their own.
      Go by the labels printed on the board: the picture and the
      [schematic](../../hardware/schematics/UPS_Module_3S.md) number the pins in opposite order.

**Checks**

- [ ] Rover switch on: a full bus scan, `{"T":145}`, lists 0x41 and every device it listed before.
- [ ] USB power only, rover switch off: scan again. The UPS monitor and its 4.7 kΩ pull-ups then have no supply and
      could drag the shared bus down ⚠️ (read from the schematic, not tested).
- [ ] Power off: measure SDA to 3V3 and SCL to 3V3. This adds a pair of pull-ups; keep the total at about 1.5 kΩ or
      more ([how](../subsystems/drivetrain/current-sensing.md)).

**Goes with it**

- [ ] The planned [motor card](../subsystems/drivetrain/motor-card.md) also puts its front-right sensor at 0x41. Move
      that one before both are on the bus, for example to 0x49 (A1 to SDA, A0 to Vcc) ⚠️ not checked on a board.
- [ ] Firmware: read 0x41 and report pack current and charge direction. Not written. Calibrate for
      the shunt value read above. With R100 it tops out at ±3.2 A; with R010 the ±80 mV range gives ±8 A.
- [ ] Rover Deck: show pack current, and detect "charger, no cells" without the manual setting. Not written.

Background: [power](../subsystems/power/README.md).
