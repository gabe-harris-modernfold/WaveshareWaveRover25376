"""Printed payload stack on the expansion plate: DFR0969 carrier, M2.5 standoffs and the D500 LiDAR deck.

Layout (bottom to top, see params.Stack):
    deck            Pi Zero 2 W upside down on the 40-pin header
    expansion plate vendor aluminium, on its standoffs
    carrier         PETG frame bolted through the plate's existing Ø3.2 holes and slots, with printed posts and M3 inserts
                    for the DFR0969 (no drilling; replaces the holder's brass posts and acrylic base)
    DFR0969         2 × 18650
    LiDAR deck      PETG, the D500 on top over the rotation centre, sensor 0° forward. Four legs printed with it stand on
                    the plate's own standoff holes (u ±29, v ±43), outside the holder; an M2.5 screw down each leg's bore
                    clamps leg and plate to the plate's lower standoff. (`Stack.legs = "standoffs"`: brass M2.5 instead)

Everything is in base_footprint, millimetres.
"""

from __future__ import annotations

import math

import cadquery as cq

from . import battery_holder, expansion_plate, hood_sensors
from .geom import box, cyl, prism_xy, union_all
from .params import Params

CARRIER_C = (0.20, 0.55, 0.90, 1.0)    # PETG blue
DECK_C = (0.95, 0.55, 0.15, 1.0)       # PETG orange
STANDOFF_C = (0.78, 0.62, 0.25, 1.0)   # brass
PETG_DENSITY = 1.27
TPU_C = (0.15, 0.15, 0.17, 1.0)        # black TPU
MOUNT_C = (0.20, 0.55, 0.90, 1.0)      # PETG blue, like the carrier: the LiDAR mount
HOOD_REAR_C = (0.98, 0.70, 0.30, 1.0)  # PETG, lighter orange so the two hood pieces read apart
GASKET_C = (0.35, 0.35, 0.38, 1.0)     # foam
POD_C = (0.80, 0.70, 0.46, 1.0)        # PETG tan (the owner's concept render): pod front piece
POD_REAR_C = (0.76, 0.66, 0.43, 1.0)   # rear piece, a shade darker so the two read apart
POD_MOUNT_C = (0.84, 0.75, 0.52, 1.0)  # LiDAR mount with its turret
TPU_DENSITY = 1.21


# ------------------------------------------------------------------ datums
def plate_to_world(p: Params, u: float, v: float) -> tuple[float, float]:
    """Plate-local (DXF) coordinates -> base_footprint (the plate is turned 180°: x = cx - u, y = -v)."""
    return expansion_plate.pattern_centre_x(p) - u, -v


def standoff_xy(p: Params) -> list[tuple[float, float]]:
    """The plate's four standoff holes (also the deck's 86 × 58 Ø2.05 pattern)."""
    return [plate_to_world(p, su * 29.0, sv * 43.0) for su in (1, -1) for sv in (1, -1)]


def deck_z(p: Params) -> float:
    """Underside of the LiDAR deck."""
    return expansion_plate.plate_top(p) + p.stack.standoff


def deck_top(p: Params) -> float:
    return deck_z(p) + p.stack.deck_t


def carrier_active(p: Params) -> bool:
    return p.payload.dfr0969 and battery_holder.on_carrier(p)


# ------------------------------------------------------------------ parts
def _hull(circles: list[tuple[float, float, float]], n: int = 48) -> list[tuple[float, float]]:
    from shapely.geometry import MultiPoint

    pts = [(x + r * math.cos(2 * math.pi * k / n), y + r * math.sin(2 * math.pi * k / n)) for x, y, r in circles for k in range(n)]
    return list(MultiPoint(pts).convex_hull.exterior.coords)[:-1]


def standoffs(p: Params) -> cq.Shape:
    s = p.stack
    z0 = expansion_plate.plate_top(p)
    r = s.standoff_af / 2 / math.cos(math.radians(30))
    return union_all([cq.Workplane("XY", origin=(x, y, z0)).polygon(6, 2 * r).extrude(s.standoff).val() for x, y in standoff_xy(p)])


def legs(p: Params, flare: bool = True) -> list[cq.Shape]:
    """Printed legs: plate top -> deck underside, flared into the deck."""
    s = p.stack
    zf, z0 = expansion_plate.plate_top(p), deck_z(p)
    fh, fr = s.leg_flare
    out = []
    for x, y in standoff_xy(p):
        out.append(cyl(s.leg_d, z0 - zf + 0.1, (x, y, zf), (0, 0, 1)))
        if flare:
            out.append(cq.Solid.makeCone(s.leg_d / 2, s.leg_d / 2 + fr, fh + 0.1, cq.Vector(x, y, z0 - fh), cq.Vector(0, 0, 1)))
    return out


def wrap_active(p: Params) -> bool:
    return p.stack.wrap and (p.stack.legs == "printed" or p.stack.seal)


def sealed(p: Params) -> bool:
    """The wrap runs down to the roof on a gasket, screwed into the roof's corner holes (no legs)."""
    return wrap_active(p) and p.stack.seal


def roof_top(p: Params) -> float:
    return p.chassis.deck_height


def screws_below(p: Params) -> bool:
    """The roof screws go up from inside the shell into the bosses: no holes in the lid, no driver paths."""
    return sealed(p) and p.stack.screws_from == "below"


def rear_posts(p: Params) -> bool:
    """The rear piece is held by two lid screws into standoffs on the driver plate's rear ears, not by roof screws."""
    s = p.stack
    if not (sealed(p) and s.split) or s.rear_fix == "screws":
        return False
    return s.rear_fix == "posts" or (p.driver_plate.enabled and not screws_below(p))


def rear_slide(p: Params) -> bool:
    """The rear piece has no screws: it slides forward under the front piece's rim, which runs on past the seam."""
    s = p.stack
    return sealed(p) and s.split and s.style == "box" and s.rear_fix == "slide"


def rear_wall_back(p: Params) -> bool:
    """With the driver plate the rear wall stands back at rear_wall_x0: the plate, board and Pi reach past −66.5."""
    return sealed(p) and (rear_posts(p) or p.driver_plate.enabled)


def boss_height(p: Params, x: float, y: float) -> float:
    """Roof-screw boss height above the roof. Screwed from below with the driver plate on, the rear pair (under the
    plate, which runs x −67..26) stops boss_plate_clr short of the plate's underside."""
    s = p.stack
    bh = s.seal_boss[1]
    if screws_below(p) and p.driver_plate.enabled and x < 0:
        from . import driver_plate
        bh = min(bh, driver_plate.z_levels(p)["plate_bottom"] - s.boss_plate_clr - roof_top(p))
    return bh


