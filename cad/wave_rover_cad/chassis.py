"""Sheet-metal chassis: upper shell (deck + end caps + nose legs), side skirts, side walls, tub web, bottom plate.

Sheet-metal rule used throughout (it is what the vendor model does): sharp inside corner, outside bend radius t.
Edges on sloped panels are cut square to the panel (plane_prism), not vertically.
"""

from __future__ import annotations

import math

import cadquery as cq
from shapely.geometry import Polygon

from . import outlines
from .geom import SQ2, box, convex, countersink, cyl, halfspace, mirror_x, mirror_y, plane_hole, plane_prism, prism_xy, prism_xz
from .params import Params


def _off(plane, t):
    """Move a (point, outward normal) plane inward by t."""
    p, n = plane
    v = cq.Vector(*n).normalized()
    return ((p[0] - t * v.x, p[1] - t * v.y, p[2] - t * v.z), n)


def _sym(pts):
    """Close a half outline given for u >= 0 (listed from the bottom up) by mirroring it to u < 0."""
    return list(pts) + [(-u, v) for u, v in reversed(pts)]


# ------------------------------------------------------------------ datums
def slope_frame(p: Params, sx: int, s: float = 0.0):
    """Mid-plane frame of an end-cap slope (sx = +1 front, -1 rear) at distance s down the slope from the deck bend.

    Returns (origin, u, v, n): u = +y, v = up the slope toward the deck, n = outward normal.
    """
    c = p.chassis
    xb = c.deck_length / 2 - c.t / 2 * (SQ2 - 1)          # deck and slope mid-planes meet here
    zb = c.deck_height - c.t / 2
    o = cq.Vector(sx * (xb + s / SQ2), 0, zb - s / SQ2)
    return o, cq.Vector(0, 1, 0), cq.Vector(-sx, 0, 1) / SQ2, cq.Vector(sx, 0, 1) / SQ2


def leg_frame(p: Params, sx: int, s: float = 0.0):
    """Mid-plane frame of a nose leg at distance s back from the nose bend: (origin, u = +y, v = toward the nose, n)."""
    c = p.chassis
    xa, za = p.nose_apex
    # leg mid-plane: z = |x| - (xa - za) + t/√2 ; slope mid-plane: z = (zb + xb) - |x|
    o0, _, _, _ = slope_frame(p, sx)
    k_slope = o0.z + abs(o0.x)
    k_leg = (xa - za) - c.t / SQ2
    xm = (k_slope + k_leg) / 2                              # mid-planes meet at the nose bend
    zm = k_slope - xm
    o = cq.Vector(sx * (xm - s / SQ2), 0, zm - s / SQ2)
    return o, cq.Vector(0, 1, 0), cq.Vector(sx, 0, 1) / SQ2, cq.Vector(sx, 0, -1) / SQ2


def rear_panel_point(p: Params, y: float):
    """Outer-surface point on the rear panel line at y, and the frame (n, u, v) of the slope there."""
    c = p.chassis
    o, u, v, n = slope_frame(p, -1, c.rear_panel_s)
    return o + cq.Vector(0, y, 0) + n * (c.t / 2), n, u, v


