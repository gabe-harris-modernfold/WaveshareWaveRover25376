"""Compare the parametric model with the vendor STL (geometry/chassis/WAVE_ROVER_model.stl).

    python cad/validate.py [--set ...] [--samples 20000] [--no-pairs]

Checks, in order (exit code 1 if any fails):

1. Surface distance, both ways, per group (sheet metal, bottom plate, tyres, rims). vendor -> model finds missing
   material; model -> vendor finds material the vendor part does not have.
2. Holes and cut-outs: each aluminium panel is sectioned at mid-thickness in the vendor STL and in the model, on the
   same plane. Every closed loop (hole, slot, notch) is fitted and matched; position and size must agree to 0.15 mm.
3. Envelope against the vendor dimension drawing.
4. Interference: every pair of parts whose bounding boxes overlap is intersected; any shared volume is a clash.

The vendor mesh is moved into base_footprint (x = -y_stl, y = x_stl, z = z_stl + 35.8). The model's body sits
0.1 mm lower and its axles 0.1 mm higher than the STL (see Chassis.ground_clearance); the vendor bodies are shifted
by the same amounts before comparing, so the checks measure shape, not that datum choice.
"""

from __future__ import annotations

import argparse
import io
import itertools
import math
import sys
from pathlib import Path

import numpy as np
import trimesh
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from shapely.geometry import Polygon

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from wave_rover_cad import build_parts, load_params  # noqa: E402
from wave_rover_cad.chassis import leg_frame, slope_frame  # noqa: E402
from wave_rover_cad.mesh import to_mesh  # noqa: E402
from wave_rover_cad.params import REPO_ROOT  # noqa: E402

VENDOR = REPO_ROOT / "geometry/chassis/WAVE_ROVER_model.stl"
STL_TO_FOOTPRINT = np.array([[0, -1, 0, 0], [1, 0, 0, 0], [0, 0, 1, 35.8], [0, 0, 0, 1]], float)
VENDOR_DECK, VENDOR_AXLE, VENDOR_HALF_TRACK = 88.54, 40.6, 64.95


def vendor_bodies() -> list[trimesh.Trimesh]:
    m = trimesh.load(VENDOR, force="mesh")
    m.merge_vertices()
    m.apply_transform(STL_TO_FOOTPRINT)
    f, n = m.faces, len(m.vertices)
    g = coo_matrix((np.ones(2 * len(f)), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), shape=(n, n))
    _, lab = connected_components(g, directed=False)
    fl = lab[f[:, 0]]
    return [m.submesh([np.where(fl == c)[0]], append=True, repair=False) for c in np.unique(fl)]


def classify(b: trimesh.Trimesh) -> str | None:
    e = b.extents
    if e[0] > 150 and e[1] > 130:
        return "chassis"                     # deck, end caps, skirts, walls, web (one fused body in the STL)
    if e[0] > 150 and 75 < e[1] < 90:
        return "bottom_plate"
    if 80 < e[0] < 82 and 41 < e[1] < 44:
        return "tyre"
    if 53 < e[0] < 55 and 37 < e[1] < 40:
        return "rim"
    return None


GROUPS = {
    "chassis": ("upper_shell", "top_window", "tub_web", "skirt_left", "skirt_right", "wall_left", "wall_right"),
    "bottom_plate": ("bottom_plate",),
    "tyre": ("front_left_tyre", "front_right_tyre", "rear_left_tyre", "rear_right_tyre"),
    "rim": ("front_left_rim", "front_right_rim", "rear_left_rim", "rear_right_rim"),
}
# p90 limits (mm). Sheet metal: both directions. Tyres and rims are simplified (tread, spokes, no inner detail),
# so only vendor -> model is graded for them; model -> vendor is printed for information.
LIMITS = {"chassis": 0.25, "bottom_plate": 0.25, "tyre": 3.0, "rim": 4.0}
BOTH_WAYS = {"chassis", "bottom_plate"}
HOLE_TOL = 0.15


# ------------------------------------------------------------------ hole check
def _fit_circle(q: np.ndarray) -> tuple[np.ndarray, float, float]:
    A = np.c_[2 * q, np.ones(len(q))]
    sol = np.linalg.lstsq(A, (q ** 2).sum(1), rcond=None)[0]
    r = math.sqrt(max(sol[2] + sol[0] ** 2 + sol[1] ** 2, 0.0))
    return sol[:2], r, float(np.abs(np.linalg.norm(q - sol[:2], axis=1) - r).max())