def seal_screw_xy(p: Params) -> list[tuple[float, float]]:
    """The roof screws: all four, or with rear_posts or rear_slide only the two front ones."""
    return [(x, y) for x, y in p.stack.seal_screws if x > 0 or not (rear_posts(p) or rear_slide(p))]


def access_xy(p: Params) -> list[tuple[float, float]]:
    """Roof screws driven from above, which need a hole in the lid (and a clear driver path) over them."""
    return [] if screws_below(p) else seal_screw_xy(p)


def rear_post_xy(p: Params) -> list[tuple[float, float]]:
    from . import driver_plate
    return [(x, y) for x, y in driver_plate.standoff_xy(p) if x < 0]


def rear_post_z(p: Params) -> tuple[float, float]:
    """Bottom (the driver plate's top face) and top of the rear standoffs."""
    from . import driver_plate
    z0 = driver_plate.z_levels(p)["plate_top"]
    return z0, z0 + p.stack.rear_post_len


def rear_standoffs(p: Params) -> cq.Shape:
    s = p.stack
    z0, z1 = rear_post_z(p)
    r = s.rear_post_af / math.sqrt(3)
    return union_all([cq.Workplane("XY", origin=(x, y, z0)).polygon(6, 2 * r).extrude(z1 - z0).val()
                      for x, y in rear_post_xy(p)])


def _rrect(x0: float, x1: float, hw: float, r: float) -> list[tuple[float, float]]:
    return _hull([(x0 + r, -hw + r, r), (x0 + r, hw - r, r), (x1 - r, -hw + r, r), (x1 - r, hw - r, r)])


def wrap_outline(p: Params) -> list[tuple[float, float]]:
    """Outer outline of the wrap. Sealed: the rounded box on the roof. Otherwise the hull of the legs and of the carrier
    (or holder) outline plus gap and wall."""
    s = p.stack
    if sealed(p):
        x0, x1, hw, r = s.seal_box
        return _rrect(s.rear_wall_x0 if rear_wall_back(p) else x0, x1, hw, r)
    xa, xb = s.carrier_outer
    hw = s.carrier_half_w
    if not carrier_active(p):   # no carrier: wrap the holder board instead
        x, y, _, _ = battery_holder.pose(p)
        xa, xb, hw = x - p.holder.length / 2, x + p.holder.length / 2, p.holder.width / 2
    m = s.wrap_gap + s.wrap_t
    box_pts = [(xa - m, -hw - m, 0.01), (xa - m, hw + m, 0.01), (xb + m, -hw - m, 0.01), (xb + m, hw + m, 0.01)]
    return _hull([(x, y, s.leg_d / 2) for x, y in standoff_xy(p)] + box_pts)


def wall_bottom(p: Params) -> float:
    s = p.stack
    return roof_top(p) + s.gasket[1] if sealed(p) else expansion_plate.plate_top(p) + s.wrap_floor_gap


def lid_underside(p: Params) -> float:
    """Underside of the lid away from the LiDAR pad."""
    s = p.stack
    return deck_z(p) + (s.deck_t - s.lid_t if sealed(p) else 0.0)


def centre_mount(p: Params) -> bool:
    """The LiDAR has its own mount and the hood halves wrap round it (`Stack.lidar_mount` "centre")."""
    return sealed(p) and p.stack.lidar_mount == "centre"


def lidar_hole(p: Params) -> bool:
    """The centre mount's hole is cut through the lid (`Stack.lidar_hole`); closed, there is no mount and no plug."""
    return centre_mount(p) and p.stack.lidar_hole


def pad_outline(p: Params) -> list[tuple[float, float]]:
    """LiDAR pad: hull of the ears, the body corners and the cable slot beside the connector."""
    from . import lidar

    s, L = p.stack, p.lidar
    ears = [(*lidar.to_world(p, u, v), L.ear_r + s.deck_margin) for u, v in lidar.ear_holes(p)]
    corners = [(*lidar.to_world(p, su * (L.body / 2 - L.body_r), sv * (L.body / 2 - L.body_r)), L.body_r + 1.0)
               for su in (1, -1) for sv in (1, -1)]
    sl, sw = s.cable_slot
    ends = [(*lidar.to_world(p, L.body / 2 + 2 + sw / 2, k * (sl - sw) / 2), sw / 2 + 2.0) for k in (-1, 1)]
    if pod(p):   # round pad under the turret
        cx, cy = lidar.pose(p)[:2]
        return _hull(ears + corners + ends + [(cx, cy, s.pod_turret[0] / 2 + s.wrap_t + 1.0)], n=96)
    return _hull(ears + corners + (ends if centre_mount(p) else []))


def _mount_flange_outline(p: Params):
    """Plan of the drip flange under the lid: the pad grown by the clearance and flange width, kept behind the nose."""
    from shapely.geometry import Polygon
    from shapely.geometry import box as sbox

    s = p.stack
    fw = s.mount_flange[0]
    hole = Polygon(pad_outline(p)).buffer(s.mount_clearance, join_style=1)
    if pod(p):   # clipped to the skin in 3D instead (mount_clearance, lidar_mount)
        return hole, hole.buffer(fw, join_style=1)
    lim = sbox(-200, -200, s.nose[1] - 0.5, 200)   # behind where the nose slope meets the lid
    inner = Polygon(wrap_outline(p)).buffer(-s.wrap_t - 0.5, join_style=2)
    return hole, hole.buffer(fw, join_style=1).intersection(lim).intersection(inner)


def mount_clearance(p: Params) -> cq.Shape:
    """What the hood halves leave free for the mount: the hole through the lid and the flange pocket under it."""
    s = p.stack
    ft, gap = s.mount_flange[1:]
    hole, flange = _mount_flange_outline(p)
    zl = lid_underside(p)
    a = prism_xy(list(hole.exterior.coords)[:-1], zl - ft - 2 * gap - 1, deck_top(p) + 5)
    g = flange.buffer(gap, join_style=1)
    b = prism_xy(list(g.exterior.coords)[:-1], zl - ft - 2 * gap, zl)
    if pod(p):   # never into the skin
        b = b.intersect(pod_solid(p, s.wrap_t))
    return union_all([a, b])


