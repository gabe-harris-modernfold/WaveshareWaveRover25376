"""Wheel: tyre with staggered tread lugs, beadlock rim with spokes, hub nut.

Built at the origin with the axle along +y; +y is the outboard side. Mirror for right-hand wheels.
"""

from __future__ import annotations

import math

import cadquery as cq

from .geom import box, cyl, union_all
from .params import Params


def tyre(p: Params) -> cq.Shape:
    w = p.wheels
    ri, rc, half = w.rim_od / 2, w.tyre_od / 2 - w.tread_depth, w.tyre_width / 2
    carcass = (cq.Workplane("XY").polyline([(ri, -half), (rc, -half), (rc, half), (ri, half)]).close()
               .revolve(360, (0, 0, 0), (0, 1, 0)).val())
    rims = [e for e in carcass.Edges() if e.geomType() == "CIRCLE" and abs(e.radius() - rc) < 1e-3]
    carcass = carcass.fillet(min(w.shoulder_radius, rc - ri - 0.5, half - 0.5), rims)

    lugs = []
    pitch = 360.0 / w.lugs_per_row
    for row in range(w.lug_rows):
        yc = (row - (w.lug_rows - 1) / 2) * (w.tyre_width / w.lug_rows)
        for i in range(w.lugs_per_row):
            ang = i * pitch + (pitch / 2 if row % 2 else 0)
            lug = box(rc - 1.5 + (w.tread_depth + 1.5) / 2, yc, 0, w.tread_depth + 1.5, w.lug_width, w.lug_length)
            lugs.append(lug.rotate((0, 0, 0), (0, 1, 0), ang))
    return union_all([carcass, *lugs])


def rim(p: Params) -> cq.Shape:
    w = p.wheels
    y_in = -w.tyre_width / 2 + w.rim_inset
    y_out = y_in + w.rim_width
    ro, wall = w.rim_od / 2, 3.0
    hoop = cyl(w.rim_od, w.rim_width, (0, y_in, 0), (0, 1, 0)).cut(
        cyl(w.rim_od - 2 * wall, w.rim_width + 2, (0, y_in - 1, 0), (0, 1, 0)))
    ring = cyl(w.rim_od, w.beadlock_thickness, (0, y_out - w.beadlock_thickness, 0), (0, 1, 0)).cut(
        cyl(w.beadlock_id, w.beadlock_thickness + 2, (0, y_out - w.beadlock_thickness - 1, 0), (0, 1, 0)))
    y_sp = y_out - w.spoke_recess - w.spoke_depth
    boss = cyl(w.boss_d, y_out - w.spoke_recess - y_in, (0, y_in, 0), (0, 1, 0))
    spokes = []
    r0, r1 = w.boss_d / 2 - 1, ro - wall + 1
    for i in range(w.spokes):
        s = box((r0 + r1) / 2, y_sp + w.spoke_depth / 2, 0, r1 - r0, w.spoke_depth, w.spoke_width)
        spokes.append(s.rotate((0, 0, 0), (0, 1, 0), 90 + i * 360 / w.spokes))
    web = cyl(w.rim_od - 2 * wall + 1, w.web_thickness, (0, y_in, 0), (0, 1, 0))  # closed back of the dish
    body = union_all([hoop, ring, boss, web, *spokes])
    for i in range(w.bolt_count):
        a = math.radians(i * 360 / w.bolt_count)
        x, z = w.bolt_pcd / 2 * math.cos(a), w.bolt_pcd / 2 * math.sin(a)
        body = body.cut(cyl(w.bolt_d, w.beadlock_thickness + 2, (x, y_out - w.beadlock_thickness - 1, z), (0, 1, 0)))
    body = body.cut(cyl(p.drivetrain.shaft_d, w.rim_width + 2, (0, y_in - 1, 0), (0, 1, 0)))
    # recess for the motor's bearing boss (Ø4 × 0.8), 0.2 clearance all round
    d = p.drivetrain
    boss_end = d.gearbox_outer_y + d.boss_len - w.track / 2
    if boss_end > y_in:
        body = body.cut(cyl(d.boss_d + 0.4, boss_end + 0.2 - y_in + 1, (0, y_in - 1, 0), (0, 1, 0)))
    return body.clean()


def hub_nut(p: Params) -> cq.Shape:
    w = p.wheels
    y_face = -w.tyre_width / 2 + w.rim_inset + w.rim_width - w.spoke_recess
    nut = (cq.Workplane("XZ", origin=(0, y_face + 3.2, 0)).polygon(6, w.hex_af / math.cos(math.radians(30)))
           .extrude(3.2).val())
    return nut.cut(cyl(p.drivetrain.shaft_d, 5, (0, y_face - 1, 0), (0, 1, 0)))
