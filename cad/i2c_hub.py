"""Build the I2C Expansion Board (the owned 1-in, 10-out passive splitter) on its own, for designing its mount.

    python cad/i2c_hub.py                       # STEP + STL + report
    python cad/i2c_hub.py --render              # plus previews
    python cad/i2c_hub.py --set i2c_hub.plug=false
    python cad/i2c_hub.py --set "i2c_hub.plugged=[1,2,3]"

Writes to cad/out/i2c_hub/ (git-ignored):
    i2c_hub_board.step  coloured assembly, board frame: origin at the board centre on the header face, +z out of it,
                        +y away from the right-angle input header (input at -y), GND VCC SCL SDA from -x to +x
    i2c_hub_board.stl   everything fused, same frame
    report.json         envelope, hole and pin positions from the origin, device on each port
    render_*.png        (--render) iso, header face, back

Dimensions: the `i2c_hub` group of params.py (I2CHubBoard).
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
from wave_rover_cad.geom import union_all  # noqa: E402
from wave_rover_cad.i2c_hub import board_parts, envelope, hole_centres, pin_positions, port_devices  # noqa: E402
from wave_rover_cad.mesh import render, to_mesh  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--set", action="append", default=[], metavar="GROUP.NAME=VALUE")
    ap.add_argument("--out", default=str(HERE / "out" / "i2c_hub"))
    ap.add_argument("--render", action="store_true")
    args = ap.parse_args(argv)

    p = load_params(args.config, args.set)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    parts = board_parts(p)
    asm = cq.Assembly(name="i2c_hub_board")
    for name, (shape, colour) in parts.items():
        asm.add(shape, name=name, color=cq.Color(*colour))
    asm.export(str(out / "i2c_hub_board.step"))
    to_mesh(union_all(s for s, _ in parts.values())).export(out / "i2c_hub_board.stl")

    b = p.i2c_hub
    report = {
        "frame": "origin at the board centre on the header face, +z out of it, +y away from the input header "
                 "(input at -y), GND VCC SCL SDA from -x to +x",
        "envelope": envelope(p),
        "holes_from_origin": [[round(x, 2), round(y, 2)] for x, y in hole_centres(b)],
        "hole_d": b.hole_d,
        "port_devices": port_devices(b),
        "pins_from_origin": {r: {n: [round(x, 2), round(y, 2)] for n, (x, y) in row.items()}
                             for r, row in pin_positions(b).items()},
    }
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

    if args.render:
        meshes = [(to_mesh(s, tol=0.01), c) for s, c in parts.values()]
        render(meshes, out / "render_iso.png", "iso", width=900)
        render(meshes, out / "render_header_face.png", "top", width=900)
        flipped = [(to_mesh(s.rotate(cq.Vector(), cq.Vector(0, 1, 0), 180), tol=0.01), c) for s, c in parts.values()]
        render(flipped, out / "render_back.png", "iso", width=900)
        print(f"renders in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
