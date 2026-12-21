"""Exploded views of the WAVE ROVER model: a still render and an interactive viewer with an explode slider.

    python cad/explode.py                          # render + viewer, explode factor 1 ("slightly")
    python cad/explode.py --factor 2 --no-viewer   # further apart, render only
    python cad/explode.py --set payload.expansion_plate=true --set payload.pi_zero=true
    python cad/explode.py --set payload.expansion_plate=true --set payload.pi_zero=true --set payload.dfr0969=true --set shroud.enabled=true   # everything
    python cad/explode.py --set payload.d500=true --set payload.pi_zero=true   # D500 LiDAR on the roof adapter
    python cad/explode.py --config cad/config/payload_stack.yaml   # plate + DFR0969 on its carrier + D500 on the deck
    python cad/explode.py --config cad/config/hood_driver_plate.yaml   # the current build: driver plate + sealed hood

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


# The current build (driver_plate.enabled, cad/config/hood_driver_plate.yaml): the driver plate stands on the deck
# standoffs, so it and everything on it lift with the shell; the sealed hood's two pieces part at the seam (front piece
# forward, rear piece back) high enough to clear the plate stack, each carrying the sensors mounted in it; with
# stack.lidar_hole on, the lid plug and its OLED lift out of the lid opening between them. The LiDAR, its centre mount
# and the Pi Zero 2 W are not fitted on this build (the model builds them so the hood keeps room for them,
# cad/print/hood/README.md), and the shell's top window is no longer used: they are left out.
PLATE_LIFT = LIFT_SHELL + 22                 # plate, its screws and the I²C board
HOOD_LIFT = 125.0                            # both hood pieces, mm up
HOOD_PART = 70.0                             # and this far fore / aft off the seam
NOT_FITTED = ("d500_", "stack_lidar_mount", "pi_zero_2w",   # the config keeps the Pi so the hood fit check still
              "top_window")                                  # clears it, but none is fitted yet; the smoked roof window
#                                                             is no longer used (owner, 2026-12-21). The base model keeps
#                                                             it: validate.py compares it with the vendor STL
WALL_PULL = {"tof": (-14, 0, 0), "amg8833": (-14, 0, 0), "as7341": (-14, 0, 0),   # front wall: back off it, inward
             "c4001": (-8, 0, -14), "jd_eyes": (-8, 0, -14),                     # under the sloped roof: back and down
             "oled": (14, 0, 0),                                                  # rear wall: forward, inward
             "speech": (0, 14, 0)}                                                # right side wall: inward (+y)


def plate_group(n: str, group: str) -> str:
    """Viewer group for the driver-plate build, so the hood, its sensors and the plate toggle on their own."""
    if n.startswith(("stack_", "lid_plug", "roof_spacer")):
        return "hood"
    if n.startswith(("sensor_", "plug_oled_")):
        return "sensors"
    if n.startswith(("driver_plate", "i2c_hub")):
        return "plate"
    return group


def offset_plate(part: Part) -> tuple[float, float, float]:
    """Explode offset (factor 1, mm) on the driver-plate build; parts it does not name move as in offset()."""
    n = part.name
    front, rear = (HOOD_PART, 0, HOOD_LIFT), (-HOOD_PART, 0, HOOD_LIFT)
    if n == "driver_plate_standoffs":
        return (0, 0, LIFT_SHELL + 10)
    if n in ("driver_plate", "driver_plate_screws"):
        return (0, 0, PLATE_LIFT)
    if n == "i2c_hub_input_plug":            # pulled out sideways, off the board's input header
        return (0, -12, PLATE_LIFT + 6)
    if n == "i2c_hub_dupont":
        return (0, 0, PLATE_LIFT + 14)
    if n.startswith("i2c_hub"):
        return (0, 0, PLATE_LIFT + 6)
    if n.startswith("driver_board"):
        return (0, 0, PLATE_LIFT + 16)
    if n == "gpio_header":
        return (0, 0, PLATE_LIFT + 28)
    if n == "stack_rear_standoffs":          # stack.rear_fix "posts" only: brass, on the plate's rear ears
        return (0, 0, PLATE_LIFT + 18)
    if n == "stack_deck":
        return front
    if n == "stack_hood_rear":
        return rear
    if n.startswith("roof_spacers_"):        # under each piece's roof-screw bosses, in the gasket's holes
        return (HOOD_PART if n.endswith("front") else -HOOD_PART, 0, HOOD_LIFT - 30)
    if n == "lid_plug":                      # up out of the lid opening, between the parted pieces
        return (0, 0, HOOD_LIFT + 40)
    if n.startswith("plug_oled_"):           # screwed under the plug, display up
        return (0, 0, HOOD_LIFT + 22)
    if n.startswith(("sensor_", "sensor_screw_")):
        screw = n.startswith("sensor_screw_")
        key = next((k for k in WALL_PULL if n.startswith(("sensor_" + k, "sensor_screw_" + k))), None)
        if key:
            base = rear if key == "oled" else front
            k = 2 if screw else 1            # screws come out first, then the board
            return tuple(b + k * d for b, d in zip(base, WALL_PULL[key]))
    return offset(part)


def plate_extras(p, hood_color) -> list[Part]:
    """Printed parts of the current build that build_parts() does not make: the lid plug with its OLED, and the roof
    spacer rings (cad/print/hood/)."""
    import cadquery as cq

    from wave_rover_cad import lid_plug, stack

    out: list[Part] = []
    if p.lid_plug.enabled and stack.lidar_hole(p):
        out.append(Part("lid_plug", lid_plug.plug(p), hood_color, "payload"))
        out += [Part(n, shape, rgba, "payload") for n, (shape, rgba) in lid_plug.board(p).items()]
    s = p.stack
    if s.flat_bottom and stack.seal_screw_xy(p):   # in the gasket's hole: roof top up to the hood's gasket face
        od, h = s.seal_boss[2], s.gasket[1]
        z0 = stack.wall_bottom(p) - h
        for end, keep in (("front", lambda x: x > 0), ("rear", lambda x: x < 0)):   # each pair goes with its piece
            rings = [cq.Solid.makeCylinder(od / 2, h, cq.Vector(x, y, z0)).cut(
                cq.Solid.makeCylinder(3.4 / 2, h + 2, cq.Vector(x, y, z0 - 1))) for x, y in stack.seal_screw_xy(p)
                if keep(x)]
            if rings:
                out.append(Part(f"roof_spacers_{end}", cq.Compound.makeCompound(rings), (0.45, 0.46, 0.48, 1.0),
                                "payload"))
    return out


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
    plate = p.driver_plate.enabled
    if plate:                                # the current build: see offset_plate()
        parts = [q for q in parts if not q.name.startswith(NOT_FITTED)]
        hood = next((q.color for q in parts if q.name == "stack_deck"), (0.86, 0.87, 0.89, 1.0))
        parts += plate_extras(p, hood)
        for q in parts:
            q.group = plate_group(q.name, q.group)
    move = offset_plate if plate else (lambda q: offset(q, lift))
    meshes = {q.name: to_mesh(q.shape) for q in parts}
    print(f"built and meshed {len(parts)} parts in {time.time() - t0:.1f} s")

    if not args.no_render:
        items = []
        for q in parts:
            m = meshes[q.name].copy()
            m.apply_translation([args.factor * v for v in move(q)])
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
            dx, dy, dz = move(q)
            meta[q.name] = {"offset": [dx / 1000, dz / 1000, -dy / 1000], "color": list(q.color), "group": q.group}
        scene.export(vdir / "model.glb", include_normals=True)
        (vdir / "explode.json").write_text(json.dumps(meta, indent=1))
        shutil.copy(HERE / "viewer" / "index.html", vdir / "index.html")
        print("wrote viewer to", vdir, "- serve it with: python -m http.server 8765 --directory", vdir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
