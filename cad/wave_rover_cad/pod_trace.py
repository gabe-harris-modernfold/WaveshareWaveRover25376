"""The pod hood, built from the owner's concept render as traced by cad/tools/trace_concept.py (cad/concept/pod_trace.json).

The outer body is a ruled loft through horizontal sections, 1–2 mm apart. In each section at height z:
- the front reach, rear reach and half width are the traced side and front/rear silhouettes at that z;
- the front half is the superellipse (x / xf)^n + (|y| / w)^n = 1. Stack.pod_nose_n sets n: about 3–3.6 on the
  nose, which puts both corner vents (traced in the front AND the side view) on the surface; 8 on the boxy skirt;
- the rear half is a rectangle with small corners.

The skin is the body minus its exact 1.2 mm inward offset. An offset section at z is the intersection of the
sections at z ± dz, each eroded by √(k² − dz²): the 2D slices of a ball erosion. So the skin is wrap_t thick in 3D,
on the sloped nose and the shoulders too. The traced lines cut the bottom edge:
- side skirts: the side-view arches, each re-centred on its real wheel;
- front: the front-view chin;
- rear: the rear-view flare and the side-view rear corner.

Recesses (skin folded in by pod_recess, still wrap_t):
- the camera face (its floor tapers back to the lens);
- the corner vents;
- the side panels;
- the rear panel.

Inside, the seal is unchanged: a wall on the gasket (Stack.seal_box) with its foot, bosses and screws. From the
wall's top a 45° shelf runs out to the skin, so the air under the skirt stays outside the seal. The shelf prints
lid-down with no supports.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

import cadquery as cq
import numpy as np

from .geom import box, cyl, prism_xy, union_all
from .params import Params

TRACE_JSON = Path(__file__).resolve().parents[1] / "concept" / "pod_trace.json"
N_SECT = 96          # points round each loft section
FAR = 140.0


@lru_cache(maxsize=None)
def trace() -> dict:
    return json.loads(TRACE_JSON.read_text())


def _series(key: str, axis: str = "z"):
    d = trace()
    a = np.array(d[axis], float)
    v = np.array([np.nan if x is None else x for x in d[key]], float)
    ok = ~np.isnan(v)
    return a[ok], v[ok]


def _interp(x: float, xs: np.ndarray, vs: np.ndarray) -> float:
    return float(np.interp(x, xs, vs))


class Body:
    """Traced silhouettes as functions of z (and the bottom edges), with the params the model adds."""

    def __init__(self, p: Params):
        from . import stack

        s = p.stack
        self.z_top = stack.deck_top(p)
        low = trace()["rear_low"]
        self.z_lo = min(z for z, _ in low) - 2.0 if s.pod_rear_apron else 50.0   # the loft's bottom (the edges cut it)
        z, xf = _series("front_x")
        keep = z >= z[np.argmax(xf)] - 0.01   # below the front's lowest traced corner the chin carries on straight down
        self.xf = (z[keep], xf[keep])
        z, xr = _series("rear_x")
        keep = z >= z[np.argmin(xr)] - 0.01
        self.xr = (z[keep], xr[keep])
        z, w = _series("half_width")
        keep = z >= z[np.argmax(w)] - 0.01   # under the flare the width holds; the front/rear-view bottom lines cut it
        self.w = (z[keep], w[keep])
        self.rr = s.pod_corner
        self.nose_n = np.array(s.pod_nose_n, float)   # (z, exponent) of the front's superellipse
        self.hub_shift = trace()["anchors"]["concept_hub_x"] - p.wheels.wheelbase / 2
        x, b = _series("bottom_z", "x")
        self.bottom = (x, b)
        fb = np.array(trace()["front_bottom"], float)
        self.front_bottom = (fb[:, 0], fb[:, 1])
        sel = b[(x >= 95.0) & ~np.isnan(b)]
        self.chin_side = float(sel.min())            # side view: the lowest point of the nose (its chin), z 69.9
        self.chin = s.pod_chin
        z, wr = _series("half_width_rear_view")
        if s.pod_rear_apron:                         # lower panel (traced separately: it is not joined to the body)
            low = np.array(trace()["rear_low"], float)
            top_low = low[:, 0].max()
            sel = (z > top_low) & (z <= z[np.argmax(wr)])
            zz = np.concatenate([low[:, 0], z[sel]])
            ww = np.concatenate([low[:, 1], wr[sel]])
        else:
            sel = (z >= self.xr[0][0]) & (z <= z[np.argmax(wr)])
            zz, ww = z[sel], wr[sel]
        ww = np.maximum.accumulate(ww)
        self.rear_bottom = (np.concatenate([[0.0], ww + 1e-3 * np.arange(len(ww))]), np.concatenate([[zz[0]], zz]))
        self.skirt_clear = s.pod_skirt_clear

    def front(self, z: float) -> float:
        return _interp(z, *self.xf)

    def rear(self, z: float) -> float:
        return _interp(z, *self.xr)

    def half(self, z: float) -> float:
        return _interp(z, *self.w)

    def n(self, z: float) -> float:
        """Exponent of the front half's superellipse at z: boxy on the skirt, rounder on the nose (smoothstep between)."""
        zs, ns = self.nose_n[:, 0], self.nose_n[:, 1]
        i = int(np.clip(np.searchsorted(zs, z) - 1, 0, len(zs) - 2))
        f = min(1.0, max(0.0, (z - zs[i]) / (zs[i + 1] - zs[i])))
        f = f * f * (3 - 2 * f)
        return float(ns[i] + f * (ns[i + 1] - ns[i]))

    def section(self, z: float):
        """Plan section at z (shapely), None above the top: the front half (x ≥ 0) is the superellipse
        (x / xf)^n + (|y| / w)^n = 1, the rear half a rectangle to xr with rear corners of r pod_corner."""
        from shapely.geometry import Polygon
        from shapely.geometry import box as sbox

        if z > self.z_top + 1e-9:
            return None
        z = max(z, self.z_lo)
        xf, xr, w, n = self.front(z), self.rear(z), self.half(z), self.n(z)
        ts = np.linspace(-math.pi / 2, math.pi / 2, 121)
        front = Polygon([(xf * abs(math.cos(t)) ** (2 / n), w * math.copysign(abs(math.sin(t)) ** (2 / n), t)) for t in ts])
        rr = min(self.rr, w - 1e-3)
        rear = sbox(xr + rr, -(w - rr), 0.5, w - rr).buffer(rr, quad_segs=8).union(sbox(xr + rr, -w, 0.5, w)).intersection(
            sbox(xr - 1, -w - 1, 0.5, w + 1))   # overlaps the front half by 0.5 so the union is one polygon
        out = front.union(rear).buffer(0)
        return out if out.geom_type == "Polygon" else max(out.geoms, key=lambda g: g.area)

    def section_k(self, z: float, k: float):
        """Section of the body eroded by a ball of radius k (None where empty)."""
        if k <= 0:
            return self.section(z)
        out = None
        for j in range(9):
            dz = -k + 2 * k * j / 8
            s = self.section(z + dz)
            if s is None:
                return None
            e = s.buffer(-math.sqrt(max(k * k - dz * dz, 0.0)), quad_segs=24)
            out = e if out is None else out.intersection(e)
            if out.is_empty:
                return None
        if out.geom_type != "Polygon":
            out = max(out.geoms, key=lambda g: g.area)
        return out

    def surface_x(self, y: float, z: float) -> float:
        """x of the front surface at (y, z)."""
        from shapely.geometry import LineString

        s = self.section(z)
        hit = LineString([(-FAR, y), (FAR, y)]).intersection(s)
        return hit.bounds[2] if not hit.is_empty else -FAR

    def top_z(self, x: float, y: float) -> float:
        """Height of the outer surface above (x, y): bisection on the sections."""
        from shapely.geometry import Point

        lo, hi = self.z_lo, self.z_top
        pt = Point(x, y)
        if self.section(hi).contains(pt):
            return hi
        for _ in range(40):
            mid = (lo + hi) / 2
            if self.section(mid).contains(pt):
                lo = mid
            else:
                hi = mid
        return lo

    # ---- bottom edges (outer skin only)
    def side_edge(self, x: float) -> float:
        """Side-skirt bottom: the traced arch round each wheel, re-centred on the real hub; between the wheels it stays
        above the chassis's own side skirt."""
        xs, bs = self.bottom
        z = _interp(x + self.hub_shift if x >= 0 else x - self.hub_shift, xs, bs)
        hx, zc = self.skirt_clear
        if abs(x) <= hx:
            z = max(z, zc)
        return z

    def front_edge(self, y: float) -> float:
        """Front bottom edge: the front view's chin line; with pod_chin "side" it never dips below the side view's chin
        (the two views of the concept disagree by 12 mm), so only the corners keep the front view's line."""
        z = _interp(abs(y), *self.front_bottom)
        return max(z, self.chin_side) if self.chin == "side" else z

    def rear_edge(self, y: float) -> float:
        return _interp(abs(y), *self.rear_bottom)


