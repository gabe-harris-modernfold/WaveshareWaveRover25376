"""Build the motor-card box in the rover model, check the fit and export the two printed parts.

    python cad/motor_card.py                 # STL + STEP + report
    python cad/motor_card.py --render        # plus previews
    python cad/motor_card.py --set motor_card.on_sheet=true

Writes to cad/out/motor_card/ (git-ignored):
    motor_card_tray.stl / .step    floor on the bed, no support, z shifted to 0
    motor_card_lid.stl / .step     turned over: top face on the bed, lip and hold-downs up
    report.json                    z levels, outline, post positions, clearances, interference
    render_*.png                   (--render) previews

Dimensions: the `motor_card` group of params.py (MotorCard). Docs: docs/subsystems/drivetrain/motor-card.md.
The rover is built as it is now: driver board up on the printed driver plate, the UPS pack 15 mm above the plate.
The acrylic insulator sheet is left out unless motor_card.on_sheet is set (the tray takes its place).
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
from wave_rover_cad import motor_card as mc  # noqa: E402
from wave_rover_cad.geom import union_all  # noqa: E402
from wave_rover_cad.mesh import render, to_mesh  # noqa: E402


def _bb_overlap(a, b, pad=0.0) -> bool:
    ba, bb = a.BoundingBox(), b.BoundingBox()
    return not (ba.xmax + pad < bb.xmin or bb.xmax + pad < ba.xmin or ba.ymax + pad < bb.ymin or bb.ymax + pad < ba.ymin
                or ba.zmax + pad < bb.zmin or bb.zmax + pad < ba.zmin)


def interference(mine: dict, rover) -> list[dict]:
    """Shared volume between each printed part / board and every rover part."""
    out = []
    for n, (s, _) in mine.items():
        for q in rover:
            if not _bb_overlap(s, q.shape):
                continue
            v, failed = 0.0, 0
            for sa in s.Solids():
                for sb in q.shape.Solids():
                    if not _bb_overlap(sa, sb):
                        continue
                    try:
                        v += sa.intersect(sb).Volume()
                    except Exception:  # noqa: BLE001
                        failed += 1
            if v > 1e-3 or failed:
                out.append({"a": n, "b": q.name, "mm3": round(v, 2), **({"failed_pairs": failed} if failed else {})})
    return out


def own_fit(mine: dict) -> list[dict]:
    """The boards against the printed parts. Pads and pegs touch the boards by design (seats); report the rest."""
    printed = {k: v for k, v in mine.items() if k in ("motor_card_tray", "motor_card_lid")}
    boards = {k: v for k, v in mine.items() if k not in printed}
    out = []
    for bn, (b, _) in boards.items():
        for pn, (s, _) in printed.items():
            if not _bb_overlap(b, s):
                continue
            v = b.intersect(s).Volume()
            if v > 1e-3:
                out.append({"a": bn, "b": pn, "mm3": round(v, 2)})
    for a, b in (("motor_card_lid", "motor_card_tray"),):
        v = mine[a][0].intersect(mine[b][0]).Volume()
        if v > 1e-3:
            out.append({"a": a, "b": b, "mm3": round(v, 2)})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--set", action="append", default=[], metavar="GROUP.NAME=VALUE")
    ap.add_argument("--out", default=str(HERE / "out" / "motor_card"))
    ap.add_argument("--render", action="store_true")
    args = ap.parse_args(argv)

    p = load_params(args.config, ["driver_plate.enabled=true", *args.set])
    p.motor_card.enabled = True
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    rover, _ = build_parts(p)
    if not p.motor_card.on_sheet:
        rover = [q for q in rover if q.name != "ups_insulator"]
    mine = mc.parts(p)
    z = mc.z_levels(p)

    # print files
    base, lid = (mine[k][0] for k in ("motor_card_tray", "motor_card_lid"))
    prints = {
        "motor_card_tray": base.translate(cq.Vector(0, 0, -z["plate_top"])),
        "motor_card_lid": lid.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), 180).translate(cq.Vector(0, 0, z["lid_top"])),
    }
    for n, s in prints.items():
        to_mesh(s, tol=0.02).export(out / f"{n}.stl")
        cq.exporters.export(cq.Workplane().add(s), str(out / f"{n}.step"))

    x0, x1, y0, y1 = mc.outline(p)
    near = [q for q in rover if _bb_overlap(q.shape, base, pad=8.0)]
    box_all = union_all([base, lid])
    clear = {}
    for q in near:
        d = box_all.distance(q.shape)
        clear[q.name] = round(d, 2)
    hits = interference(mine, rover)
    report = {
        "z": {k: round(v, 2) for k, v in z.items()},
        "z_above_plate": {k: round(v - z["plate_top"], 2) for k, v in z.items()},
        "outline_x": [round(x0, 2), round(x1, 2)],
        "outline_y": [round(y0, 2), round(y1, 2)],
        "outside_mm": [round(x1 - x0, 2), round(y1 - y0, 2), round(z["lid_top"] - z["floor_bottom"], 2)],
        "lid_top_to_pack_mm": round(z["pack_bottom"] - z["lid_top"], 2),
        "boards": {k: [round(v[1], 2), round(v[2], 2)] for k, v in mc.layout(p).items()},
        "bosses_xy": [[round(x, 2), round(y, 2)] for x, y in mc.post_xy(p)],
        "clearance_to_box_mm": dict(sorted(clear.items(), key=lambda kv: kv[1])),
        "interference": hits,
        "own_fit": own_fit(mine),
        "mass_g_100pct_infill": {k: round(s.Volume() / 1000 * mc.PETG_DENSITY, 1) for k, s in prints.items()},
    }
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

    if args.render:
        allm = [(to_mesh(q.shape), q.color) for q in rover] + [(to_mesh(s, tol=0.02), c) for s, c in mine.values()]
        # see-through: leave out the upper shell, top window, skirts and wheels on the left side
        hide = ("upper_shell", "top_window", "skirt_", "tub_web", "front_left_tyre", "front_left_rim", "wall_left",
                "driver_plate", "driver_board", "i2c_hub", "gpio_header", "pi_zero", "rear_left_tyre",
                "rear_left_rim")
        cut = [(to_mesh(q.shape), q.color) for q in rover if not q.name.startswith(hide)]
        cut += [(to_mesh(s, tol=0.02), c) for s, c in mine.values()]
        render(allm, out / "render_iso.png", "iso", width=1400)
        render(cut, out / "render_open_iso.png", "iso", width=1400)
        render(cut, out / "render_open_side.png", "side", width=1400)
        nopack = [(to_mesh(q.shape), q.color) for q in rover if not q.name.startswith(hide + ("ups_",))]
        nopack += [(to_mesh(s, tol=0.02), c) for s, c in mine.values() if s is not lid]
        render(nopack, out / "render_open_top.png", "top", width=1400)
        noid = {k: v for k, v in mine.items() if k != "motor_card_lid"}
        render([(to_mesh(s, tol=0.02), c) for s, c in noid.values()], out / "render_box_open.png", "iso", width=1200)
        render([(to_mesh(s, tol=0.02), c) for s, c in mine.values()], out / "render_box.png", "iso", width=1200)
        print(f"renders in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