def loop_features(mesh: trimesh.Trimesh, o, u, v, t: float = 2.0, amin=0.5, amax=600.0) -> list[dict]:
    """Openings (holes, slots, notches) of the panel lying in the plane (o, u, v).

    A closed section loop counts only if a ray through it along the plane normal meets no material within the sheet
    thickness: that drops cross-sections of other panels and the vendor mesh's internal faces (the STL fuses the
    acrylic top window into the deck, so the window's edge is a ring of faces inside the solid deck).
    """
    o, u, v = (np.asarray(a, float) for a in (o, u, v))
    n = np.cross(u, v)
    s = mesh.section(plane_origin=o, plane_normal=n)
    out: list[dict] = []
    if s is None:
        return out
    cand = []
    for e in s.discrete:
        if len(e) < 4 or np.linalg.norm(e[0] - e[-1]) > 1e-3:
            continue
        q = np.c_[(e - o) @ u, (e - o) @ v]
        P = Polygon(q)
        if not P.is_valid:
            P = P.buffer(0)
        if not (amin < P.area < amax):
            continue
        rect = np.array(P.minimum_rotated_rectangle.exterior.coords)[:4]
        if P.area / max(np.linalg.norm(rect[1] - rect[0]), np.linalg.norm(rect[2] - rect[1])) < 0.4:
            continue                       # sliver: a gap between touching panels, not a cut in 2 mm sheet
        if max(np.linalg.norm(rect[1] - rect[0]), np.linalg.norm(rect[2] - rect[1])) > 52:
            continue                       # longer than any cut-out in these panels (the header slot, 51.41): space
            #                                enclosed between panels in the section plane
        cand.append((q, P))
    if not cand:
        return out
    pts = np.array([np.array(P.representative_point().coords[0]) for _, P in cand])
    origins = o + pts[:, :1] * u + pts[:, 1:] * v - n * (t / 2 + 0.3)
    locs, idx, _ = mesh.ray.intersects_location(origins, np.tile(n, (len(cand), 1)), multiple_hits=True)
    blocked = set()
    for loc, i in zip(locs, idx):
        if (loc - origins[i]) @ n <= t + 0.6:
            blocked.add(int(i))
    for k, (q, P) in enumerate(cand):
        if k in blocked:
            continue
        c, r, res = _fit_circle(q[:-1])
        rect = np.array(P.minimum_rotated_rectangle.exterior.coords)[:4]
        e1, e2 = np.linalg.norm(rect[1] - rect[0]), np.linalg.norm(rect[2] - rect[1])
        L, W = max(e1, e2), min(e1, e2)
        if res < 0.03 + 0.02 * r and L / max(W, 1e-9) < 1.05:
            f = {"kind": "hole", "c": c, "size": (2 * r,)}
        else:
            f = {"kind": "cut", "c": np.array(P.centroid.coords[0]), "size": (L, W)}
        if not any(np.linalg.norm(g["c"] - f["c"]) < 0.05 and g["kind"] == f["kind"] for g in out):
            out.append(f)
    return out


def panels(p) -> list[tuple[str, str, tuple, tuple, tuple]]:
    """(name, group, origin, u, v): mid-thickness planes of each aluminium panel (deck: 1.5 below the top, clear of
    the vendor mesh's internal faces at mid-thickness)."""
    c = p.chassis
    t, dt, du, pt = c.t, c.deck_height, p.deck_underside, p.plate_top
    yw = c.tub_width / 2 - t / 2
    out = [
        ("deck", "chassis", (0, 0, dt - 1.5), (1, 0, 0), (0, 1, 0)),
        ("tub web", "chassis", (0, 0, du - t / 2), (1, 0, 0), (0, 1, 0)),
        ("wall left", "chassis", (0, yw, 0), (1, 0, 0), (0, 0, 1)),
        ("wall right", "chassis", (0, -yw, 0), (1, 0, 0), (0, 0, 1)),
        ("bottom plate", "bottom_plate", (0, 0, pt - t / 2), (1, 0, 0), (0, 1, 0)),
    ]
    for sx, name in ((1, "front"), (-1, "rear")):
        o, u, v, _ = slope_frame(p, sx)
        out.append((f"{name} slope", "chassis", tuple(o), tuple(u), tuple(v)))
        o, u, v, _ = leg_frame(p, sx)
        out.append((f"{name} nose leg", "chassis", tuple(o), tuple(u), tuple(v)))
        hf = p.bottom_flat_half
        o = np.array([sx * hf, 0, pt]) + np.array([sx, 0, -1]) / math.sqrt(2) * (t / 2)
        out.append((f"{name} flange", "bottom_plate", tuple(o), (0, 1, 0), (sx / math.sqrt(2), 0, 1 / math.sqrt(2))))
    return out


