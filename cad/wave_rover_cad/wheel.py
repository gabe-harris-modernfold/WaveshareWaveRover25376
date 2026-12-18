"""Wheel: tyre with the stock tread, beadlock rim with spokes and a 12 mm hex pocket, M3 hub screw, brass coupler.

Built at the origin (the tyre middle) with the axle along +y; +y is the outboard side. Mirror for right-hand wheels.

The wheel sits on a brass 12 mm hex coupler grub-screwed to the motor's D-shaft (1/10 RC style). Its mounting
face (coupler end = pocket floor) is ``Wheels.offset`` inboard of the tyre middle; an M3 cap screw through the
pocket floor into the coupler's end holds it. The rim dish is open on the inboard side, round the gearbox.
"""

from __future__ import annotations

import math

import cadquery as cq

from .geom import box, cyl, union_all
from .params import Params

COS30 = math.cos(math.radians(30))


def _lug(pts, r0: float, r1: float, ang: float, mirror: bool) -> cq.Shape:
    """Tread lug: outline (y, s) in the tread plane, extruded radially from r0 to r1, turned ang degrees round y."""
    q = [(-y if mirror else y, s) for y, s in pts]
    lug = cq.Workplane("YZ", origin=(r0, 0, 0)).polyline(q).close().extrude(r1 - r0).val()
    return lug.rotate((0, 0, 0), (0, 1, 0), ang)


def tyre(p: Params) -> cq.Shape:
    w = p.wheels
    ri, rc, ro, half = w.rim_od / 2, w.tyre_od / 2 - w.tread_depth, w.tyre_od / 2, w.tyre_width / 2
    carcass = (cq.Workplane("XY").polyline([(ri, -half), (rc, -half), (rc, half), (ri, half)]).close()
               .revolve(360, (0, 0, 0), (0, 1, 0)).val())
    rims = [e for e in carcass.Edges() if e.geomType() == "CIRCLE" and abs(e.radius() - rc) < 1e-3]
    sr = min(w.shoulder_radius, rc - ri - 0.5, half - 0.5)
    carcass = carcass.fillet(sr, rims)

    pitch = 360.0 / w.lug_pitches
    lugs = []
    for i in range(w.lug_pitches):
        a = i * pitch
        lugs.append(_lug(w.lug_centre, rc - 1.0, ro + 1.0, a, False))
        lugs.append(_lug(w.lug_wing, rc - 1.0, ro + 1.0, a + pitch / 2, False))
        for m in (False, True):   # shoulder blocks reach down the sidewall, so they start deep in the carcass
            lugs.append(_lug(w.lug_shoulder, rc - sr, ro + 1.0, a, m))
            lugs.append(_lug(w.lug_nub, rc - sr, ro + 1.0, a + pitch / 2, m))
    # trim to the measured envelope: lug tips on the tyre OD, nothing past the sidewalls, and the shoulder blocks
    # rounded over the shoulder like the carcass (they thin out to nothing on the sidewall)
    env = (cq.Workplane("XY").polyline([(ri, -half), (ro, -half), (ro, half), (ri, half)]).close()
           .revolve(360, (0, 0, 0), (0, 1, 0)).val())
    env = env.fillet(sr, [e for e in env.Edges() if e.geomType() == "CIRCLE" and abs(e.radius() - ro) < 1e-3])
    tread = union_all(lugs).intersect(env)
    return union_all([carcass, tread]).clean()


def _hex_prism(af: float, y_face: float, depth: float) -> cq.Shape:
    """Hex prism, across flats af, from y_face inboard (−y) by depth."""
    # the XZ workplane's normal is −y, so extrude runs inboard
    return cq.Workplane("XZ", origin=(0, y_face, 0)).polygon(6, af / COS30).extrude(depth).val()


def mount_face(p: Params) -> float:
    """y of the mounting face (coupler end = rim pocket floor) in the wheel frame."""
    return -p.wheels.offset


