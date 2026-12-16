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
_WINDOWS = [(-76.68, -64.06, -13.45, 13.45), (17.94, 30.66, -15.36, 17.36)]  # u0, u1, v0, v1; the first runs into the flange notch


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
    flange = box(-78.68 + t / 2, 0, t - pl.ep_flange_drop / 2, t, pl.ep_flange_width, pl.ep_flange_drop)
    # Front window carried on through the bend: a notch in the top of the flange, as wide as the window (EPDXF top view)
    flange = flange.cut(box(-78.68 + t / 2, 0, t - pl.ep_notch_depth / 2 + 1, t + 2, pl.ep_notch_width, pl.ep_notch_depth + 2))
    return union_all([plate, flange])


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