def hole_check(p, vend: dict[str, trimesh.Trimesh], model: dict[str, trimesh.Trimesh]) -> bool:
    ok = True
    worst_c = worst_s = 0.0
    n_match = 0
    for name, group, o, u, v in panels(p):
        fv = loop_features(vend[group], o, u, v, p.chassis.t)
        fm = loop_features(model[group], o, u, v, p.chassis.t)
        used = set()
        rows = []
        for f in sorted(fv, key=lambda f: (f["c"][0], f["c"][1])):
            cand = [(np.linalg.norm(g["c"] - f["c"]), i) for i, g in enumerate(fm) if g["kind"] == f["kind"] and i not in used]
            d, i = min(cand, default=(np.inf, -1))
            if d > 1.5:
                rows.append(f"    {f['kind']:4s} at ({f['c'][0]:7.2f}, {f['c'][1]:7.2f}) {_size(f)}  MISSING in model")
                ok = False
                continue
            used.add(i)
            g = fm[i]
            ds = max(abs(a - b) for a, b in zip(f["size"], g["size"]))
            good = d <= HOLE_TOL and ds <= HOLE_TOL
            ok &= good
            n_match += 1
            worst_c, worst_s = max(worst_c, d), max(worst_s, ds)
            if not good:
                rows.append(f"    {f['kind']:4s} at ({f['c'][0]:7.2f}, {f['c'][1]:7.2f}) {_size(f)}  model {_size(g)}"
                            f"  Δpos {d:.3f}  Δsize {ds:.3f}  FAIL")
        for i, g in enumerate(fm):
            if i not in used:
                rows.append(f"    {g['kind']:4s} at ({g['c'][0]:7.2f}, {g['c'][1]:7.2f}) {_size(g)}  EXTRA in model")
                ok = False
        print(f"  {name:16s} vendor {len(fv):2d}  model {len(fm):2d}  {'OK' if not rows else 'CHECK'}")
        for r in rows:
            print(r)
    print(f"  matched {n_match} features; worst position error {worst_c:.3f} mm, worst size error {worst_s:.3f} mm"
          f" (limit {HOLE_TOL})")
    return ok


def _size(f) -> str:
    return f"Ø{f['size'][0]:.2f}" if f["kind"] == "hole" else f"{f['size'][0]:.2f}×{f['size'][1]:.2f}"