def lidar_mount(p: Params) -> cq.Shape:
    """Centre LiDAR mount: the pad (deck_t, top flush with the lid, M2 inserts, cable slot) in the lid's hole, a drip
    flange under the lid, arms over the cells to four legs on the plate's standoff holes (M2.5 down each leg)."""
    from . import lidar

    s, L = p.stack, p.lidar
    z0, zt = deck_z(p), deck_top(p)
    ft, gap = s.mount_flange[1:]
    zl = lid_underside(p)
    _, flange = _mount_flange_outline(p)
    aw, at = s.mount_arm
    fl = prism_xy(list(flange.exterior.coords)[:-1], zl - gap - ft, zl - gap)
    if pod(p):
        fl = fl.intersect(pod_hollow(p, gap))
    body = [prism_xy(pad_outline(p), z0, zt), fl]
    frame = []
    for x, y in standoff_xy(p):
        L2 = math.hypot(x, y)
        arm = box(L2 / 2, 0, z0 - at / 2 + 0.5, L2, aw, at + 1).rotate((0, 0, 0), (0, 0, 1), math.degrees(math.atan2(y, x)))
        frame += [arm, cyl(aw, at + 1, (x, y, z0 - at), (0, 0, 1))]
    frame += legs(p, flare=False)
    if pod(p):   # the shoulder roll clips the legs' outer tops: stay 1 mm inside the skin
        frame = [union_all(frame).intersect(pod_hollow(p, 1.0).fuse(box(0, 0, z0 + 10, 40, 40, 20)))]
        body.append(turret(p))
    m = union_all(body + frame)
    zf = expansion_plate.plate_top(p)
    for x, y in standoff_xy(p):   # screwdriver bore from the arm top to the foot floor, M2.5 hole through the floor
        m = m.cut(cyl(s.leg_bore, z0 + 2 - zf - s.leg_floor, (x, y, zf + s.leg_floor), (0, 0, 1)))
        m = m.cut(cyl(s.screw_d, s.leg_floor + 2, (x, y, zf - 1), (0, 0, 1)))
    for u, v in lidar.ear_holes(p):
        x, y = lidar.to_world(p, u, v)
        m = m.cut(cyl(L.insert_d, L.insert_depth + 1, (x, y, zt - L.insert_depth), (0, 0, 1)))
    sl, sw = s.cable_slot
    cx, cy = lidar.to_world(p, L.body / 2 + 2 + sw / 2, 0.0)
    yaw = lidar.pose(p)[3]
    m = m.cut(cq.Workplane("XY", origin=(0, 0, z0 - at - 1)).center(cx, cy).slot2D(sl, sw, angle=yaw + 90).extrude(zt - z0 + at + 2).val())
    return m


def rim(p: Params, inset: float = 0.0, foot: bool = True) -> cq.Shape:
    """Flared rim round the hood's bottom, out to the roof's edges: a 45° skirt from the wall down to a drip lip just
    above the roof, so the whole top is covered. Prints with the hood lid-down (45°, no supports). `inset` moves the
    skirt in by that much normal to it (the rear piece's rim under the front piece's, rear_slide). `foot` adds the flat
    rim_foot on the bed under the outer edge, so the skirt has more than its own 1.7 mm to hold the bed with."""
    from shapely.geometry import Polygon

    s = p.stack
    ex, ey = (e - inset * math.sqrt(2) for e in s.rim_edge)
    wb, zr = wall_bottom(p), roof_top(p)
    t45 = s.rim_t * math.sqrt(2)
    h = max(ex, ey)   # tall enough to reach every wall

    def frustum(dz: float) -> cq.Shape:
        return (cq.Workplane("XY", origin=(0, 0, wb + dz)).rect(2 * ex, 2 * ey)
                .workplane(offset=h).rect(2 * max(ex - h, 0.1), 2 * max(ey - h, 0.1)).loft().val())

    skirt = frustum(0).cut(frustum(-t45))
    skirt = skirt.intersect(box(0, 0, wb + h / 2, 2 * ex + 2, 2 * ey + 2, h))
    lip_gap = max(s.rim_lip, wb - zr) if s.flat_bottom else s.rim_lip   # flat_bottom: the lip ends level with the gasket face
    lip = box(0, 0, (zr + lip_gap + wb + s.rim_t) / 2, 2 * ex, 2 * ey, wb + s.rim_t - zr - lip_gap)
    lip = lip.cut(box(0, 0, (zr + wb) / 2 + 2, 2 * ex - 2 * s.rim_t, 2 * ey - 2 * s.rim_t, wb - zr + 10))
    parts = [skirt, lip]
    fw, ft = s.rim_foot
    if foot and fw > 0 and ft > 0:
        z0 = zr + lip_gap
        ring = box(0, 0, z0 + ft / 2, 2 * ex, 2 * ey, ft).cut(box(0, 0, z0 + ft / 2, 2 * (ex - fw), 2 * (ey - fw), ft + 2))
        parts.append(ring)
    inside = Polygon(wrap_outline(p)).buffer(-0.01)
    return union_all(parts).cut(prism_xy(list(inside.exterior.coords)[:-1], zr - 5, deck_top(p) + 5))


def windows(p: Params) -> list[dict]:
    """Wall windows: name, wall axis ("x" front / "y" left), outer face, centre along the wall, z centre, width, height."""
    from shapely.geometry import Polygon

    s, h = p.stack, p.holder
    xmin, ymin, xmax, ymax = Polygon(wrap_outline(p)).bounds
    hx, hy, hz, _ = battery_holder.pose(p)
    post_h, acr_t = battery_holder.stack(p)
    pcb_bot = hz + acr_t + post_h
    pcb_top = pcb_bot + h.pcb_t
    w, below, above = s.wrap_front
    zc = pcb_top + (above - below) / 2
    if sealed(p):   # on the sloped nose, normal to it, keeping the same vertical coverage
        th = nose_angle(p)
        out = [{"name": "front", "axis": "n", "px": nose_x(p, zc), "pz": zc, "tilt": th, "c": hy, "z": zc, "w": w,
                "h": (below + above) / math.cos(th), "face": xmax}]
    else:
        out = [{"name": "front", "axis": "x", "face": xmax, "c": hy, "z": zc, "w": w, "h": below + above}]
    back, ahead, below, above = s.wrap_charge
    xu, _ = battery_holder._c(p, h.usbc_u, 0)
    xm, _ = battery_holder._c(p, h.micro_u, 0)
    x0, x1 = hx + min(xu, xm) - back, hx + max(xu, xm) + ahead
    z0, z1 = pcb_bot - below, pcb_top + above
    out.append({"name": "charge", "axis": "y", "face": ymax, "c": (x0 + x1) / 2, "z": (z0 + z1) / 2, "w": x1 - x0, "h": z1 - z0})
    return [w for w in out if w["name"] in s.wrap_windows]


