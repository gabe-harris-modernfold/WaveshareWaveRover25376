"""Build the Waveshare 0.91" SSD1306 OLED module (the owned board, BOM #9) on its own, for designing its mount.

    python cad/oled.py                       # STEP + STL + report
    python cad/oled.py --render              # plus previews
    python cad/oled.py --set oled.plug=false

Writes to cad/out/oled/ (git-ignored):
    oled_board.step     coloured assembly, board frame: origin midway between the two mounting holes on the display
                        face of the PCB, +z out of the display, +x along the long side
    oled_board.stl      everything fused, same frame
    report.json         envelope, hole and socket-pin positions, active-area centre, all from the origin
    render_*.png        (--render) iso, display face, back

Dimensions: the `oled` group of params.py (OLEDBoard). Docs: docs/subsystems/controller/README.md.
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
from wave_rover_cad.oled import board_parts, envelope, hole_centres, pin_positions  # noqa: E402
from wave_rover_cad.geom import union_all  # noqa: E402
from wave_rover_cad.mesh import render, to_mesh  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--set", action="append", default=[], metavar="GROUP.NAME=VALUE")
    ap.add_argument("--out", default=str(HERE / "out" / "oled"))
    ap.add_argument("--render", action="store_true")
    args = ap.parse_args(argv)

    p = load_params(args.config, args.set)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    parts = board_parts(p)
    asm = cq.Assembly(name="oled_board")
    for name, (shape, colour) in parts.items():
        asm.add(shape, name=name, color=cq.Color(*colour))
    asm.export(str(out / "oled_board.step"))
    to_mesh(union_all(s for s, _ in parts.values())).export(out / "oled_board.stl")

    b = p.oled
    report = {
        "frame": "origin midway between the mounting holes on the display face of the PCB, +z out of the display, "
                 "+x along the long side (glass driver end and socket at +x, unverified)",
        "envelope": envelope(p),
        "holes_from_origin": [[round(x, 2), round(y, 2)] for x, y in hole_centres(b)],
        "hole_d": b.hole_d,
        "socket_pins_from_origin": {n: [round(x, 2), round(y, 2)] for n, (x, y) in pin_positions(b).items()},
    }
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

    if args.render:
        meshes = [(to_mesh(s, tol=0.01), c) for s, c in parts.values()]
        render(meshes, out / "render_iso.png", "iso", width=900)
        # the "top" view puts +y to the right: turn the board 90° so the long side reads left-right
        upright = [(to_mesh(s.rotate(cq.Vector(), cq.Vector(0, 0, 1), 90), tol=0.01), c) for s, c in parts.values()]
        render(upright, out / "render_display_face.png", "top", width=900)
        flipped = [(to_mesh(s.rotate(cq.Vector(), cq.Vector(0, 1, 0), 180), tol=0.01), c) for s, c in parts.values()]
        render(flipped, out / "render_back.png", "iso", width=900)
        print(f"renders in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