_BODIES: dict = {}
_SOLIDS: dict = {}


def body(p: Params) -> Body:
    """Body for these params (cached on the Params object: the model builds from one Params at a time)."""
    hit = _BODIES.get(id(p))
    if hit is None or hit[0] is not p:
        hit = _BODIES[id(p)] = (p, Body(p))
    return hit[1]


# ------------------------------------------------------------------ solids
def _ray_resample(poly, c: tuple[float, float], n: int = N_SECT) -> list[tuple[float, float]]:
    """n boundary points of a star-shaped polygon, at even angles round c (so every section has the same layout)."""
    from shapely.geometry import LineString

    out = []
    ext = poly.exterior
    for i in range(n):
        a = 2 * math.pi * i / n
        d = (math.cos(a), math.sin(a))
        hit = LineString([c, (c[0] + 400 * d[0], c[1] + 400 * d[1])]).intersection(ext)
        pts = [hit] if hit.geom_type == "Point" else list(getattr(hit, "geoms", []))
        best = max(pts, key=lambda q: (q.x - c[0]) * d[0] + (q.y - c[1]) * d[1])
        out.append((best.x, best.y))
    return out


def _levels(z0: float, z1: float) -> list[float]:
    """Section heights: dense where the shape turns (flare, shoulders, the top)."""
    zs = list(np.arange(z0, 94.0, 2.0)) + list(np.arange(94.0, 106.0, 1.0)) + list(np.arange(106.0, 148.0, 2.0)) \
        + list(np.arange(148.0, z1, 1.0))
    zs = sorted({round(z, 3) for z in zs if z0 - 1e-6 <= z < z1 - 0.3} | {round(z1, 3)})
    return zs