def _window_box(win: dict, depth: float, grow: float = 0.0, offset: float = 0.0) -> cq.Shape:
    """Box over a window: `depth` inward from the outer face + `offset`, the window grown by `grow` a side."""
    w, hh = win["w"] + 2 * grow, win["h"] + 2 * grow
    if win["axis"] == "n":   # on the slope: build along +x, tilt the normal up by `tilt`, move onto the outer face
        b = box(offset - depth / 2, 0, 0, depth, w, hh).rotate((0, 0, 0), (0, 1, 0), -math.degrees(win["tilt"]))
        return b.translate((win["px"], win["c"], win["pz"]))
    f = win["face"] + offset - depth / 2
    if win["axis"] == "x":
        return box(f, win["c"], win["z"], depth, w, hh)
    return box(win["c"], f, win["z"], w, depth, hh)


def _corbel(x: float, y: float, d: float, z: float, wall_x: float, sgn: float) -> cq.Shape:
    """Boss top that slopes up into the wall at 45° (prints without support with the hood lid-down)."""
    hc = d / 2 + sgn * (wall_x - x)  # how far the boss reaches in from the wall face
    pts = [(wall_x - sgn * hc, z), (wall_x + sgn * 20, z), (wall_x + sgn * 20, z + hc), (wall_x, z + hc)]
    wire = cq.Wire.makePolygon([cq.Vector(px, y - 10, pz) for px, pz in pts], close=True)
    wedge = cq.Solid.extrudeLinear(cq.Face.makeFromWires(wire), cq.Vector(0, 20, 0))
    return cyl(d, hc, (x, y, z), (0, 0, 1)).intersect(wedge)


def nose_angle(p: Params) -> float:
    """Slope of the nose from vertical (rad)."""
    from shapely.geometry import Polygon

    za, xt = p.stack.nose
    x1 = Polygon(wrap_outline(p)).bounds[2]
    return math.atan2(x1 - xt, deck_top(p) - za)


def nose_x(p: Params, z: float) -> float:
    """x of the nose's outer face at height z (above the knee)."""
    from shapely.geometry import Polygon

    za, _ = p.stack.nose
    x1 = Polygon(wrap_outline(p)).bounds[2]
    return x1 - max(z - za, 0.0) * math.tan(nose_angle(p))


def _xz_prism(pts: list[tuple[float, float]], y0: float, y1: float) -> cq.Shape:
    wire = cq.Wire.makePolygon([cq.Vector(x, y0, z) for x, z in pts], close=True)
    return cq.Solid.extrudeLinear(cq.Face.makeFromWires(wire), cq.Vector(0, y1 - y0, 0))


def nose(p: Params, hood: cq.Shape) -> cq.Shape:
    """Slope the hood's front back from the knee to the lid (the LiDAR stays put)."""
    from shapely.geometry import Polygon

    s = p.stack
    za, xt = s.nose
    outline = Polygon(wrap_outline(p))
    x1 = outline.bounds[2]
    zt = deck_top(p)
    th = nose_angle(p)
    far = 80.0
    z_hi = zt + far
    line_x = lambda z: x1 - (z - za) * math.tan(th)
    ahead = _xz_prism([(x1, za), (x1 + far, za), (x1 + far, z_hi), (line_x(z_hi), z_hi)], -200, 200)
    hood = hood.cut(ahead)
    n = (math.cos(th), math.sin(th))
    tt = s.wrap_t
    panel = _xz_prism([(x1, za), (xt, zt), (xt - n[0] * tt, zt - n[1] * tt), (x1 - n[0] * tt, za - n[1] * tt)], -200, 200)
    panel = panel.intersect(prism_xy(list(outline.exterior.coords)[:-1], za - 5, zt))
    return union_all([hood, panel])


def key_hole_z(p: Params, x: float, y: float = 0.0) -> float:
    """Where a roof screw's vertical key hole leaves the hood's outer surface (lid top, or the nose)."""
    if pod(p):
        return pod_surface(p, x, y)[0]
    if sealed(p) and x > 0:
        za, xt = p.stack.nose
        if x > xt:
            return min(deck_top(p), za + (wrap_x1(p) - x) / math.tan(nose_angle(p)))
    return deck_top(p)


def wrap_x1(p: Params) -> float:
    from shapely.geometry import Polygon

    return Polygon(wrap_outline(p)).bounds[2]


def wrap(p: Params) -> cq.Shape:
    """The wall, from just above the plate (or, sealed, from the gasket on the roof) to the lid, with its windows; sealed
    also the inward foot and the four screw bosses, otherwise the rear vents."""
    from shapely.geometry import Polygon

    s = p.stack
    zb, zt = wall_bottom(p), lid_underside(p)
    outer = Polygon(wrap_outline(p))
    inner = outer.buffer(-s.wrap_t, join_style=2)
    ring = lambda a, b, z0, z1: prism_xy(list(a.exterior.coords)[:-1], z0, z1).cut(prism_xy(list(b.exterior.coords)[:-1], z0 - 1, z1 + 1))
    wall = ring(outer, inner, zb, zt + 0.1)
    xmin, ymin, xmax, ymax = outer.bounds
    adds, cuts = [], []
    if sealed(p):
        adds, cuts = _seal_fixings(p)
    else:
        n, vw, vh, pitch = s.wrap_vents   # rear vents (-x)
        zc = (zb + zt) / 2
        for i in range(n):
            z = zc + (i - (n - 1) / 2) * pitch
            cuts.append(cq.Workplane("XY", origin=(xmin + 5, 0, z)).box(20, vw, vh).edges("|X").fillet(vh / 2 - 0.01).val())
    for win in windows(p):
        if win["axis"] != "n":   # windows on the nose are cut after the nose is built
            cuts.append(_window_box(win, 20, offset=5))
    wall = union_all([wall, *adds])
    for k in cuts:
        wall = wall.cut(k)
    return wall


