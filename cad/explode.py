"""Exploded views of the WAVE ROVER model: a still render and an interactive viewer with an explode slider.

    python cad/explode.py                          # render + viewer, explode factor 1 ("slightly")
    python cad/explode.py --factor 2 --no-viewer   # further apart, render only
    python cad/explode.py --set payload.expansion_plate=true --set payload.pi_zero=true
    python cad/explode.py --set payload.expansion_plate=true --set payload.pi_zero=true --set payload.dfr0969=true --set shroud.enabled=true   # everything
    python cad/explode.py --set payload.d500=true --set payload.pi_zero=true   # D500 LiDAR on the roof adapter
    python cad/explode.py --config cad/config/payload_stack.yaml   # plate + DFR0969 on its carrier + D500 on the deck

Writes into cad/out/ (git-ignored):
    render_exploded_<view>.png       still render(s)
    viewer/index.html                three.js viewer (orbit, explode slider, part hover)
    viewer/model.glb                 one node per part, metres, Y up
    viewer/explode.json              per-part explode offset (factor 1), colour and group

Serve the viewer folder over HTTP (browsers block file:// module imports), for example:
    python -m http.server 8765 --directory cad/out/viewer
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from wave_rover_cad import build_parts, load_params  # noqa: E402
from wave_rover_cad.assembly import Part  # noqa: E402
from wave_rover_cad.battery_holder import on_plate  # noqa: E402
from wave_rover_cad.mesh import VIEWS, render, to_mesh  # noqa: E402

# Offsets at factor 1, mm in base_footprint (x forward, y left, z up). Parts move along their assembly direction:
# the shell and everything mounted on it lifts off, the walls and wheels move out sideways, the bottom plate drops.
LIFT_SHELL = 45.0
PARAMS = None                            # set in main(); the LiDAR offset depends on its mount


def offset(part: Part, holder_lift: float = 70.0) -> tuple[float, float, float]:
    n = part.name
    side = 1.0 if "left" in n else -1.0 if "right" in n else 0.0
    if n == "upper_shell":
        return (0, 0, LIFT_SHELL)
    if n == "top_window":                    # screwed down through the web: lifts out above the shell
        return (0, 0, LIFT_SHELL + 24)
    if n.startswith("skirt_"):
        return (0, side * 22, LIFT_SHELL)
    if n == "tub_web":
        return (0, 0, 28)
    if n.startswith("wall_"):
        return (0, side * 20, 0)
    if n == "bottom_plate":
        return (0, 0, -28)
    if n in ("antenna", "power_switch", "dc_jack", "sma_cap_a", "sma_cap_b"):
        return (-14, 0, LIFT_SHELL + 8)      # out of the rear-slope holes, then up with the shell
    if n == "gpio_header":
        return (0, 0, 36)
    if n.startswith("driver_board"):
        return (0, 0, 14)
    if n == "ups_insulator":
        return (0, 0, -18)
    if n.startswith("ups_module"):
        return (0, 0, -8)
    if n == "expansion_plate":
        return (0, 0, 85)
    if n == "ep_standoffs":
        return (0, 0, 66)
    if n == "pi_zero_2w":
        return (0, 0, 72)
    if n == "dfr0969_carrier":               # between the plate and the holder
        return (0, 0, holder_lift - 18)
    if n.startswith("dfr0969_"):             # the holder lifts off as a unit, then its layers spread. The charge
        # sockets, chips and LEDs are soldered to the PCB underside, so they stay with the PCB (no entry = layer 0)
        layer = {"dfr0969_acrylic_base": -14, "dfr0969_posts": -8, "dfr0969_cell_1": 22, "dfr0969_cell_2": 22}
        return (0, 0, holder_lift + layer.get(n, 0))
    if n.startswith("d500_"):                # LiDAR rides with what it stands on (deck or plate), then the adapter, the
        # sensor body and the head spread upward
        from wave_rover_cad.lidar import mount
        m = mount(PARAMS)
        if m == "stack":                     # above the holder, which lifts `holder_lift` (+22 for its cells)
            if PARAMS.stack.lidar_mount == "centre" and PARAMS.stack.seal:   # rides on its own mount
                return (0, 0, holder_lift + {"d500_body": 118, "d500_head": 141, "d500_window": 141}[n])
            return (0, 0, holder_lift + {"d500_body": 178, "d500_head": 201, "d500_window": 201}[n])
        base = 85 if m == "plate" else LIFT_SHELL
        return (0, 0, base + {"d500_adapter": 32, "d500_body": 56, "d500_head": 76, "d500_window": 76}[n])
    if n == "stack_standoffs":
        return (0, 0, holder_lift + 30)
    if n == "stack_lidar_mount":             # centre mount: above the cells, the LiDAR on it
        return (0, 0, holder_lift + 100)
    centre = PARAMS.stack.lidar_mount == "centre" and PARAMS.stack.seal
    if n == "stack_deck":                    # sealed hood, front piece
        return (45, 0, holder_lift + 215) if centre else (0, 0, holder_lift + 145)
    if n == "stack_hood_rear":               # rear piece: up with the front, then back off the seam
        return (-45, 0, holder_lift + 215 if centre else holder_lift + 145)
    if n == "stack_plug_front":
        return (35, 0, holder_lift + 145)
    if n == "stack_plug_charge":
        return (-45, 30, holder_lift + 145)
    if n in ("stack_grommet", "stack_caps"):
        return (0, 0, holder_lift + (235 if PARAMS.stack.lidar_mount == "centre" and PARAMS.stack.seal else 165))
    if n == "stack_gasket":                  # on the roof, lifted with the shell
        return (0, 0, LIFT_SHELL + 6)
    if part.group == "wheel":
        return (0, side * {"screw": 62, "rim": 48, "coupler": 30}.get(n.rsplit("_", 1)[-1], 40), 0)
    if n.endswith("_slot_plug"):            # pushed in from under the bottom plate
        return (0, 0, -14)
    if n.endswith("_clamp") or n.endswith("_shroud") or n.endswith("_shroud_clip"):
        return (0, side * 26, 16 if n.endswith("_clamp") or n.endswith("_shroud") else -10)
    if part.group == "drivetrain":           # motor sub-parts: out with the wheel, spread a little along the axle
        spread = {"gear_plates": 4, "gear_posts": 4, "gears": 6, "boss": 8, "shaft": 10,
                  "end_cap": -4, "terminals": -6, "encoder_magnet": -8, "encoder_pcb": -10, "encoder_connector": -10}
        sub = n.split("_motor_", 1)[-1]
        return (0, side * (26 + spread.get(sub, 0)), 0)
    return (0, 0, 0)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--set", action="append", default=[], metavar="GROUP.NAME=VALUE")
    ap.add_argument("--factor", type=float, default=1.0, help="explode factor for the still render (1 = slightly)")
    ap.add_argument("--views", default="iso,iso_rear")
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--no-viewer", action="store_true")
    args = ap.parse_args(argv)

    global PARAMS
    p = PARAMS = load_params(args.config, args.set)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    parts, _ = build_parts(p)
    lift = 120.0 if on_plate(p) else 70.0    # on the expansion plate: clear the plate's own 85 mm lift
    meshes = {q.name: to_mesh(q.shape) for q in parts}
    print(f"built and meshed {len(parts)} parts in {time.time() - t0:.1f} s")

    if not args.no_render:
        items = []
        for q in parts:
            m = meshes[q.name].copy()
            m.apply_translation([args.factor * v for v in offset(q, lift)])
            items.append((m, q.color))
        for view in args.views.split(","):
            if view in VIEWS:
                path = out / f"render_exploded_{view}.png"
                render(items, path, view)
                print("wrote", path)

    if not args.no_viewer:
        import numpy as np
        import trimesh

        vdir = out / "viewer"
        vdir.mkdir(exist_ok=True)
        zup_to_yup = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], float)
        scene = trimesh.Scene()
        meta = {}
        for q in parts:
            m = meshes[q.name].copy()
            m.apply_scale(0.001)
            m.apply_transform(zup_to_yup)
            # split vertices at edges sharper than 30° so the normals are smooth on curves and crisp on sheet edges
            m = trimesh.graph.smooth_shade(m, angle=np.radians(30))
            m.vertex_normals  # computed now, written to the GLB
            scene.add_geometry(m, node_name=q.name, geom_name=q.name)
            dx, dy, dz = offset(q, lift)
            meta[q.name] = {"offset": [dx / 1000, dz / 1000, -dy / 1000], "color": list(q.color), "group": q.group}
        scene.export(vdir / "model.glb", include_normals=True)
        (vdir / "explode.json").write_text(json.dumps(meta, indent=1))
        shutil.copy(HERE / "viewer" / "index.html", vdir / "index.html")
        print("wrote viewer to", vdir, "- serve it with: python -m http.server 8765 --directory", vdir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
