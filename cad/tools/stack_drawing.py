"""2D drawing of the payload stack: a layered plan and two sections, cut from the model (not hand-drawn).

    python cad/tools/stack_drawing.py --config cad/config/payload_stack.yaml

Writes cad/out/drawings/stack_plan.png and stack_sections.png. Plan: each part is sectioned at its own height and
drawn bottom-up, so the lower layers show through. Sections: A-A at y = 28 (through two roof screws), B-B at x = -32
(through the charge window).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from shapely.geometry import Polygon  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from wave_rover_cad import build_parts, load_params, stack  # noqa: E402
from wave_rover_cad.mesh import to_mesh  # noqa: E402

COL = {"upper_shell": "#3a3a40", "top_window": "#6a6a78", "expansion_plate": "#a8a8b0", "ep_standoffs": "#b8962e",
       "pi_zero_2w": "#2e7d32", "gpio_header": "#222", "dfr0969_carrier": "#3b8fdc", "dfr0969_pcb": "#111",
       "dfr0969_cell": "#2b4f9e", "dfr0969_usb": "#bbb", "dfr0969_switches": "#666", "stack_deck": "#cdb276", "stack_hood_rear": "#b99f66", "stack_lidar_mount": "#e2c98c",
       "stack_gasket": "#777", "stack_plug": "#222", "stack_grommet": "#222", "stack_caps": "#222",
       "d500_body": "#151515", "d500_head": "#151515", "d500_window": "#7a1f2a", "tub_web": "#555", "antenna": "#333"}


def colour(name: str) -> str | None:
    for k, c in COL.items():
        if name.startswith(k):
            return c
    return None


def loops(mesh, origin, normal, axes):
    sec = mesh.section(plane_origin=origin, plane_normal=normal)
    if sec is None:
        return None
    geom = None
    for pl in sec.discrete:
        if len(pl) < 4:
            continue
        poly = Polygon([(pt[axes[0]], pt[axes[1]]) for pt in pl]).buffer(0)
        geom = poly if geom is None else geom.symmetric_difference(poly)
    return geom


def draw(ax, geom, c, alpha=0.85, lw=0.6, ls="-", fill=True):
    if geom is None or geom.is_empty:
        return
    for g in getattr(geom, "geoms", [geom]):
        if g.geom_type != "Polygon":
            continue
        if fill:
            xs, ys = g.exterior.xy
            ax.fill(xs, ys, color=c, alpha=alpha, lw=0)
            for i in g.interiors:
                xi, yi = i.xy
                ax.fill(xi, yi, color="white", alpha=1.0, lw=0)
        for ring in [g.exterior, *g.interiors]:
            xs, ys = ring.xy
            ax.plot(xs, ys, color="black", lw=lw, ls=ls)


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
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    s = p.stack
    zr = stack.roof_top(p)

    # ---------------- plan: section each part at a height that shows it, bottom-up
    plan_z = {"upper_shell": zr - 1.0, "top_window": zr - 1.0, "ep_standoffs": zr + 5, "pi_zero_2w": 98.8,
              "gpio_header": 89.5, "stack_gasket": zr + 0.7, "expansion_plate": 119.4, "dfr0969_carrier": 122.0,
              "dfr0969_pcb": 132.2, "dfr0969_usb": 130.0, "dfr0969_switches": 135.0, "dfr0969_cell": 144.0,
              "stack_plug": 135.0, "stack_lidar_mount": 156.0, "d500_body": 170.0, "d500_head": 190.0}
    fig, ax = plt.subplots(figsize=(11, 9.5))
    order = ["upper_shell", "top_window", "stack_gasket", "gpio_header", "ep_standoffs", "pi_zero_2w", "expansion_plate",
             "dfr0969_carrier", "dfr0969_pcb", "dfr0969_usb", "dfr0969_switches", "dfr0969_cell", "stack_plug",
             "stack_lidar_mount"]
    for key in order:
        for n, m in meshes.items():
            if n.startswith(key):
                draw(ax, loops(m, (0, 0, plan_z[key]), (0, 0, 1), (0, 1)), colour(n), alpha=0.55 if key == "upper_shell" else 0.8)
    for hn in ("stack_deck", "stack_hood_rear"):
        if hn not in meshes:
            continue
        hood, hc = meshes[hn], COL[hn]
        draw(ax, loops(hood, (0, 0, 140), (0, 0, 1), (0, 1)), hc, alpha=0.95)          # wall (+ the lap behind the seam)
        draw(ax, loops(hood, (0, 0, zr + s.gasket[1] + 1), (0, 0, 1), (0, 1)), hc, alpha=0.35, ls=":")  # foot + bosses
        draw(ax, loops(hood, (0, 0, 162.0), (0, 0, 1), (0, 1)), hc, fill=False, ls="--")   # lid outline, holes
    if "stack_hood_rear" in meshes:   # seam, as cut in the ceiling
        from shapely.geometry import Polygon as _P
        seam = stack._front_region(p).boundary.intersection(_P(stack.wrap_outline(p)))
        for g in getattr(seam, "geoms", [seam]):
            xs, ys = g.xy
            ax.plot(xs, ys, color="blue", lw=2.2)
        ax.text(-30, 44, "seam: either piece lifts off\n(the LiDAR stays on its centre mount)" if stack.centre_mount(p)
                else "seam: rear piece lifts off\n(front keeps the LiDAR)", color="blue", fontsize=8)
    for n in ("d500_body", "d500_head"):
        draw(ax, loops(meshes[n], (0, 0, plan_z[n]), (0, 0, 1), (0, 1)), COL[n], alpha=0.5)
    for x, y in s.seal_screws:
        ax.plot(x, y, "+", color="red", ms=12, mew=1.5)
        ax.annotate(f"M3 roof screw\n({x:+.1f}, {y:+.0f})", (x, y), xytext=(x + (8 if x > 0 else -40), y + (6 if y > 0 else -14)),
                    fontsize=7, color="red")
    x0, x1, hw, _ = s.seal_box
    ax.plot([-68, 68, 68, -68, -68], [-68, -68, 68, 68, -68], color="grey", lw=0.8, ls="-.")
    ax.text(-67, 69.5, "deck flat area 136 × 136 (bends beyond)", fontsize=7, color="grey")
    ax.annotate("", (x0, -60), (x1, -60), arrowprops=dict(arrowstyle="<->", lw=0.8))
    ax.text(0, -63.5, f"hood {x1 - x0:.0f} long", ha="center", fontsize=8)
    ax.annotate("", (x1 + 5, -hw), (x1 + 5, hw), arrowprops=dict(arrowstyle="<->", lw=0.8))
    ax.text(x1 + 6, 0, f"{2 * hw:.0f}", fontsize=8, rotation=90, va="center")
    for win in stack.windows(p):
        if win["axis"] in ("x", "n"):   # "n": on the sloped nose; mark it where the slope is at the window centre
            fx = win["px"] if win["axis"] == "n" else win["face"]
            ax.plot([fx + 1.5] * 2, [win["c"] - win["w"] / 2, win["c"] + win["w"] / 2], color="red", lw=3)
            ax.text(fx + 12, win["c"] + 14, "front window\n(USB-A, switches)\nTPU cover", fontsize=7, color="red")
        else:
            ax.plot([win["c"] - win["w"] / 2, win["c"] + win["w"] / 2], [win["face"] + 1.5] * 2, color="red", lw=3)
            ax.text(win["c"] - 14, win["face"] + 3, "charge window (USB-C, micro)\nTPU cover", fontsize=7, color="red")
    ax.axhline(28, color="purple", lw=0.7, ls="--")
    ax.text(-90, 29, "A-A", color="purple", fontsize=9)
    ax.axvline(-32, color="purple", lw=0.7, ls="--")
    ax.text(-31, -75, "B-B", color="purple", fontsize=9)
    ax.annotate("FRONT  →  +x", (60, 76), fontsize=9, ha="center")
    if stack.pod(p):
        ax.text(20, -74, "pod: traced from the concept\n(cad/concept/pod_trace.json)", fontsize=7, color="darkorange")
    elif stack.sealed(p):
        za, xt = s.nose
        ax.axvline(xt, color="darkorange", lw=0.7, ls=":")
        ax.text(xt + 1, -74, f"nose: lid top ends x {xt:.0f},\nslopes down to the knee z {za:.0f}", fontsize=7, color="darkorange")
        lx, ly, lz = s.lens
        ax.plot([lx, stack.wrap_x1(p)], [ly, ly], color="teal", lw=2)
        ax.text(stack.wrap_x1(p) + 1, ly - 14, f"lens funnel Ø{s.lens_hole:.0f}\n{s.lens_fov:.0f}° cone", fontsize=7, color="teal")
    ax.set_aspect("equal")
    ax.set_xlim(-95, 100)
    ax.set_ylim(-80, 82)
    ax.grid(alpha=0.25)
    ax.set_title("Sealed payload stack — plan (each layer sectioned at its own height; orange = hood wall, "
                 "dotted = foot + screw bosses at the roof, dashed = lid, blue = seam)", fontsize=9)
    ax.set_xlabel("x (mm, base_footprint)")
    ax.set_ylabel("y (mm)")
    fig.tight_layout()
    fig.savefig(out / "stack_plan.png", dpi=130)
    plt.close(fig)

    # ---------------- sections
    fig, (a1, a3, a2) = plt.subplots(1, 3, figsize=(24, 8.5), gridspec_kw={"width_ratios": [1.3, 1.3, 1]})
    for ax, origin, normal, axes, title, lim in (
            (a1, (0, 28, 0), (0, 1, 0), (0, 2), "A-A  at y = +28 (through the left roof screws), looking from the left", (-100, 100)),
            (a3, (0, 0.01, 0), (0, 1, 0), (0, 2), "C-C  at y = 0 (LiDAR, nose, lens funnel), looking from the left", (-100, 100)),
            (a2, (-32, 0, 0), (1, 0, 0), (1, 2), "B-B  at x = −32 (through the charge window), looking forward", (-80, 80))):
        for n, m in meshes.items():
            g = loops(m, origin, normal, axes)
            draw(ax, g, colour(n), alpha=0.9 if n.startswith("stack_deck") else 0.75)
        scan = stack.deck_top(p) + p.lidar.height - p.lidar.window_below_top
        ax.axhline(scan, color="red", lw=1, ls="--")
        ax.text(lim[0] + 2, scan + 1.5, f"scan plane {scan:.1f}", color="red", fontsize=8)
        ax.axhspan(scan - 2, scan + 2, color="red", alpha=0.07)
        for z, lab in ((zr, f"roof {zr:.1f}"), (zr + s.gasket[1], f"gasket {s.gasket[0]:.0f} → {s.gasket[1]} mm"),
                       (stack.expansion_plate.plate_top(p), "plate top"), (stack.deck_top(p), "lid top")):
            ax.axhline(z, color="grey", lw=0.4, ls=":")
            ax.text(lim[1] - 2, z + 0.8, f"{lab}  z {z:.1f}", fontsize=7, ha="right", color="dimgrey")
        ax.set_aspect("equal")
        ax.set_xlim(*lim)
        ax.set_ylim(30, 205)
        ax.grid(alpha=0.25)
        ax.set_title(title, fontsize=9)
        ax.set_xlabel("x (mm)" if axes[0] == 0 else "y (mm)")
        ax.set_ylabel("z above ground (mm)")
    a1.annotate("boss + 45° corbel,\ncaptive M3 into the\nroof hole / tub web", (61.7, 100), xytext=(70, 120), fontsize=7,
                arrowprops=dict(arrowstyle="->", lw=0.6))
    kz = stack.key_hole_z(p, 61.725)
    a1.annotate("hex-key hole + TPU cap\n(on the nose)", (61.7, kz), xytext=(66, kz + 30), fontsize=7,
                arrowprops=dict(arrowstyle="->", lw=0.6))
    if stack.sealed(p):
        lx, _, lz = s.lens
        a3.annotate(f"lens funnel: concave cone,\nØ{s.lens_hole:.0f} at the lens, {s.lens_fov:.0f}° included",
                    (lx + 5, lz), xytext=(60, 70), fontsize=7, arrowprops=dict(arrowstyle="->", lw=0.6))
        if stack.windows(p) and not stack.pod(p):
            a3.annotate("front window on the slope", (stack.nose_x(p, 140), 140), xytext=(62, 185), fontsize=7,
                        arrowprops=dict(arrowstyle="->", lw=0.6))
    fig.tight_layout()
    fig.savefig(out / "stack_sections.png", dpi=120)
    plt.close(fig)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
