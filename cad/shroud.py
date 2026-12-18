"""Build, check and export the printed PETG motor shroud (hood + belly clip) and the tab-slot plug.

    python cad/shroud.py                              # stock N20 motors
    python cad/shroud.py --set drivetrain.encoder=true   # DCGM-N20 encoder motors (taller rear box)
    python cad/shroud.py --set shroud.clr=0.25 --out cad/out/shroud_loose

Writes to cad/out/shroud/ (git-ignored):
    motor_shroud_hood.stl / motor_shroud_clip.stl   print-ready, mm: hood flange down, clip on its outboard face
    motor_slot_plug.stl                             print-ready: lip on the bed, stem up (also fits with the stock clamp)
    motor_shroud.step                               all three parts, print orientation
    fit_check.json                                  interference and clearance against the rover model
    render_*.png                                    previews (--render)

One hood, one clip and one plug per motor; the same files fit all four corners.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import cadquery as cq  # noqa: E402

from wave_rover_cad import build_parts, load_params  # noqa: E402
from wave_rover_cad.drivetrain import MOTOR_COLORS, motor_parts  # noqa: E402
from wave_rover_cad.geom import box  # noqa: E402
from wave_rover_cad.mesh import VIEWS, render, to_mesh  # noqa: E402

VIEWS.setdefault("cut", (205.0, 20.0))  # from -x, looking at the x = 0 cut face
VIEWS.setdefault("below", (35.0, -35.0))  # from under the bottom plate (the slot plug)
from wave_rover_cad.shroud import CLIP_COLOR, PETG_DENSITY, SHROUD_COLOR, belly_clip, datums, hood, slot_plug  # noqa: E402

# parts of the front-left corner that the shroud must not touch (anything else is far away)
NEIGHBOURS = ("front_left_motor_", "front_left_rim", "front_left_tyre", "front_left_screw",
              "front_left_coupler", "front_left_slot_plug", "wall_left",
              "bottom_plate", "ups_module", "ups_insulator", "front_right_shroud", "tub_web", "driver_board")


def to_print(shape: cq.Shape, on_outboard_face: bool = False) -> cq.Shape:
    """Moved so it sits on z = 0, centred in x-y. Hood: as installed (flange down). Clip: standing on its
    outboard face, so the legs-only part (over the plate ear) builds on top of the full C, with no overhang."""
    if on_outboard_face:
        shape = shape.rotate((0, 0, 0), (1, 0, 0), -90)   # +y (outboard) -> -z
    bb = shape.BoundingBox()
    return shape.translate((-(bb.xmin + bb.xmax) / 2, -(bb.ymin + bb.ymax) / 2, -bb.zmin))


def fit_check(parts) -> dict:
    by_name = {q.name: q.shape for q in parts}
    mine = {k: by_name[f"front_left_{k}"] for k in ("shroud", "shroud_clip", "slot_plug")}
    report: dict[str, dict] = {}
    for k, s in mine.items():
        rows = {}
        for name, other in by_name.items():
            if not name.startswith(NEIGHBOURS) or name == f"front_left_{k}" or \
                    (k != "slot_plug" and name.startswith("front_left_shroud")):
                continue
            a, b = s.BoundingBox().enlarge(3), other.BoundingBox()
            if a.xmax < b.xmin or b.xmax < a.xmin or a.ymax < b.ymin or b.ymax < a.ymin or a.zmax < b.zmin or b.zmax < a.zmin:
                continue
            inter = s.intersect(other).Volume()
            gap = s.distance(other) if inter < 1e-3 else 0.0
            rows[name] = {"overlap_mm3": round(inter, 3), "min_gap_mm": round(gap, 3)}
        report[k] = rows
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--set", action="append", default=[], metavar="GROUP.NAME=VALUE")
    ap.add_argument("--out", default=str(HERE / "out" / "shroud"))
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--no-fit", action="store_true", help="skip the interference check against the full model")
    args = ap.parse_args(argv)

    p = load_params(args.config, args.set + ["shroud.enabled=true"])
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    h, c, g = hood(p), belly_clip(p), slot_plug(p)
    for name, s in (("hood", h), ("clip", c), ("plug", g)):
        assert s.isValid(), f"{name} is not a valid solid"
        assert len(s.Solids()) == 1, f"{name} has {len(s.Solids())} solids"
    hp, cp = to_print(h), to_print(c, on_outboard_face=True)
    gp = to_print(g)                                     # lip on the bed, stem up
    to_mesh(hp, tol=0.01, ang=0.1).export(out / "motor_shroud_hood.stl")
    to_mesh(cp, tol=0.01, ang=0.1).export(out / "motor_shroud_clip.stl")
    to_mesh(gp, tol=0.01, ang=0.1).export(out / "motor_slot_plug.stl")
    asm = cq.Assembly(name="motor_shroud")
    asm.add(hp, name="hood", color=cq.Color(*SHROUD_COLOR))
    asm.add(cp.translate((0, 25, 0)), name="belly_clip", color=cq.Color(*CLIP_COLOR))
    asm.add(gp.translate((0, -25, 0)), name="slot_plug", color=cq.Color(*SHROUD_COLOR))
    asm.export(str(out / "motor_shroud.step"))

    info = {
        "motor": "DCGM-N20 encoder" if p.drivetrain.encoder else "stock GF12-N20",
        "datums": {k: round(v, 2) for k, v in datums(p).items()},
    }
    for name, s in (("hood", hp), ("clip", cp), ("plug", gp)):
        bb = s.BoundingBox()
        info[name] = {"size_mm": [round(bb.xlen, 2), round(bb.ylen, 2), round(bb.zlen, 2)],
                      "volume_mm3": round(s.Volume(), 1), "mass_g_petg": round(s.Volume() * PETG_DENSITY / 1000, 2)}
    parts = None
    if not args.no_fit or args.render:
        parts, _ = build_parts(p)
    if not args.no_fit:
        info["fit"] = fit_check(parts)
    (out / "fit_check.json").write_text(json.dumps(info, indent=2))
    print(json.dumps(info, indent=2))

    if args.render:
        mot = motor_parts(p)
        half = box(-50, 0, 0, 100, 400, 400)               # cutaway at x = 0: keep x > 0
        motor_items = [(to_mesh(s.cut(half)), MOTOR_COLORS[k]) for k, s in mot.items() if s.cut(half).Volume() > 0.01]
        render([(to_mesh(h), SHROUD_COLOR), (to_mesh(c), CLIP_COLOR)], out / "render_parts_iso.png", "iso")
        render([(to_mesh(h), SHROUD_COLOR), (to_mesh(c), CLIP_COLOR)], out / "render_parts_iso_rear.png", "iso_rear")
        d = datums(p)
        render([(to_mesh(h.cut(half)), SHROUD_COLOR), (to_mesh(c.cut(half)), CLIP_COLOR), *motor_items],
               out / "render_cutaway.png", "cut")
        # in the rover: front-left corner
        keep = ("front_left_", "wall_left", "bottom_plate")
        crop = box(48.5, 30, 40, 60, 60, 60)
        items = []
        for q in parts:
            if q.name.startswith(keep) and not q.name.startswith(("front_left_tyre", "front_left_rim", "front_left_screw")):
                s = q.shape.intersect(crop) if q.name in ("wall_left", "bottom_plate") else q.shape
                if s.Volume() > 0.01:
                    items.append((to_mesh(s), q.color))
        render(items, out / "render_installed.png", "iso")
        render([(to_mesh(g), SHROUD_COLOR)], out / "render_plug_iso.png", "iso")
        render(items, out / "render_installed_below.png", "below")   # the plug in the tab slot, from underneath
        print("wrote renders to", out, "(z0 =", round(d["z0"], 2), ")")
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