def _seal_fixings(p: Params) -> tuple[list[cq.Shape], list[cq.Shape]]:
    """Sealed hood: the inward foot on the gasket, the four screw bosses with their spigots and 45° corbels (adds), and
    the captive-screw pilots and head bores (cuts)."""
    from shapely.geometry import Polygon

    s = p.stack
    zb = wall_bottom(p)
    outer = Polygon(wrap_outline(p))
    inner = outer.buffer(-s.wrap_t, join_style=2)
    xmin, _, xmax, _ = outer.bounds
    fw, ft = s.seal_foot
    a, b = inner.buffer(0.1, join_style=2), inner.buffer(-fw, join_style=2)
    adds = [prism_xy(_pts(a), zb, zb + ft).cut(prism_xy(_pts(b), zb - 1, zb + ft + 1))]
    cuts = []
    bd, bd_h, sd = s.seal_boss
    zr = roof_top(p)
    for x, y in seal_screw_xy(p):
        sgn = 1.0 if x > 0 else -1.0
        wall_x = (xmax if x > 0 else xmin) - sgn * s.wrap_t   # inner face of the end wall
        bh = boss_height(p, x, y)
        adds.append(cyl(bd, zr + bh - zb, (x, y, zb), (0, 0, 1)))
        if not s.flat_bottom:   # the spigot through the foam to the roof (flat_bottom: a loose spacer ring instead)
            adds.append(cyl(sd, zb - zr + 0.1, (x, y, zr), (0, 0, 1)))
        if bh < bd_h:   # shortened under the driver plate: a 45° corbel would rise into the plate, so a rib ties the
            #             boss to the end wall instead, no higher than the boss (prints gasket face down either way)
            xa, xb = sorted((x, wall_x + sgn * 0.1))
            adds.append(cq.Solid.makeBox(xb - xa, bd, zr + bh - zb, cq.Vector(xa, y - bd / 2, zb)))
        else:
            adds.append(_corbel(x, y, bd, zr + bh, wall_x, sgn))
        if screws_below(p):   # blind self-tapping pilot up from the gasket face (or the spigot's foot)
            dp, depth = s.below_pilot
            z0 = zb if s.flat_bottom else zr
            cuts.append(cyl(dp, depth + (zb - z0) + 1, (x, y, z0 - 1), (0, 0, 1)))
        else:
            cuts.append(cyl(s.seal_pilot, s.seal_seat + 1, (x, y, zr - 1), (0, 0, 1)))
            cuts.append(cyl(s.seal_cbore, 40, (x, y, zr + s.seal_seat), (0, 0, 1)))
    return adds, cuts


# ------------------------------------------------------------------ pod body (Stack.style "pod")
# Traced from the owner's concept render: see pod_trace.py (geometry) and cad/tools/trace_concept.py (the trace).
def pod(p: Params) -> bool:
    """The hood is the traced pod: one skin over the whole top panel, the seal inside it, a turret round the LiDAR."""
    return centre_mount(p) and p.stack.style == "pod"


def _pts(poly) -> list[tuple[float, float]]:
    return list(poly.exterior.coords)[:-1]


def pod_solid(p: Params, k: float = 0.0) -> cq.Shape:
    """The pod's volume offset inward by k: k = 0 is the outer surface, wrap_t the inside of the skin."""
    from . import pod_trace

    return pod_trace.solid(p, k)


def pod_hollow(p: Params, k: float = 0.0) -> cq.Shape:
    """The sealed air inside the skin, shrunk by k (recess bulges taken out): what parts inside must stay within."""
    from . import pod_trace

    return pod_trace.hollow(p, k)


def pod_surface(p: Params, x: float, y: float = 0.0) -> tuple[float, float]:
    """Height of the pod's outer surface over (x, y), and its slope along x from horizontal (rad, + = falling toward +x)."""
    from . import pod_trace

    b = pod_trace.body(p)
    return b.top_z(x, y), math.atan2(b.top_z(x - 0.5, y) - b.top_z(x + 0.5, y), 1.0)


def pod_hood(p: Params) -> cq.Shape:
    from . import pod_trace

    return pod_trace.hood(p)


def turret(p: Params) -> cq.Shape:
    from . import pod_trace

    return pod_trace.turret(p)


def covers(p: Params) -> dict[str, cq.Shape]:
    """TPU covers for the sealed hood: a plug for each window, a grommet for the LiDAR cable slot, caps for the
    hex-key holes. Each is a plug that fills the opening plus a flange outside."""
    from . import lidar

    s, L = p.stack, p.lidar
    clr, fl, ft = s.plug
    out = {}
    for win in windows(p):
        body = _window_box(win, s.wrap_t, grow=-clr)
        flange = _window_box(win, ft, grow=fl, offset=ft)
        out[f"stack_plug_{win['name']}"] = union_all([body, flange])
    ztop = deck_top(p)
    sl, sw = s.cable_slot
    cx, cy = lidar.to_world(p, L.body / 2 + 2 + sw / 2, 0.0)
    yaw = lidar.pose(p)[3]
    g = cq.Workplane("XY", origin=(0, 0, ztop - s.lid_t)).center(cx, cy).slot2D(sl - 2 * clr, sw - 2 * clr, angle=yaw + 90).extrude(s.lid_t).val()
    gf = cq.Workplane("XY", origin=(0, 0, ztop)).center(cx, cy).slot2D(sl + 3, sw + 1.5, angle=yaw + 90).extrude(ft).val()
    g = union_all([g, gf]).cut(cyl(3.5, s.lid_t + ft + 2, (cx, cy, ztop - s.lid_t - 1), (0, 0, 1)))
    out["stack_grommet"] = g
    caps = []
    for x, y in access_xy(p):
        ze = key_hole_z(p, x, y)
        if pod(p) and ze < ztop - 0.01:   # on the nose or the rear edge: plug down through the skin, flange on the slope
            phi = pod_surface(p, x, y)[1]   # a vertical hole through a steep skin leaves a long slot: fill all of it
            span = s.wrap_t / math.cos(phi) + s.seal_access * abs(math.tan(phi))
            depth = span + 1.0
            caps.append(cyl(s.seal_access - 2 * clr, depth, (x, y, ze + s.seal_access / 2 * abs(math.tan(phi)) - depth),
                            (0, 0, 1)))
            caps.append(cq.Solid.makeCylinder((s.seal_access / math.cos(phi) + 3) / 2, ft, cq.Vector(x, y, ze - 0.3),
                                              cq.Vector(math.sin(phi), 0, math.cos(phi))))
        elif ze < ztop - 0.01:   # on the nose: plug down through the panel, flange lying on the slope
            th = nose_angle(p)
            depth = s.wrap_t / math.sin(th) + 1.0
            caps.append(cyl(s.seal_access - 2 * clr, depth, (x, y, ze - depth), (0, 0, 1)))
            caps.append(cq.Solid.makeCylinder((s.seal_access + 3) / 2, ft, cq.Vector(x, y, ze),
                                              cq.Vector(math.cos(th), 0, math.sin(th))))
        else:
            caps.append(cyl(s.seal_access - 2 * clr, s.lid_t, (x, y, ztop - s.lid_t), (0, 0, 1)))
            caps.append(cyl(s.seal_access + 3, ft, (x, y, ztop), (0, 0, 1)))
    out["stack_caps"] = union_all(caps)
    return out


