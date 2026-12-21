"""Build the DFRobot Fermion C4002 mmWave presence sensor (SEN0691, the owned board) on its own, for designing its mount.

    python cad/c4002.py                          # STEP + STL + report
    python cad/c4002.py --render                 # plus previews
    python cad/c4002.py --set c4002.header=front
    python cad/c4002.py --set c4002.plug=false

Writes to cad/out/c4002/ (git-ignored):
    c4002_board.step   coloured assembly, board frame: origin at the board centre on the antenna face, +z out of it (the
                       way the radar looks), +y away from the header (header at -y), VIN … OUT from -x to +x
    c4002_board.stl    everything fused, same frame (the translucent back keep-out included)
    report.json        envelope, hole, pin and antenna positions from the origin
    render_*.png       (--render) iso, antenna face, back

Dimensions: the `c4002` group of params.py (C4002Board), measured off DFRobot's to-scale pinout render.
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
from wave_rover_cad.c4002 import antenna_centres, board_parts, envelope, hole_centres, pin_positions  # noqa: E402
from wave_rover_cad.geom import union_all  # noqa: E402
from wave_rover_cad.mesh import render, to_mesh  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--set", action="append", default=[], metavar="GROUP.NAME=VALUE")
    ap.add_argument("--out", default=str(HERE / "out" / "c4002"))
    ap.add_argument("--render", action="store_true")
    args = ap.parse_args(argv)

    p = load_params(args.config, args.set)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    parts = board_parts(p)
    asm = cq.Assembly(name="c4002_board")
    for name, (shape, colour) in parts.items():
        asm.add(shape, name=name, color=cq.Color(*colour))
    asm.export(str(out / "c4002_board.step"))
    to_mesh(union_all(s for s, _ in parts.values())).export(out / "c4002_board.stl")

    b = p.c4002
    report = {
        "frame": "origin at the board centre on the antenna face, +z out of it, +y away from the header (header at "
                 "-y), VIN GND RX TX OUT from -x to +x",
        "envelope": envelope(p),
        "holes_from_origin": [[round(x, 2), round(y, 2)] for x, y in hole_centres(b)],
        "hole_d": b.hole_d,
        "pins_from_origin": {n: [round(x, 2), round(y, 2)] for n, (x, y) in pin_positions(b).items()},
        "antennas_from_origin": {k: [round(x, 2), round(y, 2)] for k, (x, y) in antenna_centres(b).items()},
        "header": b.header,
        "unverified": ["pcb_t", "hole_d", "pin_hole_d", "front part heights", "back_keepout"],
    }
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

    if args.render:
        meshes = [(to_mesh(s, tol=0.01), c) for s, c in parts.values()]
        render(meshes, out / "render_iso.png", "iso", width=900)
        # the "top" view puts +y to the right: turn the board 90° so it reads like DFRobot's render (header at the bottom)
        upright = [(to_mesh(s.rotate(cq.Vector(), cq.Vector(0, 0, 1), 90), tol=0.01), c) for s, c in parts.values()]
        render(upright, out / "render_antenna_face.png", "top", width=700)
        flipped = [(to_mesh(s.rotate(cq.Vector(), cq.Vector(0, 1, 0), 180), tol=0.01), c) for s, c in parts.values()]
        render(flipped, out / "render_back.png", "iso", width=900)
        print(f"renders in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