# ------------------------------------------------------------------ parts
def upper_shell(p: Params) -> cq.Shape:
    c = p.chassis
    t, dt = c.t, c.deck_height
    hx, hy = c.deck_length / 2, c.deck_width / 2
    xa, za = p.nose_apex

    top = ((0, 0, dt), (0, 0, 1))
    slopes = [((s * hx, 0, dt), (s, 0, 1)) for s in (1, -1)]
    legs = [((s * xa, 0, za), (s, 0, -1)) for s in (1, -1)]
    sides = [((0, s * hy, 0), (0, s, 0)) for s in (1, -1)]
    floor = ((0, 0, za - 30), (0, 0, -1))
    outer = convex([top, *slopes, *legs, *sides, floor])
    # outside radius t on the nose bends (inside corner stays sharp)
    nose_edges = [e for e in outer.Edges()
                  if abs(abs(e.Center().x) - xa) < 1e-3 and abs(e.Center().z - za) < 1e-3]
    outer = outer.fillet(t, nose_edges)
    inner = convex([_off(top, t), *(_off(s, t) for s in slopes), *(_off(lg, t) for lg in legs),
                    *(((0, s * (hy + 50), 0), (0, s, 0)) for s in (1, -1)), ((0, 0, za - 80), (0, 0, -1))])
    shell = outer.cut(inner)

    cuts: list[cq.Shape] = []
    # end-cap outline and nose legs, cut square to each panel
    cap_keep = _sym([(hy + 5, 4.0), *c.cap_outline, (c.cap_outline[-1][0], 40.0)])
    leg_keep = _sym([(c.leg_width / 2, -3.0), (c.leg_width / 2, c.leg_length - c.leg_chamfer),
                     (c.leg_width / 2 - c.leg_chamfer, c.leg_length)])
    for sx in (1, -1):
        o, u, v, _ = slope_frame(p, sx)
        # cap frame uses v up the slope; outline is given as distance *down* the slope, so draw in (u, -s)
        region = plane_prism([(-100, -4.0), (100, -4.0), (100, -34.0), (-100, -34.0)], o, u, v, -1.5, 1.5)
        keep = plane_prism([(a, -b) for a, b in cap_keep], o, u, v, -6, 6)
        cuts.append(region.cut(keep))
        o, u, v, _ = leg_frame(p, sx)
        region = plane_prism([(-100, 1.0), (100, 1.0), (100, -80.0), (-100, -80.0)], o, u, v, -1.5, 1.5)
        keep = plane_prism([(a, -b) for a, b in leg_keep], o, u, v, -6, 6)
        cuts.append(region.cut(keep))
        for y, s, d in c.leg_holes:
            cuts.append(plane_hole(d, o + cq.Vector(0, y, 0) - v * s, u, v))

    # deck edge relief beside the skirts, and the bend-relief notches
    x0, x1, yr = c.deck_relief
    for sy in (1, -1):
        relief = prism_xy([(-x1, hy + 1), (-x1, hy), (-x0, yr), (x0, yr), (x1, hy), (x1, hy + 1)], dt - t - 1, dt + 1)
        cuts.append(relief if sy > 0 else mirror_y(relief))
    cuts += relief_notches(p)

    # deck holes and the opening for the top window
    for x, y, d in c.deck_holes:
        cuts.append(cyl(d, t + 2, (x, y, dt - t - 1), (0, 0, 1)))
    cuts.append(prism_xy(list(outlines.DECK_WINDOW), dt - t - 1, dt + 1))
    # rear panel holes, square to the slope
    for y, d, flat in c.rear_holes:
        pt, n, u, v = rear_panel_point(p, y)
        cuts.append(plane_hole(d, pt - n * (t / 2), u, v, flat))

    for k in cuts:
        shell = shell.cut(k)
    return shell.clean()


def relief_notches(p: Params) -> list[cq.Shape]:
    c = p.chassis
    xn, yn, dn = c.deck_relief_notch
    return [cyl(dn, 12, (sx * xn, sy * yn, c.deck_height - 10), (0, 0, 1)) for sx in (1, -1) for sy in (1, -1)]


def side_skirt(p: Params, side: int = 1) -> cq.Shape:
    """Left skirt (side=+1) built from its y-z profile, then mirrored for the right."""
    c = p.chassis
    t, dt = c.t, c.deck_height
    du = dt - t
    r = t
    ay, az = c.skirt_bend_y, du                          # inside corner, deck -> upper leg
    fy = c.skirt_fold_y
    fz = az - (fy - ay)                                  # inside corner of the fold
    q = r / SQ2
    # lower leg, outside line: from the fold arc end (fy+q, fz-q) going (-1,-1)
    ex = c.skirt_end_y
    ez = fz - q - (fy + q - ex)
    prof = (cq.Workplane("YZ", origin=(-40, 0, 0))
            .moveTo(ay, az).lineTo(ay, az + r)
            .threePointArc((ay + r * math.sin(math.radians(22.5)), az + r * math.cos(math.radians(22.5))), (ay + q, az + q))
            .lineTo(fy + q, fz + q)
            .threePointArc((fy + r, fz), (fy + q, fz - q))
            .lineTo(ex, ez)
            .lineTo(ex - q, ez + q)                              # free edge, square to the leg (length t)
            .lineTo(fy, fz)
            .close())
    s = prof.extrude(80).val()
    # ends: square to each leg; the fold's horizontal bisector splits the two
    for (a, b, cc, d), keep_up in ((c.skirt_end_upper, True), (c.skirt_end_lower, False)):
        n = cq.Vector(a, b, cc)
        pt = n * (d / n.Length ** 2) + cq.Vector(0, 0, dt)  # a point on a·x + b·y + c·(z - dt) = d
        cut = halfspace((pt.x, pt.y, pt.z), (n.x, n.y, n.z))
        cut = cut.intersect(halfspace((0, 0, fz), (0, 0, 1 if keep_up else -1)))
        s = s.cut(cut).cut(mirror_x(cut))
    for k in relief_notches(p):
        s = s.cut(k)
    s = s.clean()
    return s if side > 0 else mirror_y(s)