def _loft(sections: list[tuple[float, list[tuple[float, float]]]], nseg: int = 16) -> cq.Solid:
    """Ruled loft (straight between close sections: a smooth loft overshoots). Each section is nseg spline pieces, not
    one periodic spline: OCC's volume integration is wrong by ~13 % on one long periodic spline face."""
    wires = []
    for z, pts in sections:
        v = [cq.Vector(x, y, z) for x, y in pts]
        m = len(v) // nseg
        edges = [cq.Edge.makeSpline(v[i * m:(i + 1) * m + 1] if i < nseg - 1 else v[i * m:] + [v[0]]) for i in range(nseg)]
        wires.append(cq.Wire.assembleEdges(edges))
    return cq.Solid.makeLoft(wires, ruled=True)


def _build_solid(p: Params, k: float) -> cq.Shape:
    b = body(p)
    zt = b.z_top - k
    secs = []
    for z in _levels(b.z_lo - (1.0 if k > 0 else 0.0), zt):   # inner lofts start lower: the skin stays open below
        s = b.section_k(min(max(z, b.z_lo + k), zt), k)
        if s is None or s.area < 1.0:
            continue
        secs.append((z, _ray_resample(s, (s.centroid.x, 0.0))))
    return _loft(secs)


def solid(p: Params, k: float = 0.0) -> cq.Shape:
    """The pod's outer volume offset inward by k (k = 0: the outer surface; wrap_t: inside the skin)."""
    key = (id(p), round(k, 4))
    hit = _SOLIDS.get(key)
    if hit is None or hit[0] is not p:
        hit = _SOLIDS[key] = (p, _build_solid(p, k))
    return hit[1]


def _xz_prism(pts, y0: float, y1: float) -> cq.Shape:
    wire = cq.Wire.makePolygon([cq.Vector(x, y0, z) for x, z in pts], close=True)
    return cq.Solid.extrudeLinear(cq.Face.makeFromWires(wire), cq.Vector(0, y1 - y0, 0))


def _yz_prism(pts, x0: float, x1: float) -> cq.Shape:
    wire = cq.Wire.makePolygon([cq.Vector(x0, y, z) for y, z in pts], close=True)
    return cq.Solid.extrudeLinear(cq.Face.makeFromWires(wire), cq.Vector(x1 - x0, 0, 0))


def _poly_pts(poly) -> list[tuple[float, float]]:
    return list(poly.exterior.coords)[:-1]


