"""Place the D500 LiDAR (LDROBOT STL-19P) on the rover, check it, and export the printed adapter.

    python cad/lidar.py                                         # roof mount (deck front)
    python cad/lidar.py --set payload.expansion_plate=true      # on the expansion plate
    python cad/lidar.py --set payload.dfr0969=true --render     # what the roof battery holder shadows

Writes to cad/out/lidar/<mount>/ (git-ignored):
    d500_adapter.stl     print-ready PETG adapter, mm, base down
    d500_adapter.step
    report.json          mount, scan-plane height, URDF laser origin, bolt clearances, interference, scan shadows
    render_*.png         (--render) previews

Docs: docs/subsystems/sensors/d500-lidar.md.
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
from wave_rover_cad import lidar  # noqa: E402
from wave_rover_cad.mesh import VIEWS, render, to_mesh  # noqa: E402


def interference(parts) -> list[dict]:
    """Volume shared by each D500 part and every other part (bounding boxes first)."""
    mine = [q for q in parts if q.name.startswith("d500_")]
    rest = [q for q in parts if not q.name.startswith("d500_")]
    out = []
    for a in mine:
        ba = a.shape.BoundingBox()
        for b in rest:
            bb = b.shape.BoundingBox()
            if ba.xmax < bb.xmin or bb.xmax < ba.xmin or ba.ymax < bb.ymin or bb.ymax < ba.ymin or ba.zmax < bb.zmin or bb.zmax < ba.zmin:
                continue
            v = a.shape.intersect(b.shape).Volume()
            if v > 1e-3:
                out.append({"a": a.name, "b": b.name, "mm3": round(v, 2)})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--set", action="append", default=[], metavar="GROUP.NAME=VALUE")
    ap.add_argument("--out", default=str(HERE / "out" / "lidar"))
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--views", default="iso,iso_rear,front,side,top")
    args = ap.parse_args(argv)

    p = load_params(args.config, ["payload.d500=true", *args.set])
    out = Path(args.out) / lidar.mount(p)
    out.mkdir(parents=True, exist_ok=True)

    parts, _ = build_parts(p)
    meshes = {q.name: to_mesh(q.shape) for q in parts}

    adapter = next(q.shape for q in parts if q.name == "d500_adapter")
    bb = adapter.BoundingBox()
    printable = adapter.translate((-(bb.xmin + bb.xmax) / 2, -(bb.ymin + bb.ymax) / 2, -bb.zmin))
    to_mesh(printable).export(out / "d500_adapter.stl")
    cq.exporters.export(printable, str(out / "d500_adapter.step"))

    report = lidar.fit_report(p)
    report["adapter"] = {"size_mm": [round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1)],
                         "mass_g": round(adapter.Volume() / 1000 * lidar.PETG_DENSITY, 1)}
    report["interference"] = interference(parts)
    report["occlusion"] = lidar.occlusion(p, meshes)
    report["valid"] = {q.name: q.shape.isValid() for q in parts if q.name.startswith("d500_")}
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

    if args.render:
        items = [(meshes[q.name], q.color) for q in parts]
        for view in args.views.split(","):
            if view in VIEWS:
                render(items, out / f"render_{view}.png", view)
        print("wrote renders to", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