def side_wall(p: Params, side: int = 1) -> cq.Shape:
    c, w = p.chassis, p.wheels
    pt, du, t = p.plate_top, p.deck_underside, c.t
    xw = w.wheelbase / 2
    a0, a1, dep = c.wall_tab
    # lower edge, x >= 0, as (x, height above plate top), then up the nose and along the end-cap inside face
    k_in = c.deck_height + c.deck_length / 2 - t * SQ2    # end-cap inside face: z = k_in - |x|
    lower = [(0.0, c.wall_gap), (xw - a1, c.wall_gap), (xw - a1, -dep), (xw - a0, -dep),
             (xw - a0, c.wall_motor_window_h), (xw + a0, c.wall_motor_window_h), (xw + a0, -dep),
             (xw + a1, -dep), (xw + a1, c.wall_gap), *c.wall_chin]
    front = [(x, pt + h) for x, h in lower]
    xn = c.wall_chin[-1][0]
    front += [(xn, k_in - xn), (k_in - du, du)]
    outline = [(-x, z) for x, z in reversed(front)] + front
    outline = [q for i, q in enumerate(outline) if i == 0 or q != outline[i - 1]]
    y1 = c.tub_width / 2
    wall = prism_xz(outline, y1 - t, y1)

    cuts: list[cq.Shape] = []
    wx0, wx1, wz, wr = c.wall_window
    win = cq.Sketch().push([((wx0 + wx1) / 2, (pt + wz + du + 10) / 2)]).rect(wx1 - wx0, du + 10 - pt - wz).reset().vertices("<Y").fillet(wr)
    cuts.append(cq.Workplane("XZ", origin=(0, y1 + 1, 0)).placeSketch(win).extrude(t + 2).val())
    nw, ww = c.wall_slot_w
    zc = pt + c.wall_slot_z
    for xc, length, wide in c.wall_slots:
        k = (ww - nw) / 2                                  # 45° step height = step length
        a, b = length / 2 - nw / 2, wide / 2
        pts = [(-a, -nw / 2), (-b - k, -nw / 2), (-b, -ww / 2), (b, -ww / 2), (b + k, -nw / 2), (a, -nw / 2),
               (a, nw / 2), (b + k, nw / 2), (b, ww / 2), (-b, ww / 2), (-b - k, nw / 2), (-a, nw / 2)]
        body = cq.Workplane("XZ", origin=(0, y1 + 1, 0)).center(xc, zc).polyline(pts).close().extrude(t + 2).val()
        ends = [cq.Workplane("XZ", origin=(0, y1 + 1, 0)).center(xc + sgn * a, zc).circle(nw / 2).extrude(t + 2).val()
                for sgn in (1, -1)]
        cuts += [body, *ends]
    nose = [(x, pt + h) for x, h in c.wall_nose_slot]
    for sx in (1, -1):
        pts = [(sx * x, z) for x, z in nose]
        sk = cq.Sketch().polygon(pts + [pts[0]]).vertices().fillet(c.wall_nose_slot_r)
        cuts.append(cq.Workplane("XZ", origin=(0, y1 + 1, 0)).placeSketch(sk).extrude(t + 2).val())
    xr, wr_, depth = c.wall_relief
    zr = du - depth
    for sx in (1, -1):
        cuts.append(cyl(wr_, t + 2, (sx * xr, y1 + 1, zr + wr_ / 2), (0, -1, 0)))
        cuts.append(box(sx * xr, y1 - t / 2, (zr + wr_ / 2 + du + 1) / 2, wr_, t + 2, du + 1 - zr - wr_ / 2))
    # outside radius t on the bend into the web (inside corner at y1 - t, du - t)
    corner = box(0, y1 - t / 2 + 0.5, du - t / 2 + 0.5, 400, t + 1, t + 1).cut(
        cyl(2 * t, 400, (-200, y1 - t, du - t), (1, 0, 0)))
    cuts.append(corner)
    for k in cuts:
        wall = wall.cut(k)
    wall = wall.clean()
    return wall if side > 0 else mirror_y(wall)


