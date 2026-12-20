"""Generic GY-AMG8833 thermal IR breakout (the owned board), in its own board frame. Dimensions: params.AMG8833Board.

Frame: origin midway between the two mounting holes, on the sensor face, +z out of the sensor face, +y towards the
hole edge. The PCB fills z -pcb_t..0; headers, back parts and the Dupont housings hang below it.
"""

from __future__ import annotations

import cadquery as cq

from .geom import box, cyl, union_all
from .params import AMG8833Board, Params

PCB = (0.07, 0.07, 0.10, 1.0)       # black solder mask (owner photos)
CAN = (0.78, 0.74, 0.62, 1.0)       # nickel-plated can
LENS = (0.35, 0.33, 0.40, 1.0)      # silicon lens window
HEADER = (0.08, 0.08, 0.08, 1.0)
PIN = (0.85, 0.70, 0.25, 1.0)
SOLDER = (0.78, 0.78, 0.80, 1.0)
PART = (0.30, 0.25, 0.20, 1.0)


def hole_centres(b: AMG8833Board) -> list[tuple[float, float]]:
    """Mounting hole centres from the board centre, seen from the sensor face (left, right)."""
    x = b.size[0] / 2 - b.hole_from_side
    y = b.size[1] / 2 - b.hole_from_top
    return [(-x, y), (x, y)]


def origin(b: AMG8833Board) -> tuple[float, float]:
    """Board-frame origin (midway between the holes) from the board centre."""
    return 0.0, b.size[1] / 2 - b.hole_from_top


def pin_positions(b: AMG8833Board) -> dict[str, tuple[float, float]]:
    """Pin centres from the board centre, seen from the sensor face."""
    y = -b.size[1] / 2 + b.row_from_header_edge
    n = len(b.pins_order)
    return {name: ((i - (n - 1) / 2) * b.pitch, y) for i, name in enumerate(b.pins_order)}


def can_centre(b: AMG8833Board) -> tuple[float, float]:
    return b.can_x, b.size[1] / 2 - b.can_from_top - b.can[1] / 2


def lens_centre(b: AMG8833Board) -> tuple[float, float]:
    return b.can_x, b.size[1] / 2 - b.can_from_top - b.lens_from_can_end


def _rounded(w: float, h: float, z0: float, t: float, r: float) -> cq.Shape:
    return cq.Workplane("XY").workplane(offset=z0).rect(w, h).extrude(t).edges("|Z").fillet(r).val()


def _header(b: AMG8833Board, pins: list[tuple[float, float]]) -> tuple[cq.Shape, cq.Shape, cq.Shape]:
    """Plastic body on the back, pins through, solder cones on the sensor face."""
    cx = sum(p[0] for p in pins) / len(pins)
    body = box(cx, pins[0][1], -b.pcb_t - b.header_body_h / 2, b.pitch * len(pins), b.pitch, b.header_body_h)
    s, length, stub = b.pin
    z_lo = -b.pcb_t - b.header_body_h - length
    pin = union_all(box(x, y, (z_lo + stub) / 2, s, s, stub - z_lo) for x, y in pins)
    solder = union_all(cq.Solid.makeCone(b.solder_d / 2, s / 2, stub * 0.8, cq.Vector(x, y, 0), cq.Vector(0, 0, 1))
                       for x, y in pins)
    return body, pin, solder


def board_parts(p: Params) -> dict[str, tuple[cq.Shape, tuple]]:
    b = p.amg8833
    w, h = b.size
    pcb = _rounded(w, h, -b.pcb_t, b.pcb_t, b.corner_r)
    for hx, hy in hole_centres(b):
        pcb = pcb.cut(cyl(b.hole_d, b.pcb_t + 2, (hx, hy, -b.pcb_t - 1), (0, 0, 1)))

    cx, cy = can_centre(b)
    cw, cl, ch = b.can
    base = _rounded(cw, cl, 0.0, b.can_base_h, 0.4)
    cap = _rounded(*b.can_cap, b.can_base_h, ch - b.can_base_h, 1.0)
    lx, ly = lens_centre(b)
    lens = box(lx, ly, ch + 0.025, *b.lens, 0.05)
    parts: dict[str, tuple[cq.Shape, tuple]] = {
        "amg8833_pcb": (pcb, PCB),
        "amg8833_can": (base.fuse(cap).translate(cq.Vector(cx, cy, 0)), CAN),
        "amg8833_lens": (lens, LENS),
    }

    pins = pin_positions(b)
    row = [pins[n] for n in b.pins_order]
    body, metal, solder = _header(b, row)
    parts["amg8833_header"] = (body, HEADER)
    parts["amg8833_pins"] = (metal, PIN)
    parts["amg8833_solder"] = (solder, SOLDER)

    parts["amg8833_back_parts"] = (union_all(box(x, y, -b.pcb_t - ph / 2, lx, ly, ph)
                                             for _, x, y, lx, ly, ph in b.back_parts), PART)

    if b.plug and b.plugged:
        z_top = -b.pcb_t - b.header_body_h
        gap = 0.1   # single housings, drawn apart so they read as separate plugs
        parts["amg8833_dupont"] = (union_all(box(*pins[n], z_top - b.plug_h / 2, b.pitch - gap, b.pitch - gap, b.plug_h)
                                             for n in b.plugged), HEADER)

    ox, oy = origin(b)
    return {k: (s.translate(cq.Vector(-ox, -oy, 0)), c) for k, (s, c) in parts.items()}


def envelope(p: Params) -> dict:
    """Bounding box of the board in its frame (with the plugs when drawn), and what a mount needs."""
    bb = union_all(s for s, _ in board_parts(p).values()).BoundingBox()
    b = p.amg8833
    ox, oy = origin(b)
    lx, ly = lens_centre(b)
    return {
        "xmin": round(bb.xmin, 2), "xmax": round(bb.xmax, 2),
        "ymin": round(bb.ymin, 2), "ymax": round(bb.ymax, 2),
        "zmin": round(bb.zmin, 2), "zmax": round(bb.zmax, 2),
        "sensor_face_above_pcb": b.can[2],
        "hole_spacing": round(b.size[0] - 2 * b.hole_from_side, 2),
        "lens_from_origin": [round(lx - ox, 2), round(ly - oy, 2)],
    }