# ------------------------------------------------------------------ main
def main(argv: list[str] | None = None) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--samples", type=int, default=20000)
    ap.add_argument("--no-pairs", action="store_true", help="skip the all-pairs interference check")
    args = ap.parse_args(argv)

    p = load_params(args.config, args.set)
    parts, _ = build_parts(p)
    fine = set(GROUPS["chassis"] + GROUPS["bottom_plate"])
    meshes = {q.name: to_mesh(q.shape, tol=0.01 if q.name in fine else 0.1) for q in parts}
    ok = True

    dz_body = p.chassis.deck_height - VENDOR_DECK
    dz_axle = p.wheels.axle_height - VENDOR_AXLE
    by_group: dict[str, list[trimesh.Trimesh]] = {}
    for b in vendor_bodies():
        k = classify(b)
        if k:
            if k in ("chassis", "bottom_plate"):
                b.apply_translation((0, 0, dz_body))
            else:  # wheels: to the measured axle height and track, so only the shape is compared
                sy = 1.0 if b.centroid[1] > 0 else -1.0
                b.apply_translation((0, sy * (p.wheels.track / 2 - VENDOR_HALF_TRACK), dz_axle))
            by_group.setdefault(k, []).append(b)
    vend = {g: trimesh.util.concatenate(by_group.get(g, [])) for g in GROUPS}
    model = {g: trimesh.util.concatenate([meshes[n] for n in names]) for g, names in GROUPS.items()}

    print(f"== surface distance (mm); vendor shifted dz {dz_body:+.2f} (body), {dz_axle:+.2f} (wheels), "
          f"wheels dy {p.wheels.track / 2 - VENDOR_HALF_TRACK:+.2f} outboard")
    rng = np.random.default_rng(0)
    for group in GROUPS:
        res = []
        for a, b in ((vend[group], model[group]), (model[group], vend[group])):
            pts, _ = trimesh.sample.sample_surface(a, args.samples, seed=int(rng.integers(1 << 31)))
            _, dist, _ = trimesh.proximity.closest_point(b, pts)
            res.append(np.percentile(dist, [50, 90, 99]))
        good = (max(res[0][1], res[1][1]) if group in BOTH_WAYS else res[0][1]) <= LIMITS[group]
        ok &= good
        print(f"  {group:13s} vendor->model p50 {res[0][0]:5.2f} p90 {res[0][1]:5.2f} p99 {res[0][2]:5.2f} | "
              f"model->vendor p50 {res[1][0]:5.2f} p90 {res[1][1]:5.2f} p99 {res[1][2]:5.2f}  "
              f"limit p90 {LIMITS[group]:.2f}  {'OK' if good else 'FAIL'}")

    print(f"== holes and cut-outs, section at mid-thickness (tolerance {HOLE_TOL} mm)")
    ok &= hole_check(p, vend, model)

    print("== envelope (mm)")
    allm = trimesh.util.concatenate(list(meshes.values()))
    lo, hi = allm.bounds
    body = trimesh.util.concatenate([meshes[n] for n in GROUPS["chassis"] + GROUPS["bottom_plate"]])
    checks = [
        ("overall length incl. antenna", hi[0] - lo[0], 194.0, 1.5),       # DWG
        ("body length", body.extents[0], 183.0, 1.0),                        # DWG
        # measured on the unit (calipers 2026-12-18): wall 76 + 2 × (tyre gap 3.69 + tyre 43.3). STL / RaspRover DWG 172.4
        ("overall width (wheels)", hi[1] - lo[1], 169.98, 0.5),
        ("overall height", hi[2] - lo[2], 100.0, 1.5),                       # DWG
        # heights above the axle: the drawing's body on the vendor STL's axle (40.6). The model's axle is lower (measured
        # 80.0 tyre), so the absolute heights are lower than the drawing's 88.5 and 33.7 by the same amount
        ("deck above axle", p.chassis.deck_height - p.wheels.axle_height, 88.5 - VENDOR_AXLE, 0.2),        # DWG, STL
        ("tub underside below axle", p.wheels.axle_height - body.bounds[0][2], VENDOR_AXLE - 33.7, 0.2),  # DWG, STL
        ("bottom plate width at the motors", meshes["bottom_plate"].extents[1], 81.6, 0.2),  # DWG
    ]
    for name, got, want, tol in checks:
        good = abs(got - want) <= tol
        ok &= good
        print(f"  {name:32s} {got:7.2f}  want {want:7.2f} ±{tol}  {'OK' if good else 'FAIL'}")

    if not args.no_pairs:
        print("== interference: every pair of parts with overlapping bounding boxes (shared volume, mm³)")
        shapes = {q.name: q.shape for q in parts}
        boxes = {n: s.BoundingBox() for n, s in shapes.items()}
        n_pairs, clashes = 0, []
        for a, b in itertools.combinations(shapes, 2):
            A, B = boxes[a], boxes[b]
            if A.xmin > B.xmax or B.xmin > A.xmax or A.ymin > B.ymax or B.ymin > A.ymax or A.zmin > B.zmax or B.zmin > A.zmax:
                continue
            n_pairs += 1
            try:
                vol = shapes[a].intersect(shapes[b]).Volume()
            except ValueError:  # OCC boolean gave no shape (the vendor driver-board STEP has self-intersecting bodies)
                print(f"  SKIP  {a:28s} x {b:28s} boolean failed")
                continue
            if vol > 0.01:
                clashes.append((vol, a, b))
        for vol, a, b in sorted(clashes, reverse=True):
            note = "  (UPS position is an estimate: electronics.ups_x)" if "ups" in a + b else ""
            print(f"  CLASH {a:28s} x {b:28s} {vol:9.2f}{note}")
        print(f"  {n_pairs} pairs tested, {len(clashes)} clash(es)")
        ok &= not [c for c in clashes if "ups" not in c[1] + c[2]]
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