def _front_region(p: Params):
    """Plan region of the front piece: everything ahead of the seam, plus the ceiling round the LiDAR."""
    from shapely.geometry import box as sbox

    s = p.stack
    if centre_mount(p):   # straight seam: the mount, not the hood, carries the LiDAR
        return sbox(s.split_x, -200, 200, 200)
    x0, y0, y1 = s.split_keep
    return sbox(s.split_x, -200, 200, 200).union(sbox(x0, y0, s.split_x + 0.01, y1))


def split_hood(p: Params, hood: cq.Shape) -> tuple[cq.Shape, cq.Shape]:
    """Cut the sealed hood into a front piece (carries the LiDAR) and a rear piece. The front piece gets a lap flange
    along the seam, inside the rear piece's walls and under its ceiling, so the joint overlaps and both lift straight up."""
    from shapely.geometry import Polygon

    s = p.stack
    zb, zl = wall_bottom(p), lid_underside(p)
    F = _front_region(p)
    # low enough for the pod's rear apron (z 31); high enough for the eye bump, which stands 9 proud of the slope and so
    # rises 8.7 over the lid's front edge
    region = prism_xy(list(F.exterior.coords)[:-1], zb - 70, deck_top(p) + 40)
    front, rear = hood.intersect(region), hood.cut(region)
    w, th, clr = s.seam_lap
    inner = Polygon(wrap_outline(p)).buffer(-s.wrap_t, join_style=2)
    band = F.buffer(w, join_style=2).difference(F).intersection(inner)   # strip just behind the seam, inside the walls
    # clr off the rear piece's walls only: band.buffer(-clr) also took it off the seam side, so the lid lap stood 0.2
    # behind its root and hung on the wall laps at its two ends alone (it snapped off in the first print, 2026-12-21)
    lid_lap = band.intersection(inner.buffer(-clr, join_style=2))
    wall_band = inner.buffer(-clr, join_style=2).difference(inner.buffer(-clr - th, join_style=2)).intersection(band)
    laps = []
    if pod(p):   # the lap follows the skin all round (skirt too) and the seal's shelf and wall, clear of them by clr
        from . import pod_trace

        strip = prism_xy([(s.split_x - w, -200), (s.split_x, -200), (s.split_x, 200), (s.split_x - w, 200)], zb - 40, deck_top(p))
        t = s.wrap_t
        along_skin = pod_solid(p, t + clr).cut(pod_solid(p, t + clr + th))
        bulge = union_all(pod_trace.recess_regions(p, grow=t + clr)).cut(pod_solid(p, s.pod_recess + t + clr))
        z0 = pod_trace.shelf_z(p)
        shelf_g = pod_trace.seal_cone(p, z0 - 0.6 - clr * math.sqrt(2)).cut(pod_trace.seal_cone(p, z0 + (t + clr) * math.sqrt(2)))
        lap = union_all([along_skin.cut(bulge).cut(shelf_g), pod_hollow(p, clr).cut(pod_hollow(p, clr + th))]).intersect(strip)
        lap = lap.cut(pod_trace.bottom_cut(p))
        front = union_all([front, lap]).cut(mount_clearance(p))
        return front, rear
    zf = zb + s.seal_foot[1]   # top of the foot
    xs = s.split_x

    def xz_prism(pts):   # profile in (x, z), through every y
        return cq.Workplane("XZ").polyline(pts).close().extrude(200, both=True).val()

    # The wall laps' bottom ends rise 45° back from the seam: printed gasket face down they grow out of the root, with
    # nothing to support under them (they used to start flat in the air over the rear piece's foot)
    chamfer = xz_prism([(xs + 0.01, zf + clr), (xs - w - 1, zf + clr + w + 1.01), (xs - w - 1, zb - 5), (xs + 0.01, zb - 5)])
    for g, z0, z1, cut in ((lid_lap, zl - clr - th, zl - clr, None), (wall_band, zf + clr, zl - clr, chamfer)):
        for poly in getattr(g, "geoms", [g]):
            if poly.geom_type == "Polygon" and poly.area > 1.0:
                lap = prism_xy(list(poly.exterior.coords)[:-1], z0, z1)
                laps.append(lap.cut(cut) if cut is not None else lap)
    # Roots: the laps keep clr off the walls and the lid, and so, behind the seam, off the front piece too: on their own
    # they are loose strips (seen in the print export, 2026-12-20). A strip (seam_root: walls, lid) just ahead of the seam, inside
    # the front piece, closes that clr so each lap grows out of the front piece's wall (from the foot up) and lid. 3 mm
    # was too little: the 1.2 mm lap snapped off there while the supports came out (owner, 2026-12-21). The lid root's
    # front end tapers 45° into the lid, so the thickening has no sharp step to crack from
    Rw, R = s.seam_root
    root = lambda r: F.difference(F.buffer(-r, join_style=2))
    d = clr + th
    taper = xz_prism([(xs - 1, zl + 0.1), (xs - 1, zl - d), (xs + R - d, zl - d), (xs + R, zl), (xs + R, zl + 0.1)])
    for g, z0, z1, keep in ((root(Rw).intersection(inner.difference(inner.buffer(-d, join_style=2))), zf, zl + 0.1, None),
                            (root(R).intersection(inner), zl - d, zl + 0.1, taper)):
        for poly in getattr(g, "geoms", [g]):
            if poly.geom_type == "Polygon" and poly.area > 1.0:
                r = prism_xy(list(poly.exterior.coords)[:-1], z0, z1)
                laps.append(r.intersect(keep) if keep is not None else r)
    # the lid lap must not run under the walls' lap twice: union handles the overlap
    front = union_all([front, *laps])
    if rear_slide(p) and s.rim:
        # No rear screws: for rear_slide[0] behind the seam the front piece keeps its rim, over the rear piece's, which is
        # set in under it by the rim's thickness and the fit gap. The rear piece slides forward onto the laps until its
        # seam meets the front's, its set-in rim going under the front's: the front's 45° skirt then holds it down and
        # in. The front's overhang stops 0.2 off the rear wall, so only the skirts bear
        L, g = s.rear_slide
        zone = prism_xy([(xs - L, -200), (xs, -200), (xs, 200), (xs - L, 200)], zb - 40, deck_top(p) + 40)
        wall_gap = prism_xy(_pts(Polygon(wrap_outline(p)).buffer(0.2, join_style=2)), zb - 40, deck_top(p) + 40)
        # the set-in rim's drip lip stands proud of its own skirt (as the full rim's does): it is trimmed to the front
        # skirt's underside, moved in by the gap. It runs rim_t on under the full rim, or the two would meet at the step
        # along a line only (a non-manifold edge)
        zone_in = prism_xy([(xs - L - s.rim_t, -200), (xs, -200), (xs, 200), (xs - L - s.rim_t, 200)], zb - 40, deck_top(p) + 40)
        # Its foot is the set-in rim's own (rim_foot in from its edge); the front's rim over it has none, or it would
        # stand in the set-in skirt's way
        under = rim(p, s.rim_t + g).cut(rim(p, g, foot=False)).intersect(zone_in)
        rear = union_all([rear.cut(rim(p).intersect(zone)), under])
        front = union_all([front, rim(p, foot=False).intersect(zone).cut(wall_gap)])
    relief = hood_sensors.root_relief(p)   # the speech module's socket stands in the right wall's root strip
    if relief is not None:
        front = front.cut(relief)
    if lidar_hole(p):   # the laps must not run into the mount's hole and flange pocket
        front = front.cut(mount_clearance(p))
    return front, rear


