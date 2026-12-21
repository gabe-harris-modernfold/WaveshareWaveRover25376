# Motor card box: print-ready files

PETG snap box for the motor card: 4 × CJMCU INA219 and the rear TB6612FNG module in one flat layer, on the bottom
plate under the battery pack. Design and fit:
[docs/subsystems/drivetrain/motor-card.md](../../../docs/subsystems/drivetrain/motor-card.md).

⚠️ Not yet test-printed. Print the tray first and check the ears against the plate holes, the motor end caps and the
clamps, and that the boards drop onto their pegs, before printing the lid.

| File | Print | Orientation |
|---|---|---|
| `motor_card_tray.stl` | 1 | As exported: floor on the bed, walls, pedestals and bosses up |
| `motor_card_lid.stl` | 1 | As exported: top face on the bed, lip and hold-downs up |
| `*.step` | Solids, for editing in other CAD tools | |

Tray 82.8 × 70 mm over the ears (box 57.4 × 70), 9.75 mm tall, about 11 g solid. Lid 57.4 × 70 mm, 5.15 mm tall over
the lip, about 8 g solid. PETG, 0.4 mm nozzle, 0.2 mm layers, 3 perimeters (the walls are 1.2 mm), ≥ 40 % infill,
**no supports**.

Hardware:

- 4 × M2 × 8 pan-head screws, self-tapping for plastic (or M2 machine screws: they cut their own thread in PETG), up
  through the bottom plate's inner hole of each motor (x ±39.2, |y| 20.1) into the bosses' Ø1.7 × 6.5 pilots
- Take the acrylic insulator sheet off the plate first: the tray takes its place

Checks on the first print:

- The INA219 pegs are Ø2.3 in Ø2.6 holes, with 1 mm of board to the edge assumed for the hole spacing (20.4 × 17.4) ⚠️.
- The TB6612 sits in four corner stops with 0.2 mm play per side.
- The lid's snap bumps stand 0.4 mm proud. If the lid is too stiff to fit, file the bumps; if it is loose, a dab of
  hot glue at one corner holds it.
- The box is 10.95 mm tall with the lid. It needs that much clear under the pack.
