# Motor card (4 × INA219 + rear TB6612 in a printed snap box)

**Status: designed in CAD, nothing printed, wired or tested (⚠️).** The box is fit-checked against the rover model only.

The motor card puts the two motor upgrades in one place: a current sensor in each motor's lead
([current-sensing.md](current-sensing.md)) and the second H-bridge that drives the rear motors on their own
([rear-h-bridge.md](rear-h-bridge.md)). All five boards lie **flat, side by side, in one layer**, in a printed PETG
snap box on the bottom plate **under the battery pack**, centred between the front and rear motors (owner,
2026-12-21). The pack hangs at least 15 mm above the plate ([power](../power/README.md#mounting-in-the-chassis)), and
the box is 11 mm tall.

A two-layer box in the nose was designed first and dropped: it needed a shelf, three parts, 16 mm posts printed on
support, and it sat within 0.5–1.1 mm of the nose leg and the pack's front end. Under the pack, one layer fits with room
for pedestals and wire channels, the motor leads are short and even, and the weight sits low and central.

Model: [`cad/wave_rover_cad/motor_card.py`](../../../cad/wave_rover_cad/motor_card.py), parameters in the `MotorCard`
group of [`cad/wave_rover_cad/params.py`](../../../cad/wave_rover_cad/params.py). Build, check and export:

```powershell
python cad/motor_card.py --render
```

That writes the two print files (STL + STEP), `report.json` (heights, outline, board positions, clearances,
interference) and previews to `cad/out/motor_card/` (git-ignored). Print-ready files, settings and hardware: [`cad/print/motor_card/`](../../../cad/print/motor_card/). It builds the rover as it is now: driver board on the
[driver plate](../controller/driver-plate.md), pack 15 mm up, and the acrylic insulator sheet taken out
(`--set motor_card.on_sheet=true` stands the tray on it instead, 1 mm higher).

| Box with lid | Lid off | Under the pack (right side, front to the left) |
|---|---|---|
| ![box](../../../cad/docs/motor_card_box.png) | ![open](../../../cad/docs/motor_card_box_open.png) | ![side](../../../cad/docs/motor_card_side.png) |

![top, pack hidden, rear at the top](../../../cad/docs/motor_card_top.png)

## Parts on the card

| Part | Qty | Size (owner calipers, 2026-12-21) | Notes |
|---|---|---|---|
| CJMCU INA219 breakout | 4 | 25 × 22 × 1.6 mm PCB, tallest part 3.2 mm, 4 × Ø2.6 corner holes 20.4 × 17.4 apart ⚠️ | 0.1 Ω shunt. Header along the 25 mm side: Vcc, Gnd, Scl, Sda, Vin−, Vin+. [Details](current-sensing.md#part) |
| TB6612FNG module (red clone) | 1 | 20 × 20 × 1.6 mm PCB, tallest part 3.45 mm, no holes | J2 VM, VCC, GND, AO1, AO2, BO2, BO1, GND; J1 PWMA, AIN2, AIN1, STBY, BIN1, BIN2, PWMB, GND. [Details](rear-h-bridge.md#part-on-hand-3--generic-tb6612fng-modules-ordered-2026-12-16) |
| 10 kΩ resistor | 3 | | Pull-downs on AIN1, BIN1, BIN2 |
| 4.7 kΩ resistor | 1 | | Pull-down on AIN2 (GPIO5, strapping pin) |
| Fuse | 1 | rating not chosen ⚠️ | In VM, ahead of the module's 16 V tantalum |

No headers: every wire is soldered straight to the boards, which keeps the layers thin.

## Wiring

> **Reminder for install day: wire the 3S power module's I²C battery monitor too.** While the pack is out for the card,
> run SDA, SCL and GND from the UPS Module 3S's I²C header to the ESP32 bus. Steps and checks:
> [construction to-do, item 1](../../project/construction-todo.md#1-connect-the-ups-battery-monitor-to-the-esp32).
>
> **Before soldering the card:** that monitor is at **0x41**, the address FR has below. Give FR another one first, for
> example 0x49: A0 pad bridged as planned, plus the chip side of A1 wired to SDA
> ([TI datasheet](../../../hardware/datasheets/INA219_TI.pdf) Table 1: A1 = SDA, A0 = VS+). The breakout's pads are not
> checked with a meter ⚠️. FR's SDA hole already takes two chain wires, so plan where the extra wire goes. The address
> check then lists 0x41 (the power module), 0x44, 0x45, 0x48 and 0x49.

How each lead runs, with the pull-downs and the boards' places in the box as insets:

![Motor card wiring explainer](../../images/drivetrain/motor-card-wiring.svg)

The same circuit as a schematic (nets of the same name connect):

![Motor card schematic](../../images/drivetrain/motor-card-schematic.svg)

The same wiring drawn over a photo of the printed tray with the boards laid in (owner, 2026-12-21; front, the TB6612
end, at the top), with a numbered wire list that follows the table below. The lettered steps (A–G) are the address
pads, the plug and ground checks to do before soldering, and the bus scan to do last:

![Motor card wiring over the tray photo](../../images/drivetrain/motor-card-wiring-photo.svg)

Only the voltage lines from that drawing, one colour per net, each traced from its driver-board pin to every pin it
reaches: VBAT (9–12.6 V) goes only to F1 → VM; 3V3 comes in on the splitter's VCC and follows the chain to all four
INA219s and the TB6612's VCC, PWMA, STBY, PWMB; GND comes in on the splitter's GND and H5-3; each motor's current runs bridge → Vin+ → shunt → Vin− → M+ → M− → bridge:

![Motor card voltage lines traced](../../images/drivetrain/motor-card-power-trace.svg)

| Card lead | From (driver board) | To on the card |
|---|---|---|
| Power, 2 wires | H5 or H6 (serial-servo header, unused on the WAVE ROVER): pin 2 `DC_IN` (after SW1 and the reverse-polarity FET), pin 3 GND. Leave pin 1 DATA empty | Fuse → VM; J2 GND (bottom pin) |
| Control, 4 wires | The loose **1 × 6 Dupont plug**: GPIO5 (board pad P3-1), GPIO16 (P3-4), GPIO27 (P3-5), GPIO4 (H2-1). **Its pin order is not recorded ⚠️** ([open question 40](../../ai-context/open-questions.md)): meter and label it first. **Leave `CP_RX` (P3-6) and `U0RX` (P3-7) unconnected**: `U0RX` is the host's link to the ESP32. 3V3 and GND come from the chain, not from here | AIN2, AIN1, BIN1, BIN2 |
| I²C chain, 4 wires | One free port on the I²C splitter (ESP32 bus): VCC, GND, SCL, SDA | Splitter → **RL → RR → FR → FL**, by pin name (the order flips across the box). FR → FL carries only Scl and Sda; Vcc and Gnd get there through the TB6612 (next two rows) |
| 3V3, on the card | | FR Vcc → TB6612 VCC → PWMA → STBY → PWMB → FL Vcc |
| GND, on the card | | FR Gnd → TB6612 J2 GND (third pin); J1 GND → FL Gnd |
| Front motors in, 2 wires | MOTOR-A1 pin 2 MA1, MOTOR-B1 pin 2 MB1 | FL Vin+, FR Vin+ (header pins) |
| Front motor returns, 2 wires, **not through the card** | MOTOR-A1 pin 1 MA2, MOTOR-B1 pin 1 MB2 | Nothing: they run straight from the FL and FR motors' M− to the driver board |
| Motor outputs, 6 wires | | FL and FR: header Vin− → motor M+, out the front notches. RL: AO1 → RL Vin+ (header), big Vin− hole → motor M+, AO2 ← motor M−. RR: BO2 → RR Vin+ (header), big Vin− hole → motor M+, BO1 ← motor M−. The rear four leave by the rear side notches; the upper pad of each TB6612 pair feeds the sensor |

Each motor's path: bridge output → Vin+ → shunt → Vin− → motor M+ → motor M− → back to the bridge.

- **Why one chain:** I²C, 3V3 and GND are buses, so they can hop from board to board. That leaves 12 leads through the
  rear notch instead of 18, and no hole takes more than two wires. FL is last because its SDA hole also takes the A1
  address wire. P1 (the splitter) and P3-2 are the same `VDD3V3` rail, so the TB6612's logic can run from the chain.
- **Label the 1 × 6 plug first:** power off, beep each plug pin to the board pads H2-1 (GPIO4), P3-1 (GPIO5), P3-4
  (GPIO16) and P3-5 (GPIO27).
- **Check before soldering:** the TB6612 module's J1 GND and J2 GND pins must beep together ⚠️; FL's ground and the
  pull-downs depend on it. Solder the H5-3 GND lead well, in the same gauge as VM: if it opened, the rear motor current
  would return through the thin chain ground.
- **Addresses (ESP32 bus):** FL **0x48** (A1 wired to SDA, A0 open), FR 0x41, RL 0x44, RR 0x45 (A0/A1 pads). 0x40 is
  taken: the DFR0760 speech module is on the bus there (bus scan 2026-12-21) and its address is not settable ⚠️, so
  FL moved off it. 0x42 is the driver board's INA219. Pads alone give only 0x40/0x41/0x44/0x45, so FL needs one short
  wire from its A1 pin to SDA. A0 and A1 are printed next to their pads: bridge A0 on FR, A1 on RL, both on RR. On FL
  leave both open and wire the **chip side** of the A1 pair to SDA. That side should read about 10 kΩ to Gnd, and the
  other should beep to Vcc ⚠️; soldering SDA to the Vcc side would hold the whole bus high.
- **Address check:** before the 1 × 6 plug and the fuse go in, `{"T":145}` must list 0x41, 0x44, 0x45 and 0x48.
- **Pull-ups:** measure first. With everything on the bus and the power off, measure SDA and SCL to 3V3. About
  1.5 kΩ or more: keep every INA219's two 10 kΩ pull-ups. Under that: take them off one board at a time until it is
  ([how](current-sensing.md#part), open question 17).
- **Drive/brake on the rear motors:** for forward, hold IN1 high and send inverted PWM on IN2. The motor then alternates
  drive and short brake, as on the onboard bridge, so front and rear keep the same speed curve. Both pins low is coast.
- **Boot safety:** the pull-downs hold all four IN lines low (coast) until the firmware takes over. GPIO5 may toggle
  during boot ⚠️; scope it through a reset and a flash before driving.
- **Lights command:** stock `T:132` (X on the Steam Deck, the web page's light buttons) sets GPIO4 and GPIO5, which here
  would run both rear motors at full power, and neither the heartbeat nor a stop command would clear it. The project
  firmware ignores `T:132` and holds all four pins low (`REAR_BRIDGE_PINS` in `ugv_config.h`, 2026-12-22; on the
  rover since that day, build `b55f98e-pins-nosleep`). **The four pins have not been measured, nor `T:132` tried, on the
  rover ⚠️**: meter them low before connecting the 1 × 6 plug to the card. Never connect the card to a rover running
  the stock firmware. A rollback or a restored backup brings the old behaviour back.
- **Failsafe:** the firmware heartbeat stop and any e-stop must drive GPIO16, 5, 27 and 4 low.

## Box

Plan inside the walls, front at the top:

```
          +y (left)                              -y (right)
 front:   INA FL   (0x48)     TB6612              INA FR   (0x41)
 rear:    INA RL   (0x44)     spare: fuse,        INA RR   (0x45)
                              leads to the deck
```

Each sensor sits on the side of its own motor. The TB6612 drives the rear motors through the two INA219s right behind it.

Two printed parts, PETG, both flat on the bed with no support:

| Part | What it does | Print | Mass (100 % infill) |
|---|---|---|---|
| **Tray** | Floor, walls, four ears with bosses, 3 mm pedestals with pegs under each INA219's corners, two 3 mm ribs and four corner stops for the TB6612, a wire channel between the rows, five wire exits, four snap windows | Floor on the bed | 10.9 g |
| **Lid** | Plate on the wall tops, a lip inside the front and rear walls whose bumps snap into the windows, rings over the INA219 pegs and ribs on the TB6612's free edges that hold the boards down | Top face on the bed | 7.6 g |

- **Mounting:** four ears to bosses (Ø4.4) on the inner hole column of **all four motors**, x ±39.2, |y| 20.1.
  **M2 × 8 from below**, self-tapping into Ø1.7 × 6.5 pilots, as the motor shrouds. The box comes off with the bottom
  plate when the cells are changed; only the leads up to the driver board need slack.
- **Outline:** 57.4 × 70.0 × 10.95 mm (x ±28.7, y ±35), centred under the pack.
- **Inside, bottom to top:** floor 1.2, **3.0 pedestals**, PCB 1.6, tallest part 3.45, 0.5 clear, lid 1.2.
- **Pedestals (owner, 2026-12-21):** every board stands 3 mm off the floor, so the solder joints underneath have room
  and wires can run under the boards.
- **Wire channel:** the two rows are 4 mm apart, a channel across the whole box. The spare bay in the middle of the
  rear row joins it to the rear-centre exit.
- **Wire exits** (slots from 1 mm above the floor to the top of the walls, closed by the lid, so wires leave at the
  height they run under the boards): front wall at y ±20 (8 mm wide) toward the front
  motors, rear wall at y ±20 toward the rear motors, and a 14 mm one in the middle of the rear wall for the 12 leads up
  to the driver board (power 2, control 4, I²C chain 4, front-motor inputs 2). The front motors' M− leads skip the card and
  go straight to the driver board. Their route up past the pack is not checked ⚠️.
- Heat is not a problem: about 0.2 W from the TB6612 with both rear motors at stall, 20 mW per shunt, and the lid
  keeps the cells off the boards.

## Fit check (model)

From `report.json` (heights above the bottom plate's top face). The pack hangs 15 mm up (owner, "at least 15",
`electronics.ups_floor_gap`); the acrylic insulator sheet is out.

| Item | Value |
|---|---|
| Lid top / pack underside | 10.95 / 15.0: **4.05 clear** |
| Side walls → box | 1.0 each side |
| Motor cans → bosses | 1.1 (all four) |
| Motor end caps → ears | 1.65 |
| Stock clamps → box | 2.1 |
| Collisions | **None** |

The clearance under the pack depends on the owner's estimate. If the real gap is under about 12 mm, drop the
pedestals to 2 mm (`motor_card.tail`) or the lid to 1.0.

## Open points

- Measure the real gap under the pack (cells or holder) and check for wires hanging into it: the box needs 11 mm, 12 on the sheet.
- Print the tray and check the ears on the rover: the hole column, the motor end caps, the clamps.
- Pick the fuse rating (two rear motors at stall ≈ 0.9 A).
- The INA219 hole spacing assumes 1 mm of board between hole and edge ⚠️.
- Firmware: a four-wheel command, the INA219 reads and stall cut-off, the rear pins in the heartbeat stop
  ([rear-h-bridge.md](rear-h-bridge.md#to-do)).
- Which port each motor uses (open question 9) decides which leads come to the card.
