"""Build the DFRobot Gravity speech synthesis module (DFR0760, the owned board) on its own, for designing its mount.

    python cad/speech_synth.py                       # STEP + STL + report
    python cad/speech_synth.py --render              # plus previews
    python cad/speech_synth.py --set speech.plug=false
    python cad/speech_synth.py --set speech.mode=UART

Writes to cad/out/speech_synth/ (git-ignored):
    speech_synth_board.step  coloured assembly, board frame: origin at the board centre on the top face, +z out of it,
                             +y away from the Gravity socket (socket at -y), D/T C/R GND VCC from -x to +x
    speech_synth_board.stl   everything fused, same frame (the translucent back keep-out included)
    report.json              envelope, hole, pin and pad positions from the origin
    render_*.png             (--render) iso, top face, back

Dimensions: the `speech` group of params.py (SpeechSynthBoard), from DFRobot's dimension drawing.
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
from wave_rover_cad.mesh import render, to_mesh  # noqa: E402
from wave_rover_cad.speech_synth import board_parts, envelope, hole_centres, pin_positions  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--set", action="append", default=[], metavar="GROUP.NAME=VALUE")
    ap.add_argument("--out", default=str(HERE / "out" / "speech_synth"))
    ap.add_argument("--render", action="store_true")
    args = ap.parse_args(argv)

    p = load_params(args.config, args.set)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    parts = board_parts(p)
    asm = cq.Assembly(name="speech_synth_board")
    for name, (shape, colour) in parts.items():
        asm.add(shape, name=name, color=cq.Color(*colour))
    asm.export(str(out / "speech_synth_board.step"))
    to_mesh(union_all(s for s, _ in parts.values())).export(out / "speech_synth_board.stl")

    b = p.speech
    report = {
        "frame": "origin at the board centre on the top face, +z out of it, +y away from the Gravity socket "
                 "(socket at -y), D/T C/R GND VCC from -x to +x",
        "envelope": envelope(p),
        "holes_from_origin": [[round(x, 2), round(y, 2)] for x, y in hole_centres(b)],
        "hole_d": b.hole_d,
        "pins_from_origin": {n: [round(x, 2), round(y, 2)] for n, (x, y) in pin_positions(b).items()},
        "speaker_centre": [0.0, b.speaker_y],
        "aop_aon": [[b.aout_x, y] for y in b.aout_y],
        "unverified": ["speaker_h", "conn_h", "switch_h", "knob height", "back_keepout"],
    }
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

    if args.render:
        meshes = [(to_mesh(s, tol=0.01), c) for s, c in parts.values()]
        render(meshes, out / "render_iso.png", "iso", width=900)
        # the "top" view puts +y to the right: turn the board 90° so it reads like DFRobot's drawing (socket at the bottom)
        upright = [(to_mesh(s.rotate(cq.Vector(), cq.Vector(0, 0, 1), 90), tol=0.01), c) for s, c in parts.values()]
        render(upright, out / "render_top_face.png", "top", width=700)
        flipped = [(to_mesh(s.rotate(cq.Vector(), cq.Vector(0, 1, 0), 180), tol=0.01), c) for s, c in parts.values()]
        render(flipped, out / "render_back.png", "iso", width=900)
        print(f"renders in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
