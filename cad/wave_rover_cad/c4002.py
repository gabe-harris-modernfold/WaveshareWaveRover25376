"""DFRobot Fermion C4002 mmWave presence sensor (SEN0691), the owned board, in its own board frame.
Dimensions: params.C4002Board (measured off DFRobot's to-scale pinout render; no dimension drawing is published).

Frame: origin at the board centre on the antenna face, +z out of it (the way the radar looks), +y away from the header
edge (header at -y). Looking at the antenna face with the header at the bottom: VIN, GND, RX, TX, OUT from -x to +x.
The PCB fills z -pcb_t..0; the header body sits on the face params.c4002.header names, the back keep-out hangs below.
"""

from __future__ import annotations

import cadquery as cq

from .geom import box, cyl, union_all
from .params import C4002Board, Params

PCB = (0.06, 0.06, 0.07, 1.0)       # black solder mask (render)
PANEL = (0.90, 0.89, 0.84, 1.0)     # light antenna keep-out panels
PATCH = (0.85, 0.68, 0.25, 1.0)     # gold patches and plated rings
LED = (0.85, 0.10, 0.10, 1.0)
PART = (0.45, 0.45, 0.47, 1.0)
HEADER = (0.08, 0.08, 0.08, 1.0)
PIN = (0.85, 0.70, 0.25, 1.0)
SOLDER = (0.78, 0.78, 0.80, 1.0)
KEEPOUT = (0.30, 0.55, 0.85, 0.45)  # translucent: a ⚠️ guess, not a part


def hole_centres(b: C4002Board) -> list[tuple[float, float]]:
    """Mounting hole centres from the origin: the two corners at the header edge."""
    y = -b.size[1] / 2 + b.hole_from_header_edge
    return [(-b.hole_x, y), (b.hole_x, y)]


def pin_positions(b: C4002Board) -> dict[str, tuple[float, float]]:
    """Header pin centres from the origin, seen from the antenna face (VIN at -x)."""
    n = len(b.pins)
    y = -b.size[1] / 2 + b.row_from_header_edge
    return {name: ((i - (n - 1) / 2) * b.pitch, y) for i, name in enumerate(b.pins)}


def antenna_centres(b: C4002Board) -> dict[str, tuple[float, float]]:
    """Patch centres from the origin: where the beam leaves the board."""
    return {k: ((x0 + x1) / 2, (y0 + y1) / 2) for k, (x0, x1, y0, y1) in (("tx", b.tx_patch), ("rx", b.rx_patch))}


def _rect(r: tuple[float, float, float, float], z0: float, h: float) -> cq.Shape:
    x0, x1, y0, y1 = r
    return box((x0 + x1) / 2, (y0 + y1) / 2, z0 + h / 2, x1 - x0, y1 - y0, h)


def _ring(d: float, hole: float, x: float, y: float, b: C4002Board) -> list[cq.Shape]:
    """Plated ring on both faces round a through hole."""
    return [cyl(d, 0.03, (x, y, z0), (0, 0, 1)).cut(cyl(hole, 1, (x, y, z0 - 0.5), (0, 0, 1)))
            for z0 in (0.0, -b.pcb_t - 0.03)]


def board_parts(p: Params) -> dict[str, tuple[cq.Shape, tuple]]:
    b = p.c4002
    w, h = b.size
    pcb = (cq.Workplane("XY").workplane(offset=-b.pcb_t).rect(w, h).extrude(b.pcb_t)
           .edges("|Z").fillet(b.corner_r).val())
    rings: list[cq.Shape] = []
    for x, y in hole_centres(b):
        pcb = pcb.cut(cyl(b.hole_d, b.pcb_t + 2, (x, y, -b.pcb_t - 1), (0, 0, 1)))
        rings += _ring(b.ring_d, b.hole_d, x, y, b)
    pins = pin_positions(b)
    for x, y in pins.values():
        pcb = pcb.cut(cyl(b.pin_hole_d, b.pcb_t + 2, (x, y, -b.pcb_t - 1), (0, 0, 1)))
        rings += _ring(b.pad_d, b.pin_hole_d, x, y, b)

    parts: dict[str, tuple[cq.Shape, tuple]] = {
        "c4002_pcb": (pcb, PCB),
        "c4002_rings": (union_all(rings), PATCH),
        "c4002_antenna_panels": (union_all([_rect(b.tx_panel, 0.0, 0.02), _rect(b.rx_panel, 0.0, 0.02)]), PANEL),
        "c4002_patches": (union_all([_rect(b.tx_patch, 0.02, 0.03), _rect(b.rx_patch, 0.02, 0.03)]), PATCH),
    }
    leds = [box(x, y, ph / 2, lx, ly, ph) for n, x, y, lx, ly, ph in b.front_parts if n.startswith("led")]
    others = [box(x, y, ph / 2, lx, ly, ph) for n, x, y, lx, ly, ph in b.front_parts if not n.startswith("led")]
    parts["c4002_leds"] = (union_all(leds), LED)
    parts["c4002_front_parts"] = (union_all(others), PART)

    if b.header in ("back", "front"):
        # body on the chosen face, long pins out past it, short stubs and solder cones on the other face
        s, length, stub = b.pin
        up = 1 if b.header == "front" else -1
        face = 0.0 if up > 0 else -b.pcb_t                  # face the body sits on
        far = -b.pcb_t if up > 0 else 0.0                   # face the stubs come through
        cx = sum(x for x, _ in pins.values()) / len(pins)
        ry = next(iter(pins.values()))[1]
        body = box(cx, ry, face + up * b.header_body_h / 2, b.pitch * len(pins), b.pitch, b.header_body_h)
        z_tip = face + up * (b.header_body_h + length)
        z_stub = far - up * stub
        metal = union_all(box(x, y, (z_tip + z_stub) / 2, s, s, abs(z_tip - z_stub)) for x, y in pins.values())
        solder = union_all(cq.Solid.makeCone(b.solder_d / 2, s / 2, stub * 0.8, cq.Vector(x, y, far),
                                             cq.Vector(0, 0, -up)) for x, y in pins.values())
        parts["c4002_header"] = (body, HEADER)
        parts["c4002_pins"] = (metal, PIN)
        parts["c4002_solder"] = (solder, SOLDER)
        if b.plug:
            z0 = face + up * b.header_body_h
            parts["c4002_dupont"] = (box(cx, ry, z0 + up * b.plug_h / 2, b.pitch * len(pins), b.pitch, b.plug_h),
                                     HEADER)

    x0, x1, y0, y1, kh = b.back_keepout
    parts["c4002_back_keepout"] = (_rect((x0, x1, y0, y1), -b.pcb_t - kh, kh), KEEPOUT)
    return parts


def envelope(p: Params) -> dict:
    """Bounding box of the module in its frame (with the header and plug when drawn), and what a mount needs."""
    bb = union_all(s for s, _ in board_parts(p).values()).BoundingBox()
    b = p.c4002
    return {
        "xmin": round(bb.xmin, 2), "xmax": round(bb.xmax, 2),
        "ymin": round(bb.ymin, 2), "ymax": round(bb.ymax, 2),
        "zmin": round(bb.zmin, 2), "zmax": round(bb.zmax, 2),
        "hole_spacing_x": round(2 * b.hole_x, 2),
        "antenna_face_parts_h": round(max(ph for *_, ph in b.front_parts), 2),
        "back_clearance": round(-bb.zmin - b.pcb_t, 2),
    }
