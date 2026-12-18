"""Orthographic elevations of the whole rover with the pod hood: front, left side, rear and top, laid out like the
owner's concept sheet. Drawn from the model's meshes (flat-shaded, painter's order), not hand-drawn.

    python cad/tools/pod_drawing.py --config cad/config/payload_stack.yaml

Writes cad/out/drawings/pod_elevations.png.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from wave_rover_cad import build_parts, load_params, stack  # noqa: E402
from wave_rover_cad.mesh import to_mesh  # noqa: E402

# view: (looking along, right, up, title)
VIEWS = {
    "front": ((-1, 0, 0), (0, 1, 0), (0, 0, 1), "FRONT"),
    "side": ((0, -1, 0), (-1, 0, 0), (0, 0, 1), "LEFT SIDE (front to the left)"),
    "rear": ((1, 0, 0), (0, -1, 0), (0, 0, 1), "REAR"),
    "top": ((0, 0, -1), (1, 0, 0), (0, 1, 0), "TOP (front to the right)"),
}


def soup(meshes: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    tris, normals, cols = [], [], []
    import trimesh

    for m, rgba in meshes.values():
        # small triangles keep the painter's order right where two surfaces lie close (apron 0.3 over the end cap)
        v, f = trimesh.remesh.subdivide_to_size(m.vertices, m.faces, max_edge=3.0)
        m = trimesh.Trimesh(v, f, process=False)
        tris.append(m.triangles)
        normals.append(m.face_normals)
        cols.append(np.tile(np.asarray(rgba[:3], float), (len(m.faces), 1)))
    return np.concatenate(tris), np.concatenate(normals), np.concatenate(cols)


def elevation(ax, tris, normals, cols, view) -> None:
    f, r, u, title = VIEWS[view]
    f, r, u = (np.asarray(v, float) for v in (f, r, u))
    t, n, c = tris, normals, cols   # no back-face culling: the painter's order hides the far side
    depth = (t.mean(axis=1) @ f)
    order = np.argsort(-depth)                          # farthest first
    t, n, c = t[order], n[order], c[order]
    light = -f * 0.75 + u * 0.5 - r * 0.45
    light /= np.linalg.norm(light)
    shade = 0.42 + 0.58 * np.abs(n @ light)
    fc = np.clip(c * shade[:, None], 0, 1)
    pts = np.stack([t @ r, t @ u], axis=-1)
    ax.add_collection(PolyCollection(pts, facecolors=fc, edgecolors=fc, linewidths=0.2))
    ax.set_title(title, fontsize=10, fontweight="bold")
    ax.set_aspect("equal")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(HERE / "config" / "payload_stack.yaml"))
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--out", default=str(HERE / "out" / "drawings"))
    a = ap.parse_args(argv)
    p = load_params(a.config, a.set)
    parts, _ = build_parts(p)
    meshes = {q.name: (to_mesh(q.shape, 0.15, 0.3), q.color) for q in parts}
    tris, normals, cols = soup(meshes)
    s, L = p.stack, p.lidar
    zt = stack.deck_top(p)
    scan = zt + L.height - L.window_below_top
    head = zt + L.height
    zr = stack.roof_top(p)
    import json

    tr = json.loads((HERE / "concept" / "pod_trace.json").read_text())
    hood = [q.shape for q in parts if q.name in ("stack_deck", "stack_hood_rear")]
    bbs = [h.BoundingBox() for h in hood]
    x0, x1 = min(b.xmin for b in bbs), max(b.xmax for b in bbs)
    fy = max(b.ymax for b in bbs)
    hw = max(w for w, z in zip(tr["half_width"], tr["z"]) if w is not None and z is not None and z > 110)

    fig, axs = plt.subplots(2, 2, figsize=(17, 15))
    (af, aside), (arear, atop) = axs
    for ax, v in ((af, "front"), (aside, "side"), (arear, "rear"), (atop, "top")):
        elevation(ax, tris, normals, cols, v)
        ax.grid(alpha=0.18)
    for ax, lim in ((af, (-100, 100)), (arear, (-100, 100))):
        ax.set_xlim(*lim)
        ax.set_ylim(-5, 215)
    aside.set_xlim(-115, 115)
    aside.set_ylim(-5, 215)
    atop.set_xlim(-115, 115)
    atop.set_ylim(-100, 100)

    def hdim(ax, a_, b_, y, text, off=3.5):
        ax.annotate("", (a_, y), (b_, y), arrowprops=dict(arrowstyle="<->", lw=0.8))
        ax.text((a_ + b_) / 2, y + off, text, ha="center", fontsize=8)

    def vdim(ax, x, a_, b_, text):
        ax.annotate("", (x, a_), (x, b_), arrowprops=dict(arrowstyle="<->", lw=0.8))
        ax.text(x + 2, (a_ + b_) / 2, text, fontsize=8, rotation=90, va="center")

    for ax in (af, aside, arear):
        ax.axhline(scan, color="red", lw=0.9, ls="--")
        ax.text(ax.get_xlim()[0] + 3, scan + 2, f"scan plane {scan:.1f} (keep clear)", color="red", fontsize=8)
        for z, lab in ((zt, f"top {zt:.1f}"), (zr, f"roof {zr:.1f}"), (s.pod_turret[2], f"turret {s.pod_turret[2]:.0f}")):
            ax.axhline(z, color="grey", lw=0.4, ls=":")
            ax.text(ax.get_xlim()[1] - 2, z + 1, lab, fontsize=7, ha="right", color="dimgrey")
    hdim(af, -fy, fy, 82, f"skirt {2 * fy:.0f}", off=-7)
    hdim(af, -hw, hw, zt + 6, f"body {2 * hw:.0f}")
    vdim(af, 92, 0, head, f"overall {head:.0f}")
    hdim(arear, -fy, fy, 82, f"skirt {2 * fy:.0f}", off=-7)
    hdim(aside, -x1, -x0, zt + 6, f"hood {x1 - x0:.0f}")
    aside.axvline(-s.split_x, color="blue", lw=0.7, ls="--")
    aside.text(-s.split_x - 2, 30, "seam: either half lifts off", color="blue", fontsize=8, rotation=90, ha="right")
    hdim(atop, x0, x1, -88, f"hood {x1 - x0:.0f}")
    vdim(atop, 100, -fy, fy, f"{2 * fy:.0f}")
    atop.axvline(s.split_x, color="blue", lw=0.7, ls="--")
    atop.annotate("FRONT  →", (70, 90), fontsize=9)

    note = dict(fontsize=8, arrowprops=dict(arrowstyle="->", lw=0.6, color="black"))
    af.annotate("turret (on the LiDAR mount;\nstops below the head)", (24, 178), xytext=(38, 200), **note)
    lx, ly, lz = s.lens
    af.annotate("camera face: traced recess,\ntapers back to the lens", (12, lz + 8), xytext=(30, 140), **note)
    from wave_rover_cad import pod_trace

    ring, _ = pod_trace.lamp(p)
    if ring is not None:   # where the model put it (pod_lamp "fit" scales it between the chin and the face)
        lb = ring.BoundingBox()
        af.annotate(f"lamp bezel Ø{lb.zmax - lb.zmin:.1f} (lamp ⚠️ TBD)", ((lb.ymax + 1), (lb.zmin + lb.zmax) / 2),
                    xytext=(25, 40), **note)
    vy, vz = np.array(tr["vent_front"]).mean(axis=0)
    af.annotate("corner vent recess (blind:\nthe hood stays sealed)", (abs(vy), vz), xytext=(58, 150), **note)
    af.annotate("skirt over the roof edge", (fy - 4, zr - 2), xytext=(58, 112), **note)
    px, pz = np.array(tr["panel"]).mean(axis=0)
    aside.annotate("side panel recess", (-px, pz + 15), xytext=(-60, 182), **note)
    aside.annotate("arch, re-centred\non the real wheel", (-p.wheels.wheelbase / 2, zr + 2), xytext=(-110, 112), **note)
    aside.annotate("chassis's own side skirt\n(the concept's dip)", (0, 70), xytext=(-40, 20), **note)
    arear.annotate("DC jack / power openings,\nantenna slot", (-10, 88), xytext=(30, 40), **note)
    fig.suptitle("WAVE ROVER pod hood traced from the concept: elevations from the model (1.2 mm skin, tan PETG)", fontsize=12)
    fig.tight_layout()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / "pod_elevations.png", dpi=110)
    plt.close(fig)
    print(out / "pod_elevations.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
