"""2D drawing of the sensor mounts in the sealed box hood, cut from the model (wave_rover_cad/hood_sensors.py).

    python cad/tools/sensor_drawing.py --config cad/config/payload_stack.yaml

Writes cad/out/drawings/sensor_sections.png: sections at y = 0 (ToF, eye plinth), y = +41 (AMG8833, radar), y = -42.5
(AS7341), a front view cut through the front wall (x = 65.9) with the boards behind it cut at x = 62, and a rear view
cut through the rear wall (x = -65.9) with the OLED behind it.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Wedge  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from stack_drawing import colour, draw, loops  # noqa: E402
from wave_rover_cad import build_parts, hood_sensors, load_params, stack  # noqa: E402
from wave_rover_cad.mesh import to_mesh  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(HERE / "config" / "payload_stack.yaml"))
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--out", default=str(HERE / "out" / "drawings"))
    a = ap.parse_args(argv)
    p = load_params(a.config, a.set)
    parts, _ = build_parts(p)
    keep = [q for q in parts if colour(q.name)]
    meshes = {q.name: to_mesh(q.shape) for q in keep}
    s = p.sensors
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    scan = stack.deck_top(p) + p.lidar.height - p.lidar.window_below_top

    fig, axs = plt.subplots(3, 2, figsize=(20, 22))
    (af, a0), (a1, a2), (ar, ax_off) = axs
    ax_off.axis("off")

    def side(ax, y, title):
        for n, m in meshes.items():
            draw(ax, loops(m, (0, y, 0), (0, 1, 0), (0, 2)), colour(n), alpha=0.85 if n.startswith(("stack_deck", "sensor_", "stack_eye")) else 0.5, lw=0.4)
        ax.axhline(scan, color="red", lw=0.8, ls="--")
        ax.text(-95, scan + 1.5, f"LiDAR scan plane {scan:.1f}", color="red", fontsize=7)
        ax.set_aspect("equal"); ax.set_xlim(-100, 150); ax.set_ylim(80, 200); ax.grid(alpha=0.25)
        ax.set_title(title, fontsize=9); ax.set_xlabel("x (mm), front to the right"); ax.set_ylabel("z above ground (mm)")

    def cone(ax, apex, centre, fov, r, col, label):
        ax.add_patch(Wedge(apex, r, centre - fov / 2, centre + fov / 2, fc=col, alpha=0.07, ec=col, lw=0.6))
        c = math.radians(centre)
        ax.text(apex[0] + 0.75 * r * math.cos(c), apex[1] + 0.75 * r * math.sin(c), label, color=col, fontsize=7, ha="center")

    side(a0, 0.01, "y = 0: SEN0628 ToF (upside down; plug through the plate flange's opening), the JD eyes under the shell's bump, the OLED (rear)")
    x1 = stack.wrap_x1(p)
    if s.tof:
        cone(a0, (x1, s.tof_z + s.tof_probe_b), s.tof_tilt, 60, 80, "#1f5fbf", f"ToF 60°, {s.tof_tilt:g}° up")
    if s.eyes:
        f = hood_sensors.eye_frame(p)
        c = f.o + f.v * (s.eye_board[1] / 2) + f.n * 6
        cone(a0, (c.x, c.z), math.degrees(math.atan2(f.n.z, f.n.x)), 120, 45, "#2e8b57", "eyes")
    side(a1, 41.0, "y = +41 (rover's left): AMG8833 in card rails, C4001 radar in its side-wall channel")
    if s.amg:
        cone(a1, (x1, s.amg_pos[1] + hood_sensors.amg_lens_b(p)), s.amg_tilt, 60, 80, "#c0392b",
             f"thermal 60°, {s.amg_tilt:g}° up")
    if s.radar:
        rp = s.radar_pos
        cone(a1, (rp[0], rp[2] + s.radar_board[1] / 2), s.radar_tilt, 80, 90, "#7d3c98", "radar 80° (through PETG)")
    side(a2, -42.5, "y = -42.5 (rover's right): AS7341 on one M2.5 standoff, bottom edge on a shelf")
    if s.as7341:
        cone(a2, (x1, s.as_pos[1] + p.as7341.size[1] - p.as7341.chip_from_top), 0, 60, 60, "#138d75", "spectral")

    # front view: the wall cut at x = 65.9 (windows show as gaps), boards behind cut at x = 62 (dashed)
    for n, m in meshes.items():
        if n.startswith(("stack_deck", "stack_eye")):
            draw(af, loops(m, (x1 - 0.6, 0, 0), (1, 0, 0), (1, 2)), colour(n), alpha=0.8, lw=0.5)
    for n, m in meshes.items():
        if n.startswith("sensor_"):
            for xc in (62.0, 59.5):
                draw(af, loops(m, (xc, 0, 0), (1, 0, 0), (1, 2)), colour(n), alpha=0.35, lw=0.5, ls="--")
    for n, m in meshes.items():   # the eye board seen square to the slope would be foreshortened: cut it at its mid-plane
        if n.startswith("sensor_jd_eyes"):
            f = hood_sensors.eye_frame(p)
            draw(af, loops(m, tuple(f.o + f.n * 2.5), tuple(f.n), (1, 2)), colour(n), alpha=0.5, lw=0.5)
    for x, y in stack.seal_screw_xy(p):
        if x > 0:
            af.add_patch(plt.Circle((y, stack.key_hole_z(p, x, y)), p.stack.seal_access / 2, fill=False, ec="k", lw=0.8))
    af.set_aspect("equal"); af.set_xlim(-60, 60); af.set_ylim(85, 180); af.grid(alpha=0.25)
    af.set_title("Front: wall cut at x = 65.9 (windows), boards behind dashed, eyes cut along the slope; "
                 "the rover's left (+y) on the right", fontsize=9)
    af.set_xlabel("y (mm)"); af.set_ylabel("z (mm)")

    # rear view, seen from behind: the rear wall cut at x = -65.9, the OLED behind it (dashed); the rover's right on the right
    from shapely.geometry import Polygon
    x0 = Polygon(stack.wrap_outline(p)).bounds[0]   # the rear wall's outer face (the cut is 0.6 into the wall)
    for n, m in meshes.items():
        if n.startswith("stack_hood_rear"):
            draw(ar, loops(m, (x0 + 0.6, 0, 0), (1, 0, 0), (1, 2)), colour(n), alpha=0.8, lw=0.5)
    for n, m in meshes.items():
        if n.startswith("sensor_oled"):
            for xc in (-63.5, -61.5, -58.0):
                draw(ar, loops(m, (xc, 0, 0), (1, 0, 0), (1, 2)), colour(n), alpha=0.35, lw=0.5, ls="--")
    for x, y in stack.seal_screw_xy(p):
        if x < 0:
            r, zr = p.stack.seal_access / 2 + p.sensors.clr, stack.roof_top(p) + p.stack.seal_boss[1]
            ar.add_patch(plt.Rectangle((y - r, zr), 2 * r, 180 - zr, fill=False, ec="k", lw=0.8, ls=":"))
            ar.text(y, zr + 3, "driver\npath", fontsize=6, ha="center")
    ar.set_aspect("equal"); ar.set_xlim(60, -60); ar.set_ylim(85, 180); ar.grid(alpha=0.25)
    ar.set_title("Rear (seen from behind): wall cut at x = -65.9, the OLED glass in its window, its board dashed; dotted: roof-screw driver paths",
                 fontsize=9)
    ar.set_xlabel("y (mm), the rover's right (-y) on the right"); ar.set_ylabel("z (mm)")
    fig.tight_layout()
    fig.savefig(out / "sensor_sections.png", dpi=110)
    plt.close(fig)
    print(out / "sensor_sections.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