def rim(p: Params) -> cq.Shape:
    w = p.wheels
    y_in = -w.tyre_width / 2 + w.rim_inset
    y_out = y_in + w.rim_width
    ro, wall = w.rim_od / 2, 3.0
    hoop = cyl(w.rim_od, w.rim_width, (0, y_in, 0), (0, 1, 0)).cut(
        cyl(w.rim_od - 2 * wall, w.rim_width + 2, (0, y_in - 1, 0), (0, 1, 0)))
    ring = cyl(w.rim_od, w.beadlock_thickness, (0, y_out - w.beadlock_thickness, 0), (0, 1, 0)).cut(
        cyl(w.beadlock_id, w.beadlock_thickness + 2, (0, y_out - w.beadlock_thickness - 1, 0), (0, 1, 0)))
    y_face = y_out - w.spoke_recess
    y_sp = y_face - w.spoke_depth
    y_m = mount_face(p)
    y_pocket = y_m - w.hex_pocket_depth
    boss = cyl(w.boss_d, y_face - y_pocket, (0, y_pocket, 0), (0, 1, 0))
    spokes = []
    r0, r1 = w.boss_d / 2 - 1, ro - wall + 1
    for i in range(w.spokes):
        s = box((r0 + r1) / 2, y_sp + w.spoke_depth / 2, 0, r1 - r0, w.spoke_depth, w.spoke_width)
        spokes.append(s.rotate((0, 0, 0), (0, 1, 0), 90 + i * 360 / w.spokes))
    web = cyl(w.rim_od - 2 * wall + 1, w.web_thickness, (0, y_sp - w.web_thickness, 0), (0, 1, 0))  # back of the dish
    body = union_all([hoop, ring, boss, web, *spokes])
    for i in range(w.bolt_count):
        a = math.radians(i * 360 / w.bolt_count)
        x, z = w.bolt_pcd / 2 * math.cos(a), w.bolt_pcd / 2 * math.sin(a)
        body = body.cut(cyl(w.bolt_d, w.beadlock_thickness + 2, (x, y_out - w.beadlock_thickness - 1, z), (0, 1, 0)))
    # 12 mm hex pocket (opens inboard onto the coupler), M3 clearance through the floor, bore for the screw head
    body = body.cut(_hex_prism(w.coupler_hex_af + 0.1, y_m, w.hex_pocket_depth + 1))
    body = body.cut(cyl(3.4, w.hub_floor_t + 2, (0, y_m - 1, 0), (0, 1, 0)))
    y_head = y_m + w.hub_floor_t
    body = body.cut(cyl(w.hub_screw_head[0] + 1.0, y_face - y_head + 1, (0, y_head, 0), (0, 1, 0)))
    return body.clean()


def hub_screw(p: Params) -> cq.Shape:
    """M3 socket cap screw: head on the pocket floor, shank into the coupler's end (length not measured)."""
    w = p.wheels
    y_head = mount_face(p) + w.hub_floor_t
    hd, hh = w.hub_screw_head
    head = cyl(hd, hh, (0, y_head, 0), (0, 1, 0)).cut(_hex_prism(2.5, y_head + hh, 1.6))  # 2.5 mm hex socket
    shank = cyl(3.0, w.hub_floor_t + 5.0, (0, y_head - w.hub_floor_t - 5.0, 0), (0, 1, 0))
    return union_all([head, shank]).clean()


def coupler(p: Params) -> cq.Shape:
    """Brass 12 mm hex coupler: hex end (inside the rim pocket, 1.1 mm proud of it) and a round shank on the D-shaft."""
    w, d = p.wheels, p.drivetrain
    y_m = mount_face(p)
    y_hex = y_m - w.coupler_hex_len
    y0 = d.gearbox_outer_y + d.boss_len + 0.3 - p.wheels.track / 2   # ⚠️ inboard end: just clear of the bearing boss
    hexpart = _hex_prism(w.coupler_hex_af, y_m, w.coupler_hex_len)
    shank = cyl(w.coupler_shank_d, y_hex - y0, (0, y0, 0), (0, 1, 0))
    body = union_all([hexpart, shank])
    body = body.cut(cyl(d.shaft_d, y_m - y0 - 3.0, (0, y0 - 1, 0), (0, 1, 0)))      # shaft bore
    body = body.cut(cyl(3.0, 6.0, (0, y_m - 5.0, 0), (0, 1, 0)))                    # M3 thread for the hub screw
    ym = (y0 + y_hex) / 2
    body = body.cut(cyl(2.5, w.coupler_shank_d, (0, ym, 0), (0, 0, 1)))             # M3 grub-screw hole (radial)
    return body.clean()