def gasket(p: Params) -> cq.Shape:
    """Foam gasket on the roof under the wall and foot, compressed; holes for the boss spigots."""
    from shapely.geometry import Polygon

    s = p.stack
    outer = Polygon(wrap_outline(p))
    inner = outer.buffer(-(s.wrap_t + s.seal_foot[0]), join_style=2)
    zr = roof_top(p)
    g = prism_xy(list(outer.exterior.coords)[:-1], zr, zr + s.gasket[1]).cut(prism_xy(list(inner.exterior.coords)[:-1], zr - 1, zr + 3))
    for x, y in seal_screw_xy(p):
        g = g.cut(cyl(s.seal_boss[2] + 0.4, 4, (x, y, zr - 1), (0, 0, 1)))
    return g


def lidar_deck(p: Params) -> cq.Shape:
    """Deck: hull of the standoff bosses and the LiDAR footprint; LiDAR insert holes, standoff screw counterbores,
    a cable slot beside the connector and a lightening window behind the sensor."""
    from . import lidar

    s, L = p.stack, p.lidar
    z0, t = deck_z(p), s.deck_t
    if pod(p):   # the pod's skin is the lid; hex-key holes over the roof screws, the mount's hole
        hood = pod_hood(p)
        zk = roof_top(p) + s.seal_boss[1] + 8
        for x, y in access_xy(p):
            hood = hood.cut(cyl(s.seal_access, deck_top(p) + 2 - zk, (x, y, zk), (0, 0, 1)))
        return hood.cut(mount_clearance(p))
    ears = [(*lidar.to_world(p, u, v), L.ear_r + s.deck_margin) for u, v in lidar.ear_holes(p)]
    corners = [(*lidar.to_world(p, su * (L.body / 2 - L.body_r), sv * (L.body / 2 - L.body_r)), L.body_r + 1.0)
               for su in (1, -1) for sv in (1, -1)]
    wrapped = wrap_active(p)
    r_boss = s.leg_d / 2 + s.leg_flare[1] if s.legs == "printed" else s.boss_r   # the outline wraps the leg flares
    bosses = [(x, y, r_boss) for x, y in standoff_xy(p)]
    if wrapped:   # the deck is the lid of the wrap
        outline = _hull(ears + corners + [(x, y, 0.01) for x, y in wrap_outline(p)])
    else:
        outline = _hull(ears + corners + bosses)
    if centre_mount(p):   # thin lid only: the LiDAR has its own mount in a hole through it
        deck = prism_xy(outline, z0 + t - s.lid_t, z0 + t)
    elif sealed(p):   # thinner lid, full-thickness pad under the LiDAR for its inserts
        deck = union_all([prism_xy(outline, z0 + t - s.lid_t, z0 + t), prism_xy(_hull(ears + corners), z0, z0 + t)])
    else:
        deck = prism_xy(outline, z0, z0 + t)
    cuts = []
    for u, v in ([] if centre_mount(p) else lidar.ear_holes(p)):
        x, y = lidar.to_world(p, u, v)
        cuts.append(cyl(L.insert_d, L.insert_depth + 1, (x, y, z0 + t - L.insert_depth), (0, 0, 1)))
    printed = s.legs == "printed" and not sealed(p)   # sealed: the walls carry the lid, no legs
    if printed:   # with the wrap the legs are fused into its sides, so they need no flares
        deck = union_all([deck, *legs(p, flare=not wrapped)])
    if wrapped:
        deck = union_all([deck, wrap(p)])
    if sealed(p) and s.rim:
        deck = union_all([deck, rim(p)])
    if sealed(p):
        deck = nose(p, deck)
        deck = hood_sensors.apply(p, deck)   # ToF / thermal / spectral windows and mounts, radar channel, eye plinth
        for win in windows(p):
            if win["axis"] == "n":
                cuts.append(_window_box(win, 20, offset=5))
        zk = roof_top(p) + s.seal_boss[1] + 8   # above the corbels
        for x, y in access_xy(p):   # hex-key holes over the roof screws, out through the lid or the nose
            cuts.append(cyl(s.seal_access, deck_top(p) + 2 - zk, (x, y, zk), (0, 0, 1)))
        if rear_posts(p):   # rear piece: a boss under the lid onto each standoff, an M3 clearance hole through both
            bd, hole, _ = s.rear_boss
            zp, zl = rear_post_z(p)[1], lid_underside(p)
            deck = union_all([deck, *[cyl(bd, zl - zp + 0.1, (x, y, zp), (0, 0, 1)) for x, y in rear_post_xy(p)]])
            cuts += [cyl(hole, deck_top(p) - zp + 2, (x, y, zp - 1), (0, 0, 1)) for x, y in rear_post_xy(p)]
    for x, y in (standoff_xy(p) if (printed or s.legs != "printed") and not sealed(p) else []):
        if printed:   # bore from the deck top down to the foot floor, screw hole through the floor
            zf = expansion_plate.plate_top(p)
            cuts.append(cyl(s.leg_bore, z0 + t - zf - s.leg_floor + 1, (x, y, zf + s.leg_floor), (0, 0, 1)))
            cuts.append(cyl(s.screw_d, s.leg_floor + 2, (x, y, zf - 1), (0, 0, 1)))
        else:
            cuts.append(cyl(s.screw_d, t + 2, (x, y, z0 - 1), (0, 0, 1)))
            cuts.append(cyl(s.screw_head_d, 3, (x, y, z0 + t - 2), (0, 0, 1)))
    if centre_mount(p):
        if lidar_hole(p):   # closed (Stack.lidar_hole False): the lid stays whole until the LiDAR is fitted
            cuts.append(mount_clearance(p))
        for k in cuts:
            deck = deck.cut(k)
        return deck
    # cable slot just outside the connector face, along v
    sl, sw = s.cable_slot
    cx, cy = lidar.to_world(p, L.body / 2 + 2 + sw / 2, 0.0)
    yaw = lidar.pose(p)[3]
    cuts.append(cq.Workplane("XY", origin=(0, 0, z0 - 1)).center(cx, cy).slot2D(sl, sw, angle=yaw + 90).extrude(t + 2).val())
    x0, x1, y0, y1 = s.window
    if not wrapped:
        cuts.append(cq.Workplane("XY", origin=((x0 + x1) / 2, (y0 + y1) / 2, z0 - 1)).rect(x1 - x0, y1 - y0).extrude(t + 2)
                .edges("|Z").fillet(4).val())
    for k in cuts:
        deck = deck.cut(k)
    return deck


