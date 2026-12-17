"""WAVE ROVER expansion plate (EP), from geometry/mounting-plate/WAVE_ROVER-EP_mounting_plate.dxf.

Plate-local coordinates (u, v) are the DXF's, centred on the 58 × 86 ear-hole pattern: u runs along the
robot (the bent flange is at u = -78.68), v across it. In the robot the plate is turned 180° so the flange
faces forward: x = cx - u, y = -v, where cx is the centre of the deck's 86 × 58 pattern.
"""

from __future__ import annotations

import math

import cadquery as cq

from .geom import box, cyl, prism_xy, union_all
from .params import Params

_HALF = [  # outline, v >= 0 half, from the flange round to the far end (EPDXF)
    (-76.68, 21.10), (-75.18, 24.84), (-70.25, 29.76), (-69.19, 30.20), (-36.72, 30.20), (-32.50, 34.43),
    (-32.50, 46.50), (-25.50, 46.50), (-25.50, 34.43), (-21.28, 30.20), (21.28, 30.20), (25.50, 34.43),
    (25.50, 46.50), (32.50, 46.50), (32.50, 34.43), (36.10, 30.70), (36.10, 0.0),
]
_HOLES = [  # (u, v, d), mirrored in v where v != 0
    (29.0, 43.0, 2.6), (-29.0, 43.0, 2.6), (29.0, 24.5, 2.6),
    (-72.45, 18.06, 3.2), (24.30, 20.0, 3.2), (13.25, 17.0, 3.2),
    (-61.67, 23.40, 2.05), (-29.75, 0.0, 2.05), (-13.35, 0.0, 6.0),
]
_SLOTS = [(-19.465, 24.5, 17.85, 4.2), (0.285, 24.5, 17.85, 4.2)]           # (u, v, length, width), mirrored
_ARC_CENTRE, _ARC_R, _ARC_W = (-13.35, 0.0), 14.75, 4.5
_ARCS = [(60, 120), (240, 300), (-30, 30)]
_CROSS = (-51.75, 0.0, 11.0, 4.95, 3.2)                                      # centre, d, lobe offset, lobe d
_WINDOWS = [(-76.68, -64.06, -13.45, 13.45), (17.94, 30.66, -15.36, 17.36)]  # u0, u1, v0, v1; the first runs on into the flange

# Front flange, seen from the front: (v, d) with d measured down from the plate top, v >= 0 half (mirrored).
# EPFV = Waveshare's front view of the flange (geometry/mounting-plate/EP_flange_front_view.png): a picture with no
# scale, read at 24.5 px/mm across (fits the 26.9 notch, 14.8 neck and 18 window that EPDXF's top view gives) and
# 23.4 px/mm down (fits the 21.6 drop); everything from it is ⚠️. EPDXF's side view splits the flange's edge where the
# outline turns: 8.25/9.31 (shoulder), 17.41/18.47 (bottom chamfer), 21.19 (chamfer into the bottom edge).
_FLANGE = [(21.10, -3.0), (21.10, 1.0), (16.0, 8.6), (16.0, 17.9), (12.3, 21.6)]   # top (EPDXF), shoulder from the plate, 45° chamfer (EPFV)
_FLANGE_OPEN = [   # one opening from the top: notch, lugs with a hook slot, neck, window
    (13.45, -5.0), (13.45, 2.8),   # notch: window width (EPDXF), ⚠️ depth EPFV (at least the bend's run-out: the top view sees the lugs' flat top edges)
    (11.58, 2.8), (11.58, 4.7),    # hook slot, open at the top: 2.16 wide (EPDXF lines at ±9.42/±11.58), end depth ⚠️ EPFV
    (9.42, 4.7), (9.42, 2.8),
    (7.39, 2.8), (7.39, 6.8),      # neck (EPDXF lines at ±7.39), ⚠️ EPFV depth
    (9.008, 8.6), (9.008, 13.7),   # window side (EPDXF split at ±9.008), diagonal in and out ⚠️ EPFV
    (6.6, 17.6), (5.9, 18.3), (0.0, 18.3),      # window bottom (EPDXF split at ±5.891), ⚠️ EPFV depth
]
_FLANGE_HOOK_END = (10.5, 4.7, 2.32)   # round end of each hook slot: v, d, Ø (EPDXF lines at ±9.34/±11.66)
_FLANGE_HOLES = (10.63, 18.0, 2.75)    # 2 holes: v (EPDXF split at ±12.004 = outer edge), ⚠️ d (EPFV), Ø2.75 (EPFV)
_FLANGE_ROUND = (1.5, 0.9)             # ⚠️ EPFV corner radii: outline, opening


def _outline() -> list[tuple[float, float]]:
    upper = _HALF
    lower = [(u, -v) for u, v in reversed(_HALF) if v != 0]
    return upper + lower