def bottom_cut(p: Params) -> cq.Shape:
    """Everything below the traced bottom edges: side skirts (|y| ≥ 40), front (x > 0) and rear (x < 0)."""
    b = body(p)
    xs = np.arange(-FAR, FAR + 0.1, 1.0)
    side = [(x, b.side_edge(x)) for x in xs] + [(FAR, 0.0), (-FAR, 0.0)]
    ys = np.arange(-FAR, FAR + 0.1, 0.5)
    front = [(y, b.front_edge(y)) for y in ys] + [(FAR, 0.0), (-FAR, 0.0)]
    rear = [(y, b.rear_edge(y)) for y in ys] + [(FAR, 0.0), (-FAR, 0.0)]
    return union_all([_xz_prism(side, 40.0, FAR), _xz_prism(side, -FAR, -40.0),
                      _yz_prism(front, 0.0, FAR), _yz_prism(rear, -FAR, 0.0)])


def _mirror_y(pts):
    return [(y, z) for y, z in pts] + [(-y, z) for y, z in reversed(pts)]


def recess_regions(p: Params, grow: float = 0.0) -> list[cq.Shape]:
    """Prisms through the surface that each recess marks (outline grown by `grow`): the corner vents (front view, along
    x), the side panels (side view, along y) and the rear panel above the 'smile' groove (rear view, along x)."""
    from shapely.geometry import Polygon

    d = trace()
    out = [_yz_prism(_poly_pts(Polygon(d["face"]).buffer(0).buffer(grow)), 20.0, FAR)]   # camera face
    vent = Polygon(d["vent_front"]).buffer(0).buffer(0.8, quad_segs=4).buffer(-0.8, quad_segs=4).simplify(0.2)   # pixel steps off
    for sg in (1, -1):
        v = Polygon([(sg * abs(y), z) for y, z in vent.exterior.coords]).buffer(grow + 0.0)
        out.append(_yz_prism(_poly_pts(v.buffer(0)), 20.0, FAR))
    panel = Polygon(d["panel"]).buffer(grow)
    for y0, y1 in ((20.0, FAR), (-FAR, -20.0)):
        out.append(_xz_prism(_poly_pts(panel), y0, y1))
    sm = d["smile"]
    ztop = max(z for _, z in d["panel"])
    y_end, z_end = sm[0]
    half = [(y_end + 8.0, z_end)] + [(abs(y), z) for y, z in sm]
    smile = [(y, z) for y, z in half] + [(-y, z) for y, z in reversed(half)]
    rear = Polygon(smile + [(-(y_end + 8.0), ztop), (y_end + 8.0, ztop)]).buffer(0).buffer(grow)
    out.append(_yz_prism(_poly_pts(rear), -FAR, -70.0))
    return out


def skin(p: Params) -> tuple[cq.Shape, cq.Shape]:
    """The skin with its recesses folded in (it steps in by pod_recess and stays wrap_t), and the outer volume after
    the recesses."""
    s = p.stack
    t, dd = s.wrap_t, s.pod_recess
    O, O_t, O_d, O_dt = (solid(p, k) for k in (0.0, t, dd, dd + t))
    R = union_all(recess_regions(p))
    Rg = union_all(recess_regions(p, grow=t))
    plain = O.cut(O_t).cut(R)
    floor = O_d.cut(O_dt).intersect(R)
    walls = O.cut(O_dt).intersect(Rg.cut(R))
    return union_all([plain, floor, walls]), O.cut(R.cut(O_d))


def _wedge(zc: float, half: float, along: str, up: float = 80.0) -> cq.Shape:
    pts = [(0.0, zc - half), (half + up, zc + up), (-half - up, zc + up)]
    return _xz_prism(pts, -FAR, FAR) if along == "x" else _yz_prism(pts, -FAR, FAR)


def seal_cone(p: Params, zc: float) -> cq.Shape:
    """{max(|x| - x1, |y| - hw) ≤ z - zc}: the seal box growing outward at 45° above zc (and shrinking below)."""
    x0, x1, hw, _ = p.stack.seal_box
    return _wedge(zc, x1, "x").intersect(_wedge(zc, hw, "y"))


def shelf_z(p: Params) -> float:
    from . import stack

    return stack.wall_bottom(p) + p.stack.pod_shelf


