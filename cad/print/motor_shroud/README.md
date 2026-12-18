# Motor shroud: print-ready files

PETG motor shroud and bracket for the WAVE ROVER's N20 motors. Design, fit and installation:
[docs/subsystems/drivetrain/motor-shroud.md](../../../docs/subsystems/drivetrain/motor-shroud.md).

⚠️ Not yet test-printed. Print one set, check it on the robot, then print the rest.

| File | Print | Orientation |
|---|---|---|
| `motor_shroud_hood.stl` | 4 (stock GF12-N20 motors) | As exported: flange on the bed |
| `motor_shroud_hood_encoder.stl` | 4 instead, for DCGM-N20-12V-EN encoder motors | As exported: flange on the bed |
| `motor_shroud_clip.stl` | 4 (fits both hoods) | As exported: standing on its outboard face |
| `motor_slot_plug.stl` | 4 (fits the shroud and the stock clamp) | As exported: lip on the bed, stem up |
| `motor_shroud.step` / `motor_shroud_encoder.step` | Hood and clip (and, in `motor_shroud.step`, the plug) as solids, for editing in other CAD tools | |

PETG, 0.4 mm nozzle, 0.2 mm layers, 3 perimeters, ≥ 40 % infill, no supports, elephant-foot compensation
0.15–0.2 mm. Hardware: 4 × M2 × 8 screws per motor (16 total), fitted from under the bottom plate.
The slot plug needs no hardware: it is pressed into the wall-tab slot from under the bottom plate (crush ribs
hold it; slot 2.28 mm wide, measured). If it is loose, add a drop of glue under the lip.

Regenerate (after changing parameters) with `python cad/shroud.py` and
`python cad/shroud.py --set drivetrain.encoder=true --out cad/out/shroud_encoder`, then copy from `cad/out/`.