def top_window(p: Params) -> cq.Shape:
    """Tinted acrylic window, flush with the deck top, in the deck opening: countersunk screw holes (driver-board
    pattern and the extra pair) and the slot the 40-pin header comes up through."""
    c = p.chassis
    dt, wt = c.deck_height, c.window_t
    outline = Polygon(outlines.DECK_WINDOW).buffer(-c.window_clearance, join_style=2)
    win = prism_xy(list(outline.exterior.coords)[:-1], dt - wt, dt)
    for x, y, d, dk in c.deck_csk_holes:
        win = win.cut(countersink(x, y, dt, d, dk, wt))
    hx, hy, hl, hw = c.header_slot
    win = win.cut(box(hx, hy, dt - wt / 2, hl, hw, wt + 2))
    return win.clean()


def tub_web(p: Params) -> cq.Shape:
    """Top web of the tub: joins the side walls under the deck (inside the walls' bend), screwed to the deck."""
    c = p.chassis
    du, t = p.deck_underside, c.t
    yi = c.tub_width / 2 - t
    clip = box(0, 0, du - t / 2, 400, 2 * yi, t)
    pieces = [prism_xy(list(o), du - t, du).intersect(clip) for o in (outlines.WEB_FRONT, outlines.WEB_REAR)]
    web = pieces[0].fuse(pieces[1])
    for x, y, d in c.web_holes:
        web = web.cut(cyl(d, t + 2, (x, y, du - t - 1), (0, 0, 1)))
    return web.clean()


def bottom_plate(p: Params) -> cq.Shape:
    c, w = p.chassis, p.wheels
    t, pt = c.t, p.plate_top
    hf = p.bottom_flat_half
    xw = w.wheelbase / 2
    dl = 40.0
    tan = t * math.tan(math.radians(22.5))
    inner = [(-hf - dl, pt + dl), (-hf, pt), (hf, pt), (hf + dl, pt + dl)]
    outer = [(hf + dl + t / SQ2, pt + dl - t / SQ2), (hf + tan, pt - t), (-hf - tan, pt - t), (-hf - dl - t / SQ2, pt + dl - t / SQ2)]
    plate = prism_xz(inner + outer, -50, 50)
    # plan (vertical cut is square to the flat and to the flange sides); ears follow the wheelbase
    # (ears stop short of the flange bend, which is only as wide as the flange)
    def ear(x: float) -> float:
        if not 30 < abs(x) < 63:
            return x
        return math.copysign(min(abs(x) + xw - 48.5, hf - 0.5), x)

    plan = [(ear(x), y) for x, y in outlines.BOTTOM_PLATE]
    plan = [q for i, q in enumerate(plan) if i == 0 or q != plan[i - 1]]
    plate = plate.intersect(prism_xy(plan, pt - 50, pt + 60))
    # flange free edge, tabs and screw slots, square to each flange
    (fy0, fs0), (fy1, fs1) = c.flange_outline
    ty, tb, tt, th = c.flange_tab
    half = [(fy0 + 5, 10.0), (fy0, fs0), (fy1, fs1), (ty + tb, fs1), (ty + tt, fs1 + th), (ty - tt, fs1 + th), (ty - tb, fs1)]
    keep = half + [(-u, v) for u, v in reversed(half)]
    for sx in (1, -1):
        o = cq.Vector(sx * hf, 0, pt) + cq.Vector(sx, 0, -1) / SQ2 * (t / 2)   # mid-plane, at the bend
        u, v = cq.Vector(0, 1, 0), cq.Vector(sx, 0, 1) / SQ2
        region = plane_prism([(-60, 10.0), (60, 10.0), (60, 60.0), (-60, 60.0)], o, u, v)
        plate = plate.cut(region.cut(plane_prism(keep, o, u, v, -6, 6)))
        for y, s, ln, wd in c.flange_slots:
            slot = cq.Workplane(cq.Plane(origin=o - (u.cross(v)) * 5, xDir=u, normal=u.cross(v))).center(y, s) \
                .slot2D(ln, wd, angle=90).extrude(10).val()
            plate = plate.cut(slot)
    # motor holes and wall-tab slots
    sl, sw, sy_ = c.plate_slot
    for sx in (1, -1):
        for sy in (1, -1):
            plate = plate.cut(box(sx * xw, sy * sy_, pt - t / 2, sl, sw, t + 2))
            for dx, y, d in c.plate_holes:
                plate = plate.cut(cyl(d, t + 2, (sx * (xw + dx), sy * y, pt - t - 1), (0, 0, 1)))
    return plate.clean()
