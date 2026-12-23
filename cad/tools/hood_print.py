"""Export the sealed sensor hood's two pieces for printing.

    python cad/tools/hood_print.py                                   # the current build (driver plate)
    python cad/tools/hood_print.py --config cad/config/payload_stack.yaml --out cad/out/hood_ep

Writes, in mm, each piece as it sits on the rover (gasket face down, moved to z = 0; x forward, y to the left):
    hood_front.stl / .step   front piece: sensor windows and mounts, eye bump, the two front roof-screw bosses
    hood_rear.stl / .step    rear piece: OLED window, the two rear roof-screw bosses (or the bosses onto the rear
                             standoffs, stack.rear_fix "posts")
    roof_spacers.stl         one spacer ring per roof screw, in the gasket's hole under each boss
    lid_plug.stl / .step     plug for the lid's LiDAR opening, holding the OLED display-up (top face down, z = 0)
    report.json              size, volume, PETG mass, fixings, the parameters that matter for the print

Orientation for the slicer and the hardware are in cad/print/hood/README.md. Dimensions: the `stack` and `sensors`
groups of params.py.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAD = HERE.parent
sys.path.insert(0, str(CAD))

import cadquery as cq  # noqa: E402

from wave_rover_cad import build_parts, load_params, stack  # noqa: E402
from wave_rover_cad.mesh import to_mesh  # noqa: E402

PIECES = {"stack_deck": "hood_front", "stack_hood_rear": "hood_rear"}
PETG = 1.27   # g/cm³


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(CAD / "config" / "hood_driver_plate.yaml"))
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--out", default=str(CAD / "print" / "hood"))
    a = ap.parse_args(argv)
    p = load_params(a.config, a.set)
    if not (stack.sealed(p) and p.stack.split):
        sys.exit("needs the sealed, split box hood (stack.seal and stack.split)")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    parts, _ = build_parts(p)
    by = {q.name: q.shape for q in parts}
    z0 = stack.wall_bottom(p)   # the gasket face
    report = {"config": Path(a.config).name, "set": a.set, "pieces": {}}
    for name, stem in PIECES.items():
        shape = by[name].translate(cq.Vector(0, 0, -z0))
        mesh = to_mesh(shape, tol=0.02)
        mesh.export(out / f"{stem}.stl")
        cq.exporters.export(cq.Workplane().add(shape), str(out / f"{stem}.step"))
        lo, hi = mesh.bounds   # the mesh's bounds: OCC's bounding boxes are padded
        vol = shape.Volume()
        welded = mesh.copy()
        welded.merge_vertices()   # as a slicer reads the STL: faces of one body share their vertices
        bodies = int(welded.body_count)
        mesh = welded
        report["pieces"][stem] = {"size_mm": [round(float(h - l), 1) for l, h in zip(lo, hi)],
                                  "x_mm": [round(float(lo[0]), 1), round(float(hi[0]), 1)],
                                  "z_mm": [round(float(lo[2]), 1), round(float(hi[2]), 1)],
                                  "volume_cm3": round(vol / 1000, 1), "petg_g_solid": round(vol / 1000 * PETG, 1),
                                  "solids": len(shape.Solids()), "mesh_bodies": bodies, "watertight": bool(mesh.is_watertight)}
        if bodies != 1:
            print(f"WARNING: {stem} is {bodies} separate bodies: a loose part will not print attached", file=sys.stderr)
    if p.lid_plug.enabled and stack.lidar_hole(p):   # the plug for the LiDAR opening, with the OLED: top face down
        from wave_rover_cad import lid_plug
        top = lid_plug.z_levels(p)[2]
        shape = lid_plug.plug(p).rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), 180).translate(cq.Vector(0, 0, top))
        mesh = to_mesh(shape, tol=0.02)
        mesh.export(out / "lid_plug.stl")
        cq.exporters.export(cq.Workplane().add(shape), str(out / "lid_plug.step"))
        welded = mesh.copy()
        welded.merge_vertices()
        lo, hi = welded.bounds
        vol = shape.Volume()
        report["pieces"]["lid_plug"] = {"size_mm": [round(float(h - l), 1) for l, h in zip(lo, hi)],
                                        "volume_cm3": round(vol / 1000, 1), "petg_g_solid": round(vol / 1000 * PETG, 1),
                                        "solids": len(shape.Solids()), "mesh_bodies": int(welded.body_count),
                                        "watertight": bool(welded.is_watertight), "orientation": "top face down (z = 0)",
                                        "hooks": len(lid_plug.hook_points(p)), "oled_xy": list(p.lid_plug.oled_xy)}
        if welded.body_count != 1:
            print(f"WARNING: lid_plug is {welded.body_count} separate bodies", file=sys.stderr)
    s = p.stack
    if s.flat_bottom and stack.seal_screw_xy(p):   # one spacer ring per roof screw, in the gasket's hole under each boss
        od, h = s.seal_boss[2], s.gasket[1]
        n = len(stack.seal_screw_xy(p))
        ring = lambda x: cq.Solid.makeCylinder(od / 2, h, cq.Vector(x, 0, 0)).cut(
            cq.Solid.makeCylinder(3.4 / 2, h + 2, cq.Vector(x, 0, -1)))
        shape = cq.Compound.makeCompound([ring(i * (od + 4)) for i in range(n)])
        to_mesh(shape, tol=0.02).export(out / "roof_spacers.stl")
        report["pieces"]["roof_spacers"] = {"count": n, "od_mm": od, "id_mm": 3.4, "height_mm": h,
                                            "what": "sets the gasket's compression under each roof-screw boss"}
    report["fixings"] = {
        "roof_screws": [list(xy) for xy in stack.seal_screw_xy(p)],
        "roof_screws_from": s.screws_from,
        "boss_height_mm": [round(stack.boss_height(p, x, y), 2) for x, y in stack.seal_screw_xy(p)],
        "below_pilot_mm": list(s.below_pilot) if stack.screws_below(p) else None,
        "rear_fix": "slide" if stack.rear_slide(p) else ("posts" if stack.rear_posts(p) else "screws"),
        "rear_slide_mm": list(s.rear_slide) if stack.rear_slide(p) else None,
        "rear_posts": stack.rear_posts(p),
        "rear_post_xy": [list(xy) for xy in stack.rear_post_xy(p)] if stack.rear_posts(p) else [],
        "rear_post_len_mm": s.rear_post_len if stack.rear_posts(p) else None,
        "rear_post_z_mm": [round(z, 2) for z in stack.rear_post_z(p)] if stack.rear_posts(p) else None,
    }
    report["params"] = {"tof_tilt": p.sensors.tof_tilt, "amg_tilt": p.sensors.amg_tilt,
                        "rear_wall_x0": s.rear_wall_x0 if stack.rear_wall_back(p) else s.seal_box[0],
                        "wrap_t": s.wrap_t, "lid_t": s.lid_t, "gasket": list(s.gasket)}
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