def plate_local(p: Params) -> cq.Shape:
    pl = p.payload
    t = pl.ep_t
    plate = prism_xy(_outline(), 0, t)
    cuts = []
    for u, v, d in _HOLES:
        for s in ((1, -1) if v else (1,)):
            cuts.append(cyl(d, t + 2, (u, s * v, -1), (0, 0, 1)))
    for u, v, length, w in _SLOTS:
        for s in (1, -1):
            cuts.append(cq.Workplane("XY", origin=(0, 0, -1)).center(u, s * v).slot2D(length, w).extrude(t + 2).val())
    cu, cv = _ARC_CENTRE
    ring = cyl(2 * _ARC_R + _ARC_W, t + 2, (cu, cv, -1), (0, 0, 1)).cut(cyl(2 * _ARC_R - _ARC_W, t + 4, (cu, cv, -2), (0, 0, 1)))
    for a0, a1 in _ARCS:
        r = 3 * _ARC_R
        wedge = prism_xy([(cu, cv)] + [(cu + r * math.cos(math.radians(a)), cv + r * math.sin(math.radians(a)))
                                       for a in (a0, (a0 + a1) / 2, a1)], -1, t + 1)
        cuts.append(ring.intersect(wedge))
        for a in (a0, a1):
            cuts.append(cyl(_ARC_W, t + 2, (cu + _ARC_R * math.cos(math.radians(a)), cv + _ARC_R * math.sin(math.radians(a)), -1), (0, 0, 1)))
    xu, xv, xd, lo, ld = _CROSS
    cuts.append(cyl(xd, t + 2, (xu, xv, -1), (0, 0, 1)))
    for su in (1, -1):
        for sv in (1, -1):
            cuts.append(cyl(ld, t + 2, (xu + su * lo, xv + sv * lo, -1), (0, 0, 1)))
    for u0, u1, v0, v1 in _WINDOWS:
        cuts.append(box((u0 + u1) / 2, (v0 + v1) / 2, t / 2, u1 - u0, v1 - v0, t + 2))
    for k in cuts:
        plate = plate.cut(k)
    return union_all([plate, _flange(p)])


def _flange(p: Params) -> cq.Shape:
    """Bent front flange: tapered outline, the front window's opening with two hook slots, two holes (EPFV, EPDXF)."""
    from shapely.geometry import Point, Polygon, box as sbox

    pl = p.payload
    t, drop, u0 = pl.ep_t, pl.ep_flange_drop, -78.68

    def mirrored(half):
        return half + [(-v, d) for v, d in reversed(half) if v]

    def rounded(poly, r):   # round every corner, convex and concave
        return poly.buffer(-r, join_style=1).buffer(r, join_style=1).buffer(r, join_style=1).buffer(-r, join_style=1)

    r_out, r_open = _FLANGE_ROUND
    body = rounded(Polygon(mirrored(_FLANGE + [(0.0, drop)])), r_out)
    hv, hd_, hdia = _FLANGE_HOOK_END
    opening = Polygon(mirrored(_FLANGE_OPEN)).union(Point(hv, hd_).buffer(hdia / 2)).union(Point(-hv, hd_).buffer(hdia / 2))
    face = body.difference(rounded(opening, r_open)).intersection(sbox(-50, 0, 50, drop))   # trim the run-on above the plate top
    face = face.simplify(0.005)
    pts = [(v, t - d) for v, d in list(face.exterior.coords)[:-1]]
    flange = cq.Workplane("YZ", origin=(u0, 0, 0)).polyline(pts).close().extrude(t).val()
    hx, hy, hdia = _FLANGE_HOLES
    for s in (1, -1):
        flange = flange.cut(cyl(hdia, t + 2, (u0 - 1, s * hx, t - hy), (1, 0, 0)))
    return flange


def pattern_centre_x(p: Params) -> float:
    xs = [x for x, _, d in p.chassis.deck_holes if abs(d - 2.05) < 1e-6]
    return (max(xs) + min(xs)) / 2


def plate_centre_x(p: Params) -> float:
    """x of the middle of the plate's flat body (u = -76.68 .. 36.1, turned 180° into the robot)."""
    return pattern_centre_x(p) - (_HALF[0][0] + _HALF[-1][0]) / 2


def plate_top(p: Params) -> float:
    return p.chassis.deck_height + p.payload.ep_standoff + p.payload.ep_t


def expansion_plate(p: Params) -> cq.Shape:
    z0 = p.chassis.deck_height + p.payload.ep_standoff
    return plate_local(p).rotate((0, 0, 0), (0, 0, 1), 180).translate((pattern_centre_x(p), 0, z0))


def ep_standoffs(p: Params) -> cq.Shape:
    cx, z0, h = pattern_centre_x(p), p.chassis.deck_height, p.payload.ep_standoff
    posts = []
    for su in (1, -1):
        for sv in (1, -1):
            posts.append(cq.Workplane("XY", origin=(cx + su * 29.0, sv * 43.0, z0)).polygon(6, 5.0 / math.cos(math.radians(30)))
                         .extrude(h).val())
    return union_all(posts)
