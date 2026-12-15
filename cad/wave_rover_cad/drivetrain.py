"""N20 gear motors and their clamps.

The motor is built for the +y (left) side at x = 0, axis along y at axle height; the assembly moves and
mirrors it. Layout along the axis, inboard -> outboard (|y|):

    [encoder PCB + magnet, optional] [end cap + terminals] [can] [rear plate] [open gear train + 2 posts]
    [front plate + bearing boss] [D-shaft into the hub]

Sources: vendor STL (gear plates, posts, gear spindles, can, all positions); N20 drawing
geometry/motor-n20/DCGM-N20-12V-EN-200RPM.pdf (shaft Ø3 D-cut 2.5 across flat × 10, boss Ø4 × 0.8,
2 × M1.6 holes 9 apart, encoder disc Ø9.2, encoder width 18.5); docs/subsystems/drivetrain/motors.md.
"""

from __future__ import annotations

import math

import cadquery as cq

from .geom import box, cyl, union_all
from .params import Params


def _ax(y0: float, length: float, x: float, z: float) -> cq.Plane:
    """Plane at (x, y0, z) whose normal is +y; local x = global x, local y = global -z."""
    return cq.Plane(origin=(x, y0, z), xDir=(1, 0, 0), normal=(0, 1, 0))


def n20_section(w: float, h: float, y0: float, length: float, x: float, z: float) -> cq.Shape:
    """Round body Ø w with two flats h apart (flats top and bottom), along +y."""
    return cyl(w, length, (x, y0, z), (0, 1, 0)).intersect(box(x, y0 + length / 2, z, w + 1, length + 1, h))


def spur(teeth: int, tip_d: float, width: float, y0: float, x: float, z: float, depth: float = 0.45) -> cq.Shape:
    """Simple trapezoidal-tooth spur gear along +y."""
    ro, ri = tip_d / 2, tip_d / 2 - depth
    pts = []
    for i in range(teeth):
        a = 2 * math.pi * i / teeth
        da = 2 * math.pi / teeth
        for frac, r in ((0.0, ri), (0.18, ro), (0.42, ro), (0.6, ri)):
            pts.append((r * math.cos(a + frac * da), r * math.sin(a + frac * da)))
    return cq.Workplane(_ax(y0, width, x, z)).polyline(pts).close().extrude(width).val()


def motor(p: Params) -> cq.Shape:
    return union_all(list(motor_parts(p).values()))


