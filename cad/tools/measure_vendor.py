"""Measure the aluminium panels of the vendor STL: hole table per panel, and regenerate outlines.py.

    python cad/tools/measure_vendor.py            # print every hole / slot / notch, per panel
    python cad/tools/measure_vendor.py --outlines # also rewrite cad/wave_rover_cad/outlines.py

Each panel is sectioned at mid-thickness on the plane the model uses (validate.panels), so every opening comes out as
a closed loop; circles are least-squares fitted (residual printed), other cut-outs are given as centre and
minimum-rectangle size. Coordinates are base_footprint in the vendor's own datum (deck at 88.54).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import trimesh
from shapely.geometry import Polygon

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

from validate import classify, loop_features, panels, vendor_bodies  # noqa: E402
from wave_rover_cad import load_params  # noqa: E402

OUTLINES = HERE / "wave_rover_cad" / "outlines.py"


def vendor_groups() -> dict[str, trimesh.Trimesh]:
    groups: dict[str, list[trimesh.Trimesh]] = {}
    for b in vendor_bodies():
        k = classify(b)
        if k:
            groups.setdefault(k, []).append(b)
    return {k: trimesh.util.concatenate(v) for k, v in groups.items()}


def hole_table(p, vend) -> None:
    for name, group, o, u, v in panels(p):
        feats = loop_features(vend[group], o, u, v, p.chassis.t)
        print(f"== {name} ({len(feats)} openings; u, v in the panel plane)")
        for f in sorted(feats, key=lambda f: (f["c"][0], f["c"][1])):
            size = f"Ø{f['size'][0]:.3f}" if f["kind"] == "hole" else f"{f['size'][0]:.2f} × {f['size'][1]:.2f}"
            print(f"   {f['kind']:4s}  ({f['c'][0]:8.3f}, {f['c'][1]:8.3f})  {size}")


def _loop_xy(mesh: trimesh.Trimesh, z: float, pick) -> list[np.ndarray]:
    s = mesh.section(plane_origin=(0, 0, z), plane_normal=(0, 0, 1))
    return [e[:, :2] for e in s.discrete if pick(Polygon(e[:, :2]))]


def _fmt(name: str, pts, doc: str) -> str:
    pts = [(round(float(a), 2), round(float(b), 2)) for a, b in pts]
    out = f"# {doc}\n{name}: tuple[tuple[float, float], ...] = (\n"
    for i in range(0, len(pts), 6):
        out += "    " + " ".join(f"({a}, {b})," for a, b in pts[i:i + 6]) + "\n"
    return out + ")\n\n"


def deck_window(body: trimesh.Trimesh, deck_top: float = 88.54, t: float = 2.0) -> np.ndarray:
    """The window opening: top edges of the vertical faces that run the deck thickness, polygonised; the largest loop."""
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union

    c, n = body.triangles_center, body.face_normals
    sel = (np.abs(n[:, 2]) < 0.3) & (np.abs(c[:, 0]) < 64) & (np.abs(c[:, 1]) < 42) & (c[:, 2] > deck_top - t - 0.1)
    segs = []
    for tri in body.triangles[sel]:
        top = [v for v in tri if abs(v[2] - deck_top) < 0.01]
        if len(top) == 2 and np.linalg.norm(top[0][:2] - top[1][:2]) > 1e-4:
            segs.append(LineString([tuple(top[0][:2].round(4)), tuple(top[1][:2].round(4))]))
    poly = max(polygonize(unary_union(segs)), key=lambda q: q.area).simplify(0.02)
    if not poly.exterior.is_ccw:
        poly = Polygon(list(poly.exterior.coords)[::-1])
    return np.array(poly.exterior.coords)[:-1]


def write_outlines(vend) -> None:
    body, plate = vend["chassis"], vend["bottom_plate"]
    web = _loop_xy(body, 85.5, lambda P: P.area > 1000 and abs(P.centroid.y) < 5)
    front = max(web, key=lambda q: q[:, 0].mean())
    rear = min(web, key=lambda q: q[:, 0].mean())
    big = max(_loop_xy(plate, 34.8, lambda P: P.area > 1000), key=lambda q: Polygon(q).area)
    simp = [np.array(Polygon(q).simplify(0.03).exterior.coords)[:-1] for q in (front, rear, big)]
    plan = []
    for x, y in simp[2]:
        if abs(x) > 65.8:                    # mid-plane cut through the flange bend: extend at flange width
            if abs(y) > 34.0:
                plan.append((np.sign(x) * 90.0, np.sign(y) * 36.0))
            continue
        plan.append((x, y))
    plan = [q for i, q in enumerate(plan) if i == 0 or q != plan[i - 1]]
    txt = '''"""Measured outlines of the sheet-metal parts that are too irregular to describe with a few numbers.

Every polyline is in base_footprint (x forward, y left), millimetres, taken from a section of the vendor STL
(geometry/chassis/WAVE_ROVER_model.stl, x = -y_stl, y = x_stl, z = z_stl + 35.8) and simplified to 0.03 mm.
Regenerate with cad/tools/measure_vendor.py --outlines.
"""

from __future__ import annotations

'''
    txt += _fmt("WEB_FRONT", simp[0], "Top web of the tub (joins the two side walls under the deck), front piece. STL section z = 85.5.")
    txt += _fmt("WEB_REAR", simp[1], "Top web, rear piece. STL section z = 85.5.")
    txt += _fmt("DECK_WINDOW", deck_window(body), "Opening in the deck for the tinted acrylic top window (the window fills it, flush, 2 mm). Outline of\n"
                "# the opening's wall faces at the deck top, simplified to 0.02 mm. The vendor STL fuses the acrylic into the deck.")
    txt += _fmt("BOTTOM_PLATE", plan, "Bottom plate plan at mid-thickness (z = 34.8), with the ears to ±40.8 at the motors. The ends are\n"
                "# extended to x = ±90 at the flange width (±36): the 45° flanges are trimmed separately.")
    OUTLINES.write_text(txt, encoding="utf-8", newline="\n")
    print(f"wrote {OUTLINES}")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--outlines", action="store_true")
    args = ap.parse_args()
    p = load_params(sets=["chassis.deck_height=88.54", "chassis.ground_clearance=33.8"])  # vendor datum
    vend = vendor_groups()
    hole_table(p, vend)
    if args.outlines:
        write_outlines(vend)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
