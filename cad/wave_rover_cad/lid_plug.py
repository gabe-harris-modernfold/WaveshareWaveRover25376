"""Plug for the sealed hood lid's LiDAR opening, carrying the OLED display-up (`LidPlug`, params.py).

The opening is the centre LiDAR mount's hole (stack.mount_clearance): the pad outline grown by Stack.mount_clearance,
through the 1.2 lid, across the seam (x -30.4..30.4: two hooks catch under each piece's lid, and the lip spans the
seam). With no LiDAR fitted the plug fills it:

    body   the pad outline (0.4 inside the hole), lid underside to lid top: flush with the lid
    lip    the hole grown by lip[0], on the lid's top, lip[1] thick: the plug cannot fall in
    hooks  arms down from the body's edge, a barb at each catching under the lid: it cannot lift out. Squeeze them in from
           inside the hood to take it out
    OLED   board centre at oled_xy, display up, long side across the rover; two M2.5 standoffs from the plug's underside
           to the display face (oled_gap), a window flared at sensors.oled_view round the active area

Frame of the OLED: hood_sensors.Frame with u = -y (the board's +x to the rover's right), v = +x (its +y forward), so
n = +z. Everything is in base_footprint, millimetres.
"""

from __future__ import annotations

import cadquery as cq

from .geom import prism_xy, union_all
from .params import Params


def _stack():
    from . import stack
    return stack


def outlines(p: Params):
    """(hole in the lid, plug body) as shapely polygons."""
    from shapely.geometry import Polygon
    st = _stack()
    body = Polygon(st.pad_outline(p))
    return body.buffer(p.stack.mount_clearance, join_style=1), body


def z_levels(p: Params) -> tuple[float, float, float]:
    """Lid underside, lid top, plug top."""
    st = _stack()
    return st.lid_underside(p), st.deck_top(p), st.deck_top(p) + p.lid_plug.lip[1]


def oled_frame(p: Params):
    from .hood_sensors import Frame
    lp = p.lid_plug
    zl = z_levels(p)[0]
    x, y = lp.oled_xy
    return Frame((x, y, zl - lp.oled_gap), (0, -1, 0), (1, 0, 0))


def hook_points(p: Params) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """(point, outward normal) at the middle of every straight edge of the plug body at least hook_min_edge long."""
    import math
    body = outlines(p)[1]
    ring = body.simplify(0.3).exterior
    pts = list(ring.coords)
    ccw = ring.is_ccw
    out = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0)
        if L >= p.lid_plug.hook_min_edge:
            tx, ty = (x1 - x0) / L, (y1 - y0) / L
            n = (ty, -tx) if ccw else (-ty, tx)              # outward: right of the direction of travel when CCW
            out.append((((x0 + x1) / 2, (y0 + y1) / 2), n))
    return out


def hook(p: Params, where) -> cq.Shape:
    lp = p.lid_plug
    w, t, length, e = lp.hook
    zl = z_levels(p)[0]
    (x, y), (nx, ny) = where
    tx, ty = -ny, nx                                     # along the edge

    def at_(s: float, d: float) -> tuple[float, float]:   # s along the edge, d outward
        return x + tx * s + nx * d, y + ty * s + ny * d

    arm = prism_xy([at_(-w / 2, -t), at_(w / 2, -t), at_(w / 2, 0.0), at_(-w / 2, 0.0)], zl - length, zl + 0.3)
    zt = zl - lp.barb_gap                                # the barb's flat top, under the lid; a 2:1 lead-in under it
    prof = [(0.0, zt), (e, zt), (e, zt - 0.5), (0.0, zt - 0.5 - 2 * e)]
    wire = cq.Wire.makePolygon([cq.Vector(*at_(-w / 2, d), z) for d, z in prof], close=True)
    sx, sy = at_(w / 2, 0.0)
    ox, oy = at_(-w / 2, 0.0)
    barb = cq.Solid.extrudeLinear(cq.Face.makeFromWires(wire), cq.Vector(sx - ox, sy - oy, 0))
    return union_all([arm, barb])


def plug(p: Params) -> cq.Shape:
    from . import oled
    from .hood_sensors import WIN_R
    lp, s = p.lid_plug, p.sensors
    hole, body = outlines(p)
    zl, zd, zt = z_levels(p)
    lip = prism_xy(list(hole.buffer(lp.lip[0], join_style=1).exterior.coords)[:-1], zd, zt)
    if s.eyes:   # the opening's front edge reaches the eye bump's back face, rising at eye_taper from x 26.6: the lip
        #          stops short of it (inside the opening the bump is already cut away, so this trims the lip only)
        from .hood_sensors import _eye_outer
        lip = lip.cut(_eye_outer(p).translate(cq.Vector(-lp.bump_clr, 0, 0)))
    solid = union_all([prism_xy(list(body.exterior.coords)[:-1], zl, zd + 0.01), lip,
                       *[hook(p, h) for h in hook_points(p)]])
    f, b = oled_frame(p), p.oled
    plate = zt - zl
    posts = [f.cyl(s.oled_boss[0], a, bb, 0, lp.oled_gap + 0.6) for a, bb in oled.hole_centres(b)]
    solid = union_all([solid, *posts])
    (ax, ay), (aw, ah) = oled.active_centre(b), b.active
    m = s.win_margin
    solid = solid.cut(f.flare(aw + 2 * m, ah + 2 * m, WIN_R, ax, ay, b.tape_t + b.glass[2], lp.oled_gap + plate + 1.0,
                              s.oled_view))
    for a, bb in oled.hole_centres(b):   # M2.5 × 6 from the component side: 4.4 of thread, 0.3 past the tip
        solid = solid.cut(f.cyl(s.oled_boss[1], a, bb, -0.1, 6.0 - b.pcb_t + 0.3))
    return solid


def board(p: Params) -> dict[str, tuple[cq.Shape, tuple]]:
    """The OLED on the plug, for the fit check."""
    from . import oled
    f = oled_frame(p)
    return {f"plug_oled_{n}": (f.place(shape), rgba) for n, (shape, rgba) in oled.board_parts(p).items()}