def motor_parts(p: Params) -> dict[str, cq.Shape]:
    m, z = p.drivetrain, p.wheels.axle_height
    y_front = m.gearbox_outer_y                 # outboard face of the front plate
    y_fp = y_front - m.front_plate_t            # inboard face of the front plate
    y_rp1 = y_front - m.gearbox_len + m.rear_plate_t  # outboard face of the rear plate
    y_rp0 = y_front - m.gearbox_len             # rear plate inboard face = can front
    y_can0 = y_rp0 - m.can_len                  # can rear = end-cap front
    y_cap0 = y_can0 - m.endcap_len

    out: dict[str, cq.Shape] = {}
    # --- gearbox: two plates, two posts, gear train
    front = box(0, (y_fp + y_front) / 2, z, m.body_w, m.front_plate_t, m.body_h)
    rear = box(0, (y_rp0 + y_rp1) / 2, z, m.body_w, m.rear_plate_t, m.body_h)
    hx, hz = m.mount_hole_offset
    (px, pz), (qx, qz) = m.spindle_p, m.spindle_q
    # holes where the posts, the spindles, the output shaft and the motor pinion pass through the plates
    through = [(s * hx, s * hz, m.post_d) for s in (1, -1)] + [(px, pz, 1.0), (qx, qz, 1.0)]
    for x, dz, d in through:
        front = front.cut(cyl(d, m.front_plate_t + 2, (x, y_fp - 1, z + dz), (0, 1, 0)))
        rear = rear.cut(cyl(d, m.rear_plate_t + 2, (x, y_rp0 - 1, z + dz), (0, 1, 0)))
    front = front.cut(cyl(m.shaft_d, m.front_plate_t + 2, (0, y_fp - 1, z), (0, 1, 0)))
    rear = rear.cut(cyl(3.0, m.rear_plate_t + 2, (0, y_rp0 - 1, z), (0, 1, 0)))
    out["gear_plates"] = union_all([front, rear])
    posts = []
    for s in (1, -1):  # the M1.6 mounting holes are tapped into these posts
        post = cyl(m.post_d, y_front - y_rp0, (s * hx, y_rp0, z + s * hz), (0, 1, 0))
        posts.append(post.cut(cyl(m.mount_hole_d, y_front - y_rp0 + 2, (s * hx, y_rp0 - 1, z + s * hz), (0, 1, 0))))
    out["gear_posts"] = union_all(posts)
    gears = []
    gap0, gap1 = y_rp1, y_fp
    g = gap1 - gap0
    # spindle C (centre): motor pinion in the rear plate, then a gear + pinion pair; output gear at the front
    # (C gear Ø5.2, STL 5.6: with the N20 post spacing a 5.6 gear would cut into the posts)
    gears.append(cyl(3.0, m.rear_plate_t * 0.4, (0, gap0 - 1.5, z), (0, 1, 0)))
    gears.append(spur(26, 5.2, g * 0.45, gap0 + 0.1, 0, z))
    gears.append(spur(10, 3.4, g * 0.3, gap0 + g * 0.55, 0, z))
    # spindle P: long gear spanning the gap, pinion near the rear plate
    gears.append(spur(24, 5.2, g * 0.55, gap0 + g * 0.42, px, z + pz))
    gears.append(spur(10, 3.4, g * 0.38, gap0 + 0.05, px, z + pz))
    # spindle Q: gear behind the front plate, pinion beside it
    gears.append(spur(22, 4.9, g * 0.35, gap0 + 0.05, qx, z + qz))
    gears.append(spur(10, 3.4, g * 0.3, gap0 + g * 0.66, qx, z + qz))
    gears.append(cyl(1.0, gap1 - gap0 + m.rear_plate_t / 2, (0, gap0 - m.rear_plate_t / 2, z), (0, 1, 0)))  # C ends at the shaft
    for sx, sz in ((px, pz), (qx, qz)):
        gears.append(cyl(1.0, g + 2 * m.front_plate_t, (sx, gap0 - m.rear_plate_t / 2, z + sz), (0, 1, 0)))
    out["gears"] = union_all(gears)
    # --- output: bearing boss and D-shaft
    out["boss"] = cyl(m.boss_d, m.boss_len, (0, y_front, z), (0, 1, 0)).cut(cyl(m.shaft_d, m.boss_len + 2, (0, y_front - 1, z), (0, 1, 0)))
    shaft = cyl(m.shaft_d, m.shaft_len + 2, (0, y_front - 2, z), (0, 1, 0))
    flat_z = z + m.shaft_flat - m.shaft_d / 2      # flat on top: 2.5 across
    shaft = shaft.cut(box(0, y_front + m.boss_len + m.shaft_len / 2 + 1, flat_z + m.shaft_d / 2, m.shaft_d + 1, m.shaft_len, m.shaft_d))
    out["shaft"] = shaft
    # --- motor: can with a crimp ring, plastic end cap, rear bearing, two solder tabs
    can = n20_section(m.body_w, m.body_h, y_can0, m.can_len, 0, z)
    groove = cyl(m.body_w + 1, 0.5, (0, y_can0 + 1.2, z), (0, 1, 0)).cut(cyl(m.body_w - 0.5, 0.7, (0, y_can0 + 1.1, z), (0, 1, 0)))
    can = can.cut(groove)
    for s in (1, -1):  # vent slots on the round sides
        can = can.cut(box(s * m.body_w / 2, y_can0 + m.can_len * 0.6, z, 1.0, 2.5, 1.2))
    out["can"] = can
    cap = n20_section(m.body_w - 0.4, m.body_h - 0.4, y_cap0, m.endcap_len, 0, z)
    cap = cap.fuse(cyl(m.endcap_d, 0.8, (0, y_cap0 - 0.8, z), (0, 1, 0)))
    out["end_cap"] = cap
    tabs = []
    for s in (1, -1):
        t = box(s * m.terminal_x, y_cap0 - m.terminal_len / 2, z, m.terminal_w, m.terminal_len, 0.3)
        t = t.cut(cyl(0.8, 1, (s * m.terminal_x, y_cap0 - m.terminal_len * 0.6, z - 0.5), (0, 0, 1)))
        tabs.append(t)
    out["terminals"] = union_all(tabs)
    # --- optional Hall encoder (DCGM-N20-12V-EN-200RPM upgrade)
    if m.encoder:
        y_mag = y_cap0 - 0.8 - m.encoder_gap
        out["encoder_magnet"] = cyl(m.encoder_disc_d, 1.2, (0, y_mag - 1.2, z), (0, 1, 0))
        y_pcb = y_mag - 1.2 - 0.6
        # the board is 18.5 long across the flats; the overhang (with the connector) points up (encoder_side=+1)
        oz = (m.encoder_width - m.body_h) / 2 * m.encoder_side
        pcb = box(0, y_pcb - 0.5, z + oz, m.body_w, 1.0, m.encoder_width)
        conn = box(0, y_pcb - 1.0 - 2.5, z + oz + m.encoder_side * (m.encoder_width / 2 - 2.25), 10.5, 5.0, 4.5)
        out["encoder_pcb"] = pcb
        out["encoder_connector"] = conn
        out["terminals"] = out["terminals"].cut(box(0, y_pcb, z, 30, 4, 30))
    return out