def shelf(p: Params) -> cq.Shape:
    """The seal wall up from the gasket and the 45° shelf from its top out to the skin."""
    from shapely.geometry import Polygon

    from . import stack

    s = p.stack
    t = s.wrap_t
    z0, zb = shelf_z(p), stack.wall_bottom(p)
    outer = Polygon(stack.wrap_outline(p))
    inner = outer.buffer(-t, join_style=2)
    wall = prism_xy(_poly_pts(outer), zb, z0 + 2.0).cut(prism_xy(_poly_pts(inner), zb - 1, z0 + 3.0))
    sh = seal_cone(p, z0 - 0.6).cut(seal_cone(p, z0 + t * math.sqrt(2)))
    sh = sh.intersect(box(0, 0, z0 + 40, 2 * FAR, 2 * FAR, 80)).intersect(solid(p, t / 2))
    return union_all([wall, sh])


def seal_air(p: Params, k: float = 0.0) -> cq.Shape:
    """The sealed air (inside the wall and above the shelf, below the skin), shrunk by k."""
    from shapely.geometry import Polygon

    from . import stack

    s = p.stack
    t = s.wrap_t
    zb = stack.wall_bottom(p) + s.seal_foot[1] + k
    inner = Polygon(stack.wrap_outline(p)).buffer(-(t + k), join_style=2)
    above = seal_cone(p, shelf_z(p) + (t + k) * math.sqrt(2))
    a = union_all([prism_xy(_poly_pts(inner), zb, stack.deck_top(p) + 10), above]).intersect(
        box(0, 0, (zb + 200) / 2, 2 * FAR, 2 * FAR, 200 - zb))
    return solid(p, t + k).intersect(a)


def hollow(p: Params, k: float = 0.0) -> cq.Shape:
    """The sealed air shrunk by k, recess bulges taken out: what parts inside must stay within."""
    s = p.stack
    t, dd = s.wrap_t, s.pod_recess
    bulge = union_all(recess_regions(p, grow=t + k)).cut(solid(p, dd + t + k))
    return seal_air(p, k).cut(bulge)


def face_pocket(p: Params) -> tuple[cq.Shape, cq.Shape]:
    """The camera's view window: the traced face recess (a recess region, so the skin folds in by pod_recess and
    follows the surface) and, from its floor, a pocket tapering back to the lens hole. The traced trapezoid is the
    camera's field of view (≈ 60° × 45°, ⚠️ not published). Returns (wall to add, air to cut)."""
    from shapely.geometry import Point, Polygon

    s = p.stack
    b = body(p)
    t, dd = s.wrap_t, s.pod_recess
    lx, ly, lz = s.lens
    xl = lx + 0.5
    r0 = s.lens_hole / 2
    c = (ly, lz)
    face = Polygon(trace()["face"]).buffer(0)

    def taper(poly, r, back):
        """Lens circle -> the outline on the surface, `back` behind it -> the same outline out in front (flat ends)."""
        ring = _resample_round(poly, c)
        a = [(b.surface_x(y, z) - back, y, z) for y, z in ring]
        far = [(FAR, y, z) for y, z in ring]
        circ = Point(c).buffer(r, quad_segs=32)
        bb = [(xl, y, z) for y, z in _resample_round(circ, c)]
        wires = [cq.Wire.makePolygon([cq.Vector(*q) for q in pts], close=True) for pts in (bb, a, far)]
        return cq.Solid.makeLoft(wires, ruled=True)

    air = taper(face, r0, dd - 0.6)                  # opens through the recess floor (d .. d + t deep)
    wall = taper(face.buffer(t * 1.4), r0 + t * 1.4, dd + t).intersect(solid(p, dd)).cut(air)
    return wall, air


def _resample_round(poly, c, n: int = 64):
    return _ray_resample(poly, c, n)


def lamp(p: Params) -> tuple[cq.Shape, cq.Shape]:
    """Round lamp under the face (traced: bezel ring and lamp Ø). ⚠️ No lamp part is chosen yet: an opening and a
    bezel. Returns (bezel to add, hole to cut)."""
    d = trace()["lamp"]
    b = body(p)
    s = p.stack
    z, rd, hd = d["z"], d["ring_d"], d["d"]
    if s.pod_lamp == "none":
        return None, None
    if s.pod_lamp == "fit":   # scale into the gap between the chin and the face recess's wall, same proportions
        z0 = b.front_edge(0.0) + 2.5                                       # skin left under the bezel
        z1 = min(zz for _, zz in trace()["face"]) - s.wrap_t - 1.5        # below the face recess's wall
        if z1 - z0 < rd:
            k = (z1 - z0) / rd
            z, rd, hd = (z0 + z1) / 2, rd * k, hd * k
    x = b.surface_x(0.0, z)
    ring = cyl(rd, 2.0, (x - 1.0, 0.0, z), (1, 0, 0))
    hole = cyl(hd, 12.0, (x - 8.0, 0.0, z), (1, 0, 0))
    return ring, hole