def carrier_post_xy(p: Params) -> list[tuple[float, float]]:
    return battery_holder.world_mount_holes(p)


def carrier_bolt_xy(p: Params) -> list[tuple[float, float]]:
    return [plate_to_world(p, u, v) for u, v in p.stack.carrier_bolts_uv]


def carrier(p: Params) -> cq.Shape:
    """Frame on the plate with four posts for the holder (M3 inserts on top) and four M3 bolts into the plate's
    existing Ø3.2 holes / slots. The post height is the holder's post height (`battery_holder.stack`)."""
    s = p.stack
    z0, t = expansion_plate.plate_top(p), s.carrier_t
    post_h = battery_holder.stack(p)[0]
    xa, xb = s.carrier_outer
    frame = cq.Workplane("XY", origin=((xa + xb) / 2, 0, z0)).rect(xb - xa, 2 * s.carrier_half_w).extrude(t).edges("|Z").fillet(4).val()
    ix0, ix1, iy0, iy1 = s.carrier_inner
    frame = frame.cut(cq.Workplane("XY", origin=((ix0 + ix1) / 2, (iy0 + iy1) / 2, z0 - 1)).rect(ix1 - ix0, iy1 - iy0)
                      .extrude(t + 2).edges("|Z").fillet(3).val())
    posts = [cyl(s.carrier_post_d, post_h + 0.1, (x, y, z0 + t - 0.1), (0, 0, 1)) for x, y in carrier_post_xy(p)]
    out = union_all([frame, *posts])
    for x, y in carrier_post_xy(p):
        out = out.cut(cyl(s.carrier_insert_d, s.carrier_insert_depth + 1, (x, y, z0 + t + post_h - s.carrier_insert_depth), (0, 0, 1)))
    for x, y in carrier_bolt_xy(p):
        out = out.cut(cyl(s.carrier_bolt_d, t + 2, (x, y, z0 - 1), (0, 0, 1)))
        out = out.cut(cyl(s.carrier_bolt_head_d + 0.5, s.carrier_bolt_head_depth + 1, (x, y, z0 + t - s.carrier_bolt_head_depth), (0, 0, 1)))
    return out


def stack_parts(p: Params) -> dict[str, tuple[cq.Shape, tuple, float]]:
    """LiDAR deck (with its printed legs), plus the brass standoffs when `Stack.legs` is "standoffs"."""
    hood = lidar_deck(p)
    fc, rc, mc = (POD_C, POD_REAR_C, POD_MOUNT_C) if pod(p) else (DECK_C, HOOD_REAR_C, MOUNT_C)
    if sealed(p) and p.stack.split:
        front, rear = split_hood(p, hood)
        out = {"stack_deck": (front, fc, PETG_DENSITY), "stack_hood_rear": (rear, rc, PETG_DENSITY)}
    else:
        out = {"stack_deck": (hood, fc, PETG_DENSITY)}
    if lidar_hole(p):   # no mount while the lid is closed
        out["stack_lidar_mount"] = (lidar_mount(p), mc, PETG_DENSITY)
    if p.stack.legs != "printed" and not sealed(p):
        out["stack_standoffs"] = (standoffs(p), STANDOFF_C, 0.0)
    if sealed(p):
        for name, shape in (covers(p).items() if p.stack.covers else ()):
            out[name] = (shape, TPU_C, TPU_DENSITY)
        out["stack_gasket"] = (gasket(p), GASKET_C, 0.15)
        if rear_posts(p):
            out["stack_rear_standoffs"] = (rear_standoffs(p), STANDOFF_C, 0.0)
    return out


# ------------------------------------------------------------------ checks
def holder_clearance(p: Params, parts) -> dict:
    """Vertical gap between the holder's top (cells) and the LiDAR deck, and the deck's clearance to every part."""
    by = {q.name: q.shape for q in parts}
    deck = by.get("stack_deck")
    if deck is None:
        return {}
    holder_top = max((q.shape.BoundingBox().zmax for q in parts if q.name.startswith("dfr0969_")), default=None)
    out = {"deck_underside": round(deck_z(p), 2)}
    if holder_top is not None:
        out["holder_top"] = round(holder_top, 2)
        out["gap_cells_to_deck"] = round(deck_z(p) - holder_top, 2)
    return out


def centre_of_mass(p: Params, parts) -> dict:
    """Rough centre of mass and static tip angles. Parts with a density use volume × density; parts drawn without one
    use `Stack.masses` (⚠️ estimates). Tip angles: about the wheel contact lines (half track, half wheelbase)."""
    masses = dict(p.stack.masses)
    m_tot, mx, mz = 0.0, 0.0, 0.0
    for q in parts:
        if q.density:
            m = q.shape.Volume() / 1000 * q.density
        elif q.name in masses:
            m = masses[q.name]
        else:
            continue
        c = q.shape.Center()
        m_tot += m
        mx += m * c.x
        mz += m * c.z
    x, z = mx / m_tot, mz / m_tot
    half_track, half_wb = p.wheels.track / 2, p.wheels.wheelbase / 2
    return {"mass_g": round(m_tot), "com_x": round(x, 1), "com_z": round(z, 1),
            "tip_sideways_deg": round(math.degrees(math.atan2(half_track, z)), 1),
            "tip_forward_deg": round(math.degrees(math.atan2(half_wb - x, z)), 1),
            "tip_backward_deg": round(math.degrees(math.atan2(half_wb + x, z)), 1),
            "note": "volume × density for drawn parts; point masses (Stack.masses) for boards, UPS with cells, LiDAR ⚠️"}
