# Geometry

Vendor CAD, drawings and measured dimensions. Large binaries (STEP, STL, F3Z) are stored with **Git LFS**.
Run `git lfs install` before cloning.

| Folder | Files | Notes |
|---|---|---|
| `chassis/` | `WAVE_ROVER_chassis.dxf` / `.pdf`, `WAVE_ROVER_model.stl` | Chassis drawing (A0 sheet, 1:1, mm) and full 3D model |
| `mounting-plate/` | `WAVE_ROVER-EP_mounting_plate.dxf` / `.pdf` | Expansion plate (A4 sheet, mm) |
| `driver-board/` | `General_Driver_for_Robots.dxf`, `_dimensions.pdf`, `.step` | 65 × 65 mm board |
| `ups-module/` | `UPS_Module_3S.dxf`, `.step` | 60 × 93 mm board |
| `motor-n20/` | `DCGM-N20-12V-EN-200RPM.dxf` / `.pdf`, `_GM12-N20-BBR-298-10D.step` | N20 encoder motor (same frame as stock) |
| `rasprover-reference/` | `RaspRover_PI4B_AI_Kit.*`, `RaspRover_PT_PI4B_AI_Kit.*` (`.step`, `.f3z` Fusion 360, `.dxf`, `.pdf`) | Same chassis with Pi kit and optional pan-tilt. Best full-assembly reference |
| `unihiker-k10/` | `UNIHIKER_K10_DFR0992.step`, `.stl` | UNIHIKER K10, 51.6 × 83 × 11 mm (owned add-on) |
| `dfr1216-expansion/` | `DFR1216_dimension.pdf`, `DFR1216_layout.pdf` | K10 expansion board, 88 × 65 mm, 4 × M3 on 80 × 48 mm (owned add-on) |
| `dfr0969/` | `DFR0969_dimension.png`, `_board_front_overview.png`, `_board_back_overview.png`, `_led_*.png` | DFRobot DFR0969 2-way 18650 holder, 103.5 × 48 mm, 4 × holes on 95.5 × 33 mm (owned add-on). **No STEP is published**: the parametric model is in `cad/wave_rover_cad/battery_holder.py`. Images © DFRobot ([notes](../hardware/schematics/DFR0969_DFRobot.md)) |
| `huskylens2/` | `HUSKYLENS2_SEN0638_V1.0.step`, `HUSKYLENS2_bracket_installation_guide.pdf` | HUSKYLENS 2, 70 × 58 × 19 mm (part of the robot) |

Measured values extracted from these files: [dimensions.md](dimensions.md).

## Frames (REP-103 / REP-105)

| Frame | Definition |
|---|---|
| `base_footprint` | Ground projection of the chassis centre |
| `base_link` | Chassis centre at axle height (z = wheel radius 0.040 m above ground). x forward, y left, z up |
| `<pos>_wheel` | Wheel centres at (±0.0485, ±0.0625, 0) with the firmware track; the vendor STL has ±0.06495 |
| `imu_link` | Driver-board IMU (offset TBD) |
| `laser` | LiDAR on the expansion plate (offset TBD) |

## Parametric model

A CadQuery model rebuilt from these files, with every dimension as a parameter: [`cad/`](../cad/README.md).

## Viewing

- DXF: LibreCAD, QCAD, AutoCAD, or `python -m ezdxf view file.dxf`.
- STEP / F3Z: FreeCAD, Fusion 360, Onshape.
- STL: any slicer / viewer, or GitHub's built-in STL viewer.
