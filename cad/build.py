"""Build the parametric WAVE ROVER model and export it.

    python cad/build.py                         # STEP + per-part STL + summary into cad/out/
    python cad/build.py --render                # also PNG previews
    python cad/build.py --set wheels.track=125 --set payload.expansion_plate=true
    python cad/build.py --config cad/config/rasprover_like.yaml --glb --urdf

Outputs (all in base_footprint, millimetres, unless noted):
    wave_rover.step        coloured STEP assembly, one named body per part
    stl/<part>.stl         one STL per part
    wave_rover.glb         (--glb) coloured mesh for viewers: metres, Y up
    urdf/chassis.stl       (--urdf) everything but the wheels, in base_link (origin at axle height)
    urdf/wheel.stl         (--urdf) one left wheel at its own origin, axle along +y
    summary.json           parameters, derived datums, mass estimate, which vendor STEPs were used
    render_<view>.png      (--render) previews
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from wave_rover_cad import build_parts, load_params, mass_estimate, to_assembly  # noqa: E402
from wave_rover_cad.assembly import wheel_parts  # noqa: E402
from wave_rover_cad.mesh import VIEWS, render, to_mesh  # noqa: E402
from wave_rover_cad.params import as_dict  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", help="YAML file of overrides: {group: {name: value}}")
    ap.add_argument("--set", action="append", default=[], metavar="GROUP.NAME=VALUE", help="override one parameter")
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--no-step", action="store_true")
    ap.add_argument("--no-stl", action="store_true")
    ap.add_argument("--glb", action="store_true")
    ap.add_argument("--urdf", action="store_true", help="export chassis and wheel meshes for the URDF")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--views", default="iso,iso_rear,front,side,top")
    args = ap.parse_args(argv)

    p = load_params(args.config, args.set)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    parts, info = build_parts(p)
    print(f"built {len(parts)} parts in {time.time() - t0:.1f} s")

    if not args.no_step:
        to_assembly(parts).export(str(out / "wave_rover.step"))
        print("wrote", out / "wave_rover.step")

    meshes = None
    if not args.no_stl or args.glb or args.render or args.urdf:
        meshes = {part.name: to_mesh(part.shape) for part in parts}

    if not args.no_stl:
        (out / "stl").mkdir(exist_ok=True)
        for name, m in meshes.items():
            m.export(out / "stl" / f"{name}.stl")
        print("wrote", len(meshes), "STL files to", out / "stl")

    if args.glb:
        import numpy as np
        import trimesh

        scene = trimesh.Scene()
        zup_to_yup = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], float)
        for part in parts:
            m = meshes[part.name].copy()
            m.apply_scale(0.001)
            m.apply_transform(zup_to_yup)
            m.visual = trimesh.visual.ColorVisuals(m, face_colors=[int(255 * c) for c in part.color])
            scene.add_geometry(m, node_name=part.name)
        scene.export(out / "wave_rover.glb")
        print("wrote", out / "wave_rover.glb")

    if args.urdf:
        import trimesh

        (out / "urdf").mkdir(exist_ok=True)
        body = trimesh.util.concatenate([meshes[q.name] for q in parts if q.group != "wheel"])
        body.apply_translation((0, 0, -p.wheels.axle_height))
        body.export(out / "urdf" / "chassis.stl")
        wheel = trimesh.util.concatenate([to_mesh(s) for s in wheel_parts(p).values()])
        wheel.export(out / "urdf" / "wheel.stl")
        print("wrote URDF meshes to", out / "urdf", "(mm: use scale=\"0.001 0.001 0.001\")")

    if args.render:
        items = [(meshes[q.name], q.color) for q in parts]
        for view in args.views.split(","):
            if view in VIEWS:
                render(items, out / f"render_{view}.png", view)
        print("wrote renders to", out)

    summary = {
        "derived": p.summary() | {"plate_top": p.plate_top, "deck_underside": p.deck_underside, "nose_apex": p.nose_apex},
        "mass_estimate_g": mass_estimate(parts),
        "vendor_step_used": info,
        "parameters": as_dict(p),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=list))
    print(json.dumps({k: summary[k] for k in ("derived", "mass_estimate_g", "vendor_step_used")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