def rear_openings(p: Params) -> list[cq.Shape]:
    """Openings in the rear skirt in front of the rear-panel parts that need reaching (Stack.pod_rear_holes, along the
    cap normal), and a slot for the SMA antenna: the antenna's shadow straight down, so the hood lifts off over it."""
    from .chassis import rear_panel_point
    from .geom import plane_hole

    s, c, e = p.stack, p.chassis, p.electronics
    out = []
    for (y, _, _), dh in zip(c.rear_holes, s.pod_rear_holes):
        if dh > 0:
            pt, n, uu, vv = rear_panel_point(p, y)
            out.append(plane_hole(dh, pt, uu, vv, depth=40.0))
    pt, _, _, _ = rear_panel_point(p, e.antenna_y)
    a = math.radians(e.antenna_tilt)
    n = (-math.sin(a), math.cos(a))
    m = (n[1], -n[0])
    r = e.antenna_base_d / 2 + s.pod_antenna_clear
    L = e.antenna_base_h + e.antenna_len + e.antenna_d
    p0 = (pt.x - 5 * n[0], pt.z - 5 * n[1])
    p1 = (pt.x + L * n[0], pt.z + L * n[1])
    band = [(q[0] + sg * r * m[0], q[1] + sg * r * m[1]) for q in (p0, p1) for sg in (1, -1)]
    from shapely.geometry import MultiPoint

    hull = MultiPoint(band + [(x, z - 80.0) for x, z in band]).convex_hull
    out.append(_xz_prism(_poly_pts(hull), e.antenna_y - r, e.antenna_y + r))
    return out


def hood(p: Params) -> cq.Shape:
    """Skin (recesses folded in) + seal wall, shelf and fixings + face pocket + lamp bezel; then every opening and the
    traced bottom edge."""
    from . import stack

    sk, outer = skin(p)
    adds, cuts = stack._seal_fixings(p)
    wall, air = face_pocket(p)
    ring, lamp_hole = lamp(p)
    h = union_all([x for x in (sk, shelf(p), *adds, wall, ring) if x is not None])
    for k in [c for c in (*cuts, air, lamp_hole, *rear_openings(p), bottom_cut(p)) if c is not None]:
        h = h.cut(k)
    return h


def turret(p: Params) -> cq.Shape:
    """Collar round the D500's fixed body: the traced turret (a straight collar with a fillet into the top), widened
    so its bore clears the real D500 (the concept's head is drawn 1.24 × smaller against the body). Its top stops at
    pod_turret[2] so the scan window stays clear."""
    from . import lidar, stack

    s = p.stack
    di0, di1, ztop = s.pod_turret
    z0 = stack.deck_top(p)
    t = s.wrap_t
    cx, cy = lidar.pose(p)[:2]
    tr = [(z, r) for z, r in trace()["turret_r"] if r is not None]
    zs = np.array([z for z, _ in tr])
    rs = np.array([r for _, r in tr])
    straight = np.median(rs[(zs > z0 + 6) & (zs < ztop - 4)])
    k = (di1 / 2 + t) / straight    # scale so the straight part's outer = the bore + skin
    prof = []
    for z in np.arange(z0, ztop + 0.01, 0.5):
        ri = di0 / 2 + (di1 - di0) / 2 * (z - z0) / (ztop - z0)
        ro = max(ri + t, min(k * float(np.interp(z + 0.5, zs, rs)), ri + t + 8.0))
        prof.append((z, ri, ro))
    pts = [(ro, z) for z, _, ro in prof] + [(ri, z) for z, ri, _ in reversed(prof)]
    pts[0] = (pts[0][0], z0 - 0.01)
    pts[-1] = (pts[-1][0], z0 - 0.01)
    wire = cq.Wire.makePolygon([cq.Vector(x, 0, z) for x, z in pts], close=True)
    sol = cq.Solid.revolve(cq.Face.makeFromWires(wire), 360, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
    return sol.translate((cx, cy, 0))
