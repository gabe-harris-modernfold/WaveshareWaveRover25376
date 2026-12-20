"""Build the AMG8833 thermal IR breakout (the owned GY-AMG8833 board) on its own, for designing its mount.

    python cad/amg8833.py                       # STEP + STL + report
    python cad/amg8833.py --render              # plus previews
    python cad/amg8833.py --set amg8833.plug=false

Writes to cad/out/amg8833/ (git-ignored):
    amg8833_board.step  coloured assembly, board frame: origin midway between the two mounting holes on the sensor
                        face, +z out of the sensor face, +y towards the hole edge (header at -y)
    amg8833_board.stl   everything fused, same frame
    report.json         envelope, hole and pin positions from the origin, lens position from the origin
    render_*.png        (--render) iso, sensor face, back

Dimensions: the `amg8833` group of params.py (AMG8833Board). Docs: docs/subsystems/sensors/README.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import cadquery as cq  # noqa: E402

from wave_rover_cad import load_params  # noqa: E402
from wave_rover_cad.amg8833 import board_parts, envelope, hole_centres, origin, pin_positions  # noqa: E402
from wave_rover_cad.geom import union_all  # noqa: E402
from wave_rover_cad.mesh import render, to_mesh  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--set", action="append", default=[], metavar="GROUP.NAME=VALUE")
    ap.add_argument("--out", default=str(HERE / "out" / "amg8833"))
    ap.add_argument("--render", action="store_true")
    args = ap.parse_args(argv)

    p = load_params(args.config, args.set)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    parts = board_parts(p)
    asm = cq.Assembly(name="amg8833_board")
    for name, (shape, colour) in parts.items():
        asm.add(shape, name=name, color=cq.Color(*colour))
    asm.export(str(out / "amg8833_board.step"))
    to_mesh(union_all(s for s, _ in parts.values())).export(out / "amg8833_board.stl")

    b = p.amg8833
    ox, oy = origin(b)
    report = {
        "frame": "origin midway between the mounting holes on the sensor face, +z out of the sensor face, "
                 "+y towards the hole edge (header at -y)",
        "envelope": envelope(p),
        "holes_from_origin": [[round(x - ox, 2), round(y - oy, 2)] for x, y in hole_centres(b)],
        "hole_d": b.hole_d,
        "pins_from_origin": {n: [round(x - ox, 2), round(y - oy, 2)] for n, (x, y) in pin_positions(b).items()},
    }
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

    if args.render:
        meshes = [(to_mesh(s, tol=0.01), c) for s, c in parts.values()]
        render(meshes, out / "render_iso.png", "iso", width=900)
        render(meshes, out / "render_sensor_face.png", "top", width=900)
        flipped = [(to_mesh(s.rotate(cq.Vector(), cq.Vector(0, 1, 0), 180), tol=0.01), c) for s, c in parts.values()]
        render(flipped, out / "render_back.png", "iso", width=900)
        print(f"renders in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
