"""Generic AS7341 spectral breakout (the owned board), in its own board frame. Dimensions: params.AS7341Board.

Frame: origin at the mounting hole's centre on the sensor face, +z out of the sensor face, +y towards the sensor
edge. The PCB fills z -pcb_t..0; headers, back parts and the Dupont plug hang below it.
"""

from __future__ import annotations

import cadquery as cq

from .geom import box, cyl, union_all
from .params import AS7341Board, Params

PCB = (0.10, 0.20, 0.55, 1.0)       # blue solder mask
CHIP = (0.22, 0.22, 0.24, 1.0)
LED = (0.95, 0.93, 0.80, 1.0)
HEADER = (0.08, 0.08, 0.08, 1.0)
PIN = (0.85, 0.70, 0.25, 1.0)
SOLDER = (0.78, 0.78, 0.80, 1.0)
PART = (0.30, 0.25, 0.20, 1.0)


def hole_centre(b: AS7341Board) -> tuple[float, float]:
    """Mounting hole centre from the board centre."""
    return b.hole_x, -b.size[1] / 2 + b.hole_from_header_edge


def pin_positions(b: AS7341Board) -> dict[str, tuple[float, float]]:
    """Pin centres from the board centre, seen from the sensor face."""
    y_row = -b.size[1] / 2 + b.row_from_header_edge
    out = {n: (b.row_x + (i - 1.5) * b.pitch, y_row) for i, n in enumerate(("SDA", "SCL", "VCC", "GND"))}
    y0 = -b.size[1] / 2 + b.side_from_header_edge
    out |= {n: (b.side_x, y0 + i * b.pitch) for i, n in enumerate(("GPIO", "INT"))}  # order in the column ⚠️
    return out


def _header(b: AS7341Board, pins: list[tuple[float, float]], along_x: bool) -> tuple[cq.Shape, cq.Shape, cq.Shape]:
    """Plastic body on the back, pins through, solder cones on the sensor face."""
    n = len(pins)
    cx = sum(p[0] for p in pins) / n
    cy = sum(p[1] for p in pins) / n
    lx, ly = (b.pitch * n, b.pitch) if along_x else (b.pitch, b.pitch * n)
    z_body = -b.pcb_t - b.header_body_h / 2
    body = box(cx, cy, z_body, lx, ly, b.header_body_h)
    s, length, stub = b.pin
    z_lo = -b.pcb_t - b.header_body_h - length
    pin = union_all(box(x, y, (z_lo + stub) / 2, s, s, stub - z_lo) for x, y in pins)
    solder = union_all(cq.Solid.makeCone(b.solder_d / 2, s / 2, stub * 0.8, cq.Vector(x, y, 0), cq.Vector(0, 0, 1))
                       for x, y in pins)
    return body, pin, solder


def board_parts(p: Params) -> dict[str, tuple[cq.Shape, tuple]]:
    b = p.as7341
    w, h = b.size
    hx, hy = hole_centre(b)
    pcb = (cq.Workplane("XY").workplane(offset=-b.pcb_t).rect(w, h).extrude(b.pcb_t)
           .edges("|Z").fillet(b.corner_r).val())
    pcb = pcb.cut(cyl(b.hole_d, b.pcb_t + 2, (hx, hy, -b.pcb_t - 1), (0, 0, 1)))

    y_chip = h / 2 - b.chip_from_top
    cw, cl, ch = b.chip
    lw, ll, lh = b.led
    parts: dict[str, tuple[cq.Shape, tuple]] = {
        "as7341_pcb": (pcb, PCB),
        "as7341_chip": (box(0.0, y_chip, ch / 2, cw, cl, ch), CHIP),
        "as7341_leds": (union_all(box(sx * b.led_dx, y_chip, lh / 2, lw, ll, lh) for sx in (-1, 1)), LED),
    }

    pins = pin_positions(b)
    row = [pins[n] for n in ("SDA", "SCL", "VCC", "GND")]
    side = [pins[n] for n in ("GPIO", "INT")]
    bodies, metal, solder = zip(_header(b, row, True), _header(b, side, False), strict=True)
    parts["as7341_headers"] = (union_all(bodies), HEADER)
    parts["as7341_pins"] = (union_all(metal), PIN)
    parts["as7341_solder"] = (union_all(solder), SOLDER)

    parts["as7341_back_parts"] = (union_all(box(x, y, -b.pcb_t - ph / 2, lx, ly, ph)
                                            for _, x, y, lx, ly, ph in b.back_parts), PART)

    if b.plug:
        cx = sum(x for x, _ in row) / len(row)
        z_top = -b.pcb_t - b.header_body_h
        parts["as7341_dupont"] = (box(cx, row[0][1], z_top - b.plug_h / 2, b.pitch * len(row), b.pitch, b.plug_h),
                                  HEADER)

    # board frame: origin at the hole
    return {k: (s.translate(cq.Vector(-hx, -hy, 0)), c) for k, (s, c) in parts.items()}


def envelope(p: Params) -> dict[str, float]:
    """Bounding box of the board in its frame (with the plug when drawn), and the keep-outs a mount needs."""
    shapes = [s for s, _ in board_parts(p).values()]
    bb = union_all(shapes).BoundingBox()
    b = p.as7341
    hx, hy = hole_centre(b)
    return {
        "xmin": round(bb.xmin, 2), "xmax": round(bb.xmax, 2),
        "ymin": round(bb.ymin, 2), "ymax": round(bb.ymax, 2),
        "zmin": round(bb.zmin, 2), "zmax": round(bb.zmax, 2),
        "sensor_face_above_pcb": round(max(b.chip[2], b.led[2], b.pin[2]), 2),
        "chip_from_hole": [0.0 - hx, round(b.size[1] / 2 - b.chip_from_top - hy, 2)],
    }
