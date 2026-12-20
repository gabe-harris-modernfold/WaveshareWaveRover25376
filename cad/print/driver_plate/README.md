# Driver plate: print-ready files

PETG plate that carries the General Driver for Robots (components down, headers up) and the I²C expansion board in
front of it, on the four 13.21 mm brass standoffs in the deck. Design and fit:
[docs/subsystems/controller/driver-plate.md](../../../docs/subsystems/controller/driver-plate.md).

⚠️ Not yet test-printed. Print it, check the hole spacing against the standoffs and both boards, then fit them.

| File | Print | Orientation |
|---|---|---|
| `driver_plate.stl` | 1 | As exported: flat side on the bed, posts up |
| `driver_plate.step` | Solid, for editing in other CAD tools | |

93 × 95 mm footprint, 19 mm tall (3 mm plate + 16 mm driver-board posts), about 18 g solid. PETG, 0.4 mm nozzle, 0.2 mm layers,
3 perimeters, ≥ 40 % infill, no supports.

Hardware:

- 12 × M3 × 6 pan-head screws: 4 through the ears (Ø3.4) into the standoffs, 4 through the driver board and 4 through
  the I²C board, threading straight into the posts' Ø2.5 × 6 pilots (no inserts ⚠️; open the pilots to Ø2.6–2.7 if
  too stiff)
- Both boards have Ø3.0 holes: M3 passes only just. On the I²C board the M3 heads sit about 0.25 mm onto the edge of the
  Dupont header housings. See `docs/subsystems/controller/driver-plate.md`
