"""Build the rover with the printed driver plate, check the fit and export the plate for printing.

    python cad/driver_plate.py --config cad/config/driver_plate.yaml             # STL + STEP + report
    python cad/driver_plate.py --config cad/config/driver_plate.yaml --render    # plus previews
    python cad/driver_plate.py --config cad/config/driver_plate.yaml --set driver_plate.hub_y=0

Writes to cad/out/driver_plate/ (git-ignored):
    driver_plate.stl / .step   print-ready PETG plate, mm, flat side down (world z shifted to 0)
    report.json                z levels, hole positions, interference, clearances, mass
    render_*.png               (--render) previews

Dimensions: the `driver_plate` group of params.py (DriverPlate). Docs: docs/subsystems/controller/driver-plate.md.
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
from wave_rover_cad import driver_plate as dp  # noqa: E402
from wave_rover_cad.geom import union_all  # noqa: E402
from wave_rover_cad.mesh import render, to_mesh  # noqa: E402

MINE = ("driver_plate", "i2c_hub", "driver_board", "gpio_header")


def _overlap(a, b) -> bool:
    ba, bb = a.BoundingBox(), b.BoundingBox()
    return not (ba.xmax < bb.xmin or bb.xmax < ba.xmin or ba.ymax < bb.ymin or bb.ymax < ba.ymin
                or ba.zmax < bb.zmin or bb.zmax < ba.zmin)


def interference(parts) -> list[dict]:
    """Shared volume between each moved / new part and every other part. The board's own groups, the hub's own groups
    and each screw in its insert are expected to touch, so pairs inside one of those are skipped."""
    mine = [q for q in parts if q.name.startswith(MINE)]
    out = []
    for i, a in enumerate(mine):
        for b in parts:
            if b is a or (b in mine and mine.index(b) < i):
                continue
            same = lambda pre: a.name.startswith(pre) and b.name.startswith(pre)  # noqa: E731
            if same("driver_board") or same("i2c_hub") or same("driver_plate"):
                continue
            if {a.name, b.name} == {"gpio_header", "driver_board_pins"}:
                continue
            if not _overlap(a.shape, b.shape):
                continue
            v, failed = 0.0, 0
            for sa in a.shape.Solids():
                for sb in b.shape.Solids():
                    if not _overlap(sa, sb):
                        continue
                    try:
                        v += sa.intersect(sb).Volume()
                    except Exception:  # noqa: BLE001  (a few vendor STEP solids won't intersect cleanly)
                        failed += 1
            if v > 1e-3 or failed:
                out.append({"a": a.name, "b": b.name, "mm3": round(v, 3), **({"failed_pairs": failed} if failed else {})})
    return out


SEATS = {frozenset(k) for k in (("driver_board", "driver_plate"), ("driver_plate", "i2c_hub_rings"),
                                 ("driver_plate", "i2c_hub_pcb"), ("driver_plate_screws", "i2c_hub_rings"),
                                 ("driver_plate_screws", "i2c_hub_pcb"), ("driver_plate_screws", "driver_board"),
                                 ("driver_plate_screws", "driver_plate"))}


def split_seats(hits: list[dict]) -> dict[str, list[dict]]:
    """Designed contacts (a board on its posts, a screw head on a board or ear: under 2 mm³ of touching faces) apart
    from real collisions."""
    seat = [h for h in hits if frozenset((h["a"], h["b"])) in SEATS and h["mm3"] < 2.0]
    return {"seats": seat, "collisions": [h for h in hits if h not in seat]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--set", action="append", default=[], metavar="GROUP.NAME=VALUE")
    ap.add_argument("--out", default=str(HERE / "out" / "driver_plate"))
    ap.add_argument("--render", action="store_true")
    args = ap.parse_args(argv)

    p = load_params(args.config, args.set)
    p.driver_plate.enabled = True
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    parts, info = build_parts(p)
    by = {q.name: q for q in parts}
    z = dp.z_levels(p)

    plate = by["driver_plate"].shape
    flat = plate.translate(cq.Vector(0, 0, -z["plate_bottom"]))
    to_mesh(flat, tol=0.02).export(out / "driver_plate.stl")
    cq.exporters.export(cq.Workplane().add(flat), str(out / "driver_plate.step"))

    board = union_all(q.shape for q in parts if q.name.startswith("driver_board"))
    hanging = union_all(q.shape for q in parts if q.name.startswith("driver_board") and q.name != "driver_board")
    hub = union_all(q.shape for q in parts if q.name.startswith("i2c_hub"))
    bb_board, bb_hub, bb_plate = board.BoundingBox(), hub.BoundingBox(), plate.BoundingBox()
    deck = union_all([by["upper_shell"].shape, by["top_window"].shape])
    usb_x = dp.usb_c_front_x(p)
    clear = {
        "board_parts_below_pcb_to_plate_mm": round(hanging.distance(plate), 2),
        "board_parts_below_pcb_to_deck_mm": round(hanging.distance(deck), 2),
        "hub_to_driver_board_mm": round(hub.distance(board), 2),
        "plate_to_deck_mm": round(plate.distance(deck), 2),
        "usb_c_front_x": round(usb_x, 2),
        "usb_c_y": [[round(a, 2), round(b, 2)] for a, b in dp.usb_c_y(p)],
        "hub_rear_edge_to_usb_c_mm": round(bb_hub.xmin - usb_x, 2),
        "esp32_usb_c_plug_to_hub_mm": round(dp.esp32_plug_keepout(p).distance(hub), 2),   # 0 = a plug hits the hub
        "board_rear_edge_x": round(bb_board.xmin, 2),
        "deck_rear_bend_x": -p.chassis.deck_length / 2,
        "hub_y_extent": [round(bb_hub.ymin, 2), round(bb_hub.ymax, 2)],
        "plate_edge_y": p.driver_plate.body_half_w,
    }
    if "gpio_header" in by:
        clear["female_header_top_z"] = round(by["gpio_header"].shape.BoundingBox().zmax, 2)
    if "pi_zero_2w" in by:
        clear["pi_zero_top_z"] = round(by["pi_zero_2w"].shape.BoundingBox().zmax, 2)
        clear["pi_zero_to_hub_mm"] = round(by["pi_zero_2w"].shape.distance(hub), 2)

    grams = plate.Volume() / 1000 * dp.PETG_DENSITY
    report = {
        "vendor_board_step": info.get("driver_board_vendor_step"),
        "z": {k: round(v, 2) for k, v in z.items()},
        "plate_bbox": [round(v, 2) for v in (bb_plate.xmin, bb_plate.xmax, bb_plate.ymin, bb_plate.ymax)],
        "plate_print_height": round(bb_plate.zlen, 2),
        "board_top_z": round(bb_board.zmax, 2),
        "board_lowest_z": round(bb_board.zmin, 2),
        "hub_top_z": round(bb_hub.zmax, 2),
        "standoffs_xy": [[round(x, 3), round(y, 3)] for x, y in dp.standoff_xy(p)],
        "board_holes_xy": [[round(x, 2), round(y, 2)] for x, y in dp.board_holes(p)],
        "hub_holes_xy": [[round(x, 2), round(y, 2)] for x, y in dp.hub_holes(p)],
        "clearances": clear,
        "interference": split_seats(interference(parts)),
        "plate_mass_g_100pct_infill": round(grams, 1),
    }
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

    if args.render:
        meshes = [(to_mesh(q.shape), q.color) for q in parts]
        for view in ("iso", "iso_rear", "top", "side"):
            render(meshes, out / f"render_{view}.png", view, width=1400)
        near = [(to_mesh(q.shape, tol=0.02), q.color) for q in parts
                if q.name.startswith(MINE) or q.name.startswith("driver_plate")]
        render(near, out / "render_plate_only_iso.png", "iso", width=1400)
        render([(to_mesh(plate, tol=0.02), dp.PLATE_C)], out / "render_plate_top.png", "top", width=1200)
        print(f"renders in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
