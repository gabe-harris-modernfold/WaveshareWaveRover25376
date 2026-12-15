"""Driver board, UPS module, 40-pin header, rear panel (antenna, switch, jack, LEDs), optional Pi Zero 2 W."""

from __future__ import annotations

import functools
import math

import cadquery as cq

from .chassis import rear_panel_point
from .geom import box, cyl, plane_hole, union_all
from .params import REPO_ROOT, Params


@functools.lru_cache(maxsize=4)
def _step(path: str) -> cq.Shape | None:
    f = REPO_ROOT / path
    if not f.exists() or f.stat().st_size < 1000:  # missing, or a Git LFS pointer file
        return None
    return cq.importers.importStep(str(f)).val()


def board_pattern_centre(p: Params) -> tuple[float, float]:
    xs = [h[0] for h in p.chassis.deck_csk_holes[:4]]
    ys = [h[1] for h in p.chassis.deck_csk_holes[:4]]
    return (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2


def driver_board(p: Params) -> tuple[cq.Shape, bool]:
    """General Driver for Robots, components facing down, non-component face at deck_underside - standoff."""
    e = p.electronics
    z_face = p.deck_underside - e.board_standoff
    cx, cy = board_pattern_centre(p)
    vendor = _step(e.driver_board_step) if e.use_vendor_step else None
    if vendor is not None:
        # STEP frame: PCB 0..65 × 0..65, z -0.41..0, components +z, holes at (3.5|52.5, 3.5|61.5).
        # Turn it over (180° about the (1,-1,0) axis: x -> -y, y -> -x, z -> -z) and put the hole-pattern
        # centre (28, 32.5) on the deck pattern centre.
        t = cq.Vector(cx + 32.5, cy + 28.0, z_face - 0.41)
        return vendor.rotate((0, 0, 0), (1, -1, 0), 180).translate(t), True
    s, m = e.board_size, e.board_hole_margin
    # header-side margin is the wide one: holes span 49 (y) × 58 (x)
    bx = cx  # 58 pitch along x, margins 3.5 both ends
    by = cy - (s / 2 - m - 24.5)  # 3.5 on one side, 12.5 on the header side (-y)
    pcb = box(bx, by, z_face - e.board_t / 2, s, s, e.board_t)
    # the header-side edge passes the side wall's inside face only through the wall window: outside it the vendor
    # PCB is cut back to |y| 35.8 (vendor STEP: full edge from window start + 2.57 to window end - 2.55)
    wx0, wx1 = p.chassis.wall_window[:2]
    y_cut = by - s / 2 + 1.2
    for xa, xb in ((bx - s / 2 - 1, wx0 + 2.57), (wx1 - 2.55, bx + s / 2 + 1)):
        pcb = pcb.cut(box((xa + xb) / 2, (by - s / 2 - 1 + y_cut) / 2, z_face - e.board_t / 2, xb - xa, y_cut - by + s / 2 + 1, e.board_t + 2))
    for x, y, _, _ in p.chassis.deck_csk_holes[:4]:
        pcb = pcb.cut(cyl(3.0, e.board_t + 2, (x, y, z_face - e.board_t - 1), (0, 0, 1)))
    esp32 = box(bx + 5, by + 8, z_face - e.board_t - 1.6, 25.5, 18, 3.2)
    return union_all([pcb, esp32]), False


def gpio_header(p: Params) -> cq.Shape:
    """Female 2×20 header (14 mm, up through the deck slot) on the board's male header.

    With the vendor board STEP the male pins and their 1.1 mm plastic base are part of the board, so the female
    header starts on that base and has a through hole at each vendor pin."""
    e, c = p.electronics, p.chassis
    z_face = p.deck_underside - e.board_standoff
    hx, hy, hl, hw = c.header_slot
    board, vendor = driver_board(p)
    z0 = z_face
    pins = [(hx - 24.13 + i * 2.54, hy - 1.27 + j * 2.54) for i in range(20) for j in range(2)]
    if vendor:
        found = []
        for s in board.Solids():
            bb = s.BoundingBox()
            if bb.xlen < 1.3 and bb.ylen < 1.3 and bb.zlen > 8 and abs(bb.center.x - hx) < 27 and abs(bb.center.y - hy) < 4:
                found.append((bb.center.x, bb.center.y))
        if found:
            pins = found
            z0 = z_face + 1.1
    body = box(hx, hy, (z0 + z_face + e.header_height) / 2, 50.8, 5.08, z_face + e.header_height - z0)
    for x, y in pins:
        body = body.cut(box(x, y, z_face + e.header_height / 2, 1.3, 1.3, e.header_height + 4))
    return body.clean()


def ups_module(p: Params) -> tuple[cq.Shape, bool]:
    """UPS Module 3S with 3 × 18650, cells down, on an insulating sheet on the bottom plate (⚠️ position)."""
    e = p.electronics
    z_top = p.plate_top + e.ups_insulator + e.ups_cell_drop
    vendor = _step(e.ups_step) if e.use_vendor_step else None
    if vendor is not None:
        # STEP frame: centred, long side along y; its lowest point (the cell holder) goes on the insulator
        zmin = vendor.BoundingBox().zmin
        return vendor.rotate((0, 0, 0), (0, 0, 1), 90).translate((e.ups_x, 0, p.plate_top + e.ups_insulator - zmin)), True
    lx, ly = e.ups_size
    pcb = box(e.ups_x, 0, z_top - 0.8, lx, ly, 1.6)
    holder = box(e.ups_x, 0, z_top - 1.6 - (e.ups_cell_drop - 1.6) / 2, 77, 58, e.ups_cell_drop - 1.6)
    cells = [cyl(18.4, 65, (e.ups_x - 32.5, y, z_top - 1.6 - 10), (1, 0, 0)) for y in (-19, 0, 19)]
    return union_all([pcb, holder, *cells]), False


def insulator(p: Params) -> cq.Shape:
    """Insulating sheet on the bottom plate, cut to the clear length between the motor clamps."""
    e = p.electronics
    lx, ly = e.ups_size
    clear = p.wheels.wheelbase - p.drivetrain.clamp_len - 0.4
    return box(e.ups_x, 0, p.plate_top + e.ups_insulator / 2, min(lx - 10, clear), ly, e.ups_insulator)


def rear_items(p: Params) -> dict[str, cq.Shape]:
    """Panel parts: a body through the hole (0.1 mm clearance, D-shaped where the hole is), a 1 mm flange on the
    outside face and the part sticking out."""
    e, c = p.electronics, p.chassis
    holes = {round(y, 2): (d, flat) for y, d, flat in c.rear_holes}
    out = {}
    for y, h, name in e.rear_items:
        d, flat = holes[round(y, 2)]
        pt, n, u, v = rear_panel_point(p, y)
        shank = plane_hole(d - 0.2, pt - n * 3.0, u, v, max(flat - 0.1, 0.0), depth=2.99)
        flange = cyl(d + 2.0, 1.0, pt + n * 0.01, n)
        body = cyl(d * 0.8, h, pt + n * 1.0, n)
        out[name] = union_all([shank, flange, body])
    return out


def antenna(p: Params) -> cq.Shape:
    e = p.electronics
    pt, ns, u, v = rear_panel_point(p, e.antenna_y)
    a = math.radians(e.antenna_tilt)
    n = cq.Vector(-math.sin(a), 0, math.cos(a))
    hole = {round(y, 2): (d, flat) for y, d, flat in p.chassis.rear_holes}[round(e.antenna_y, 2)]
    # SMA bulkhead: D-shaped thread through the hole, nut on the outside (lifted 0.2 so the 1.8° tilt clears the face)
    shank = plane_hole(hole[0] - 0.2, pt - ns * 3.0, u, v, max(hole[1] - 0.1, 0.0), depth=2.99)
    pt = pt + n * 0.2
    base = union_all([shank, cyl(e.antenna_base_d, e.antenna_base_h, pt, n)])
    tip = pt + n * (e.antenna_base_h + e.antenna_len)
    rod = cyl(e.antenna_d, e.antenna_len, pt + n * e.antenna_base_h, n)
    cap = cq.Solid.makeSphere(e.antenna_d / 2, tip)
    return union_all([base, rod, cap])


def pi_zero(p: Params) -> cq.Shape:
    """Raspberry Pi Zero 2 W (65 × 30), upside down on the driver board's 40-pin header (⚠️ gap)."""
    e, c = p.electronics, p.chassis
    hx, hy, _, _ = c.header_slot
    z_header_top = p.deck_underside - e.board_standoff + e.header_height
    z_pcb = z_header_top + p.payload.pi_zero_gap
    # Pi header row centre is 3.5 mm from the long edge; the board extends toward +y (deck centre)
    cy = hy - 3.5 + 15.0
    pcb = box(hx, cy, z_pcb + 0.5, 65, 30, 1.0)
    for sx in (1, -1):
        for sy in (1, -1):
            pcb = pcb.cut(cyl(2.75, 3, (hx + sx * 29, cy + sy * 11.5, z_pcb - 1), (0, 0, 1)))
    soc = box(hx, cy, z_pcb - 0.6, 15, 15, 1.2)          # RP3A0 package, on the (now lower) top side
    return union_all([pcb, soc])
