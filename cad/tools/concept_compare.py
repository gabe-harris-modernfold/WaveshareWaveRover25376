"""Compare the model's pod hood against the owner's concept render, view by view, at the trace's scale.

    python cad/tools/concept_compare.py --config cad/config/payload_stack.yaml

For the front, left side and rear views:
- left: the concept image, the outline of the model hood as seen (blue: the rest of the rover hides what is behind
  it, as in the concept), and the hand-traced features (green);
- right: the model's shaded elevation, the concept's silhouette over it (red dashed).

The silhouettes are compared on the concept's own pixel grid (0.502 mm/px, cad/concept/pod_trace.json). Measures:
- IoU;
- the boundary distance from each outline to the other: mean, 95th percentile and max, in mm.

"hood" counts the printed hood and the turret. "+ chassis skirts" also counts the rover's own aluminium side
skirts, which fill the concept's tan dip between the wheels. Writes cad/out/drawings/concept_compare.png and
concept_compare.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from scipy import ndimage as ndi  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tools"))
from wave_rover_cad import build_parts, load_params  # noqa: E402
from wave_rover_cad.mesh import to_mesh  # noqa: E402

import pod_drawing  # noqa: E402
import trace_concept as tc  # noqa: E402

HOOD = ("stack_deck", "stack_hood_rear", "stack_lidar_mount")
SKIRTS = ("skirt_left", "skirt_right")
SS = 3   # supersampling when rasterising the model


def view_frame(d: dict, view: str):
    """(image quadrant, centre col, ground row) for a view; h (horizontal, mm) = (col - centre) * S."""
    a = d["anchors"]
    if view == "side":
        return "sideA", a["side_centre_cols"][0], a["side_ground_rows"][0]
    if view == "front":
        return "front", a["front_centre_col"], a["front_ground_row_from_lens"]
    return "rear", a["rear_centre_col"], a["front_ground_row_from_lens"]


def visible(parts: dict, names: tuple, view: str, c: float, g: float, S: float) -> np.ndarray:
    """Pixels where one of `names` is the nearest surface, the rest of the rover hiding it (painter's order on 3 mm
    triangles): a render of the model, as the concept is, not its x-ray silhouette."""
    import trimesh

    f, r, u, _ = pod_drawing.VIEWS[view]
    f, r, u = (np.asarray(v, float) for v in (f, r, u))
    tris, lab = [], []
    for n, (m, _) in parts.items():
        v, fc = trimesh.remesh.subdivide_to_size(m.vertices, m.faces, max_edge=3.0)
        t = v[fc]
        tris.append(t)
        lab.append(np.full(len(t), 255 if n in names else 0, np.uint8))
    t, lab = np.concatenate(tris), np.concatenate(lab)
    order = np.argsort(-(t.mean(axis=1) @ f))       # farthest first
    t, lab = t[order], lab[order]
    cols = (c + (t @ r) / S) * SS
    rows = (g - (t @ u) / S) * SS
    img = Image.new("L", (tc.Q * SS, tc.Q * SS), 0)
    dr = ImageDraw.Draw(img)
    for cc, rr, k in zip(cols.tolist(), rows.tolist(), lab.tolist()):
        dr.polygon(list(zip(cc, rr)), fill=k)
    a = np.asarray(img, float).reshape(tc.Q, SS, tc.Q, SS).mean(axis=(1, 3))
    return a > 127


def boundary(m: np.ndarray) -> np.ndarray:
    return m & ~ndi.binary_erosion(m)


def compare(model: np.ndarray, concept: np.ndarray, S: float) -> dict:
    inter, union = (model & concept).sum(), (model | concept).sum()
    bm, bc = boundary(model), boundary(concept)
    d_to_c = ndi.distance_transform_edt(~bc)[bm] * S
    d_to_m = ndi.distance_transform_edt(~bm)[bc] * S
    both = np.concatenate([d_to_c, d_to_m])
    return {"iou": round(float(inter / union), 3), "mean_mm": round(float(both.mean()), 2),
            "p95_mm": round(float(np.percentile(both, 95)), 2), "max_mm": round(float(both.max()), 2),
            "area_model_cm2": round(float(model.sum() * S * S / 100), 1), "area_concept_cm2": round(float(concept.sum() * S * S / 100), 1)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(HERE / "config" / "payload_stack.yaml"))
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--out", default=str(HERE / "out" / "drawings"))
    a = ap.parse_args(argv)
    p = load_params(a.config, ["payload.d500=true", *a.set])
    d = json.loads((HERE / "concept" / "pod_trace.json").read_text())
    S = d["scale_mm_per_px"]
    im = np.asarray(Image.open(tc.SRC).convert("RGB"))
    tan = tc.masks(im.astype(float))[0]

    parts, _ = build_parts(p)
    meshes = {q.name: (to_mesh(q.shape, 0.15, 0.3), q.color) for q in parts}
    tris, normals, colors = pod_drawing.soup(meshes)

    fig, axs = plt.subplots(3, 2, figsize=(15, 22))
    report = {}
    for row, view in enumerate(("front", "side", "rear")):
        quad, c, g = view_frame(d, view)
        f, r, u, title = pod_drawing.VIEWS[view]
        r, u = np.asarray(r, float), np.asarray(u, float)
        mh = ndi.binary_fill_holes(visible(meshes, HOOD, view, c, g, S))   # filled, as the concept's outline is
        mhs = ndi.binary_fill_holes(visible(meshes, HOOD + SKIRTS, view, c, g, S))
        ms = mhs & ~mh
        concept = tc.body(tan, quad)
        report[view] = {"hood": compare(mh, concept, S), "hood + chassis skirts": compare(mhs, concept, S)}
        r0, c0 = tc.QUAD[quad]
        crop = im[r0:r0 + tc.Q, c0:c0 + tc.Q]
        ext = [(-0.5 - c) * S, (tc.Q - 0.5 - c) * S, (g - tc.Q + 0.5) * S, (g + 0.5) * S]
        axl, axr = axs[row]
        axl.imshow(crop, extent=ext, origin="upper")
        axl.contour(mh[::-1], levels=[0.5], colors="blue", linewidths=1.2, extent=[ext[0], ext[1], ext[2], ext[3]])
        axl.contour(ms[::-1], levels=[0.5], colors="deepskyblue", linewidths=0.8, linestyles=":", extent=ext)
        if view == "front":
            for key in ("face", "vent_front"):
                q = np.array(d[key])
                axl.plot(np.r_[q[:, 0], q[0, 0]], np.r_[q[:, 1], q[0, 1]], color="lime", lw=0.9)
            q = np.array(d["vent_front"])
            axl.plot(np.r_[-q[:, 0], -q[0, 0]], np.r_[q[:, 1], q[0, 1]], color="lime", lw=0.9)
        if view == "side":
            for key in ("panel", "vent_side"):
                q = np.array(d[key])
                axl.plot(np.r_[-q[:, 0], -q[0, 0]], np.r_[q[:, 1], q[0, 1]], color="lime", lw=0.9)
        h = report[view]["hood"]
        axl.set_title(f"CONCEPT {view.upper()} + model hood outline (blue)\nIoU {h['iou']}, edge gap mean {h['mean_mm']} / "
                      f"95% {h['p95_mm']} / max {h['max_mm']} mm", fontsize=10)
        pod_drawing.elevation(axr, tris, normals, colors, view)
        axr.contour(concept[::-1], levels=[0.5], colors="red", linewidths=1.0, linestyles="--", extent=ext)
        axr.set_title(f"MODEL {title} + concept outline (red dashed)", fontsize=10)
        for ax in (axl, axr):
            ax.set_xlim(-115, 115)
            ax.set_ylim(-5, 215)
            ax.set_aspect("equal")
            ax.grid(alpha=0.2)
    fig.suptitle("Pod hood vs the owner's concept render: one scale for every view (0.502 mm/px), traced by "
                 "cad/tools/trace_concept.py", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.975))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / "concept_compare.png", dpi=90)
    plt.close(fig)
    (out / "concept_compare.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print(out / "concept_compare.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
