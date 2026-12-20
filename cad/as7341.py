"""Build the AS7341 spectral breakout (the owned generic board) on its own, for designing its mount.

    python cad/as7341.py                       # STEP + STL + report
    python cad/as7341.py --render              # plus previews
    python cad/as7341.py --set as7341.plug=false

Writes to cad/out/as7341/ (git-ignored):
    as7341_board.step   coloured assembly, board frame: origin at the mounting hole on the sensor face, +z out of the
                        sensor face, +y towards the sensor edge
    as7341_board.stl    everything fused, same frame
    report.json         envelope, pin positions from the hole, chip position from the hole
    render_*.png        (--render) iso, sensor face, back

Dimensions: the `as7341` group of params.py (AS7341Board). Docs: docs/subsystems/sensors/README.md.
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
from wave_rover_cad.as7341 import board_parts, envelope, hole_centre, pin_positions  # noqa: E402
from wave_rover_cad.geom import union_all  # noqa: E402
from wave_rover_cad.mesh import render, to_mesh  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--set", action="append", default=[], metavar="GROUP.NAME=VALUE")
    ap.add_argument("--out", default=str(HERE / "out" / "as7341"))
    ap.add_argument("--render", action="store_true")
    args = ap.parse_args(argv)

    p = load_params(args.config, args.set)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    parts = board_parts(p)
    asm = cq.Assembly(name="as7341_board")
    for name, (shape, colour) in parts.items():
        asm.add(shape, name=name, color=cq.Color(*colour))
    asm.export(str(out / "as7341_board.step"))
    to_mesh(union_all(s for s, _ in parts.values())).export(out / "as7341_board.stl")

    b = p.as7341
    hx, hy = hole_centre(b)
    report = {
        "frame": "origin at the mounting hole on the sensor face, +z out of the sensor face, +y towards the sensor edge",
        "envelope": envelope(p),
        "pins_from_hole": {n: [round(x - hx, 2), round(y - hy, 2)] for n, (x, y) in pin_positions(b).items()},
        "hole_d": b.hole_d,
    }
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

    if args.render:
        meshes = [(to_mesh(s, tol=0.01), c) for s, c in parts.values()]
        render(meshes, out / "render_iso.png", "iso", width=900)
        # the "top" view puts +y to the right: turn the board 90° so it reads like the front photo (headers at the bottom)
        upright = [(to_mesh(s.rotate(cq.Vector(), cq.Vector(0, 0, 1), 90), tol=0.01), c) for s, c in parts.values()]
        render(upright, out / "render_sensor_face.png", "top", width=700)
        flipped = [(to_mesh(s.rotate(cq.Vector(), cq.Vector(0, 1, 0), 180), tol=0.01), c) for s, c in parts.values()]
        render(flipped, out / "render_back.png", "iso", width=900)
        print(f"renders in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