MOTOR_COLORS = {
    "gear_plates": (0.80, 0.80, 0.82, 1.0), "gear_posts": (0.70, 0.70, 0.72, 1.0), "gears": (0.85, 0.72, 0.35, 1.0),
    "boss": (0.80, 0.80, 0.82, 1.0), "shaft": (0.88, 0.88, 0.90, 1.0), "can": (0.72, 0.73, 0.75, 1.0),
    "end_cap": (0.10, 0.10, 0.10, 1.0), "terminals": (0.85, 0.70, 0.30, 1.0), "encoder_magnet": (0.25, 0.25, 0.28, 1.0),
    "encoder_pcb": (0.10, 0.35, 0.18, 1.0), "encoder_connector": (0.95, 0.95, 0.92, 1.0),
}


def motor_clamp(p: Params) -> cq.Shape:
    """U strap over the motor can. Full length inside the tub; the outboard 0.5 mm is only as wide as the wall's
    motor window, which it passes into (STL: 14.6 wide beyond the wall's inside face)."""
    m, c, pt = p.drivetrain, p.chassis, p.plate_top
    z_top_motor = p.wheels.axle_height + m.body_h / 2
    y0, y1 = m.clamp_inner_y, m.clamp_inner_y + m.clamp_w
    y_wall = c.tub_width / 2 - c.t                      # inside face of the wall
    a0 = c.wall_tab[0]                                  # half-width of the motor window
    inner = box(0, (y0 + y_wall) / 2, pt + m.clamp_h / 2, m.clamp_len, y_wall - y0, m.clamp_h)
    lip = box(0, (y_wall + y1) / 2, pt + m.clamp_h / 2, 2 * a0 - 0.1, y1 - y_wall, m.clamp_h)
    outer = inner.fuse(lip)
    channel = box(0, (y0 + y1) / 2, (pt - 1 + z_top_motor + 0.2) / 2, m.body_w + 0.4, y1 - y0 + 2, z_top_motor + 0.2 - (pt - 1))
    clamp = outer.cut(channel)
    yh = min((y for _, y, _ in c.plate_holes if y0 + 1.2 < y < y_wall - 1.2), default=(y0 + y_wall) / 2)
    for dx in sorted({dx for dx, _, _ in c.plate_holes}):  # screws into the bottom-plate holes
        clamp = clamp.cut(cyl(2.2, m.clamp_h + 2, (dx, yh, pt - 1), (0, 0, 1)))
    return clamp.clean()
