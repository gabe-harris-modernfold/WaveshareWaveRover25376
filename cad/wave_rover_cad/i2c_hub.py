"""Generic "I2C Expansion Board" (1 in, 10 out passive splitter), the owned board, in its own board frame.
Dimensions: params.I2CHubBoard.

Frame: origin at the board centre on the header face, +z out of it, +y away from the input header (input at -y).
Looking at the header face with the input header at the bottom: GND VCC SCL SDA from -x to +x. The PCB fills
z -pcb_t..0; the port headers, Dupont housings and the right-angle input header stand on the header face, the solder
tails hang below the back.
"""

from __future__ import annotations

import cadquery as cq

from .geom import box, cyl, union_all
from .params import I2CHubBoard, Params

PCB = (0.10, 0.22, 0.58, 1.0)       # blue solder mask (owner photos)
RING = (0.80, 0.80, 0.82, 1.0)      # tinned hole rings
HEADER = (0.08, 0.08, 0.08, 1.0)
PIN = (0.85, 0.70, 0.25, 1.0)
SOLDER = (0.78, 0.78, 0.80, 1.0)


def hole_centres(b: I2CHubBoard) -> list[tuple[float, float]]:
    """Mounting hole centres from the origin (board centre): one per corner."""
    c = b.hole_edge + b.hole_d / 2
    x, y = b.size[0] / 2 - c, b.size[1] / 2 - c
    return [(-x, -y), (x, -y), (-x, y), (x, y)]


def _col_x(b: I2CHubBoard) -> list[float]:
    n = len(b.pins_order)
    return [(i - (n - 1) / 2) * b.pitch for i in range(n)]


def row_y(b: I2CHubBoard) -> dict[str, float]:
    """Row centre lines from the origin: 'in' and ports '1'..'N' (port 1 next to the input). The span from the input
    row to the far port row is centred on the board."""
    span = (b.ports - 1 + b.input_gap) * b.pitch
    y_in = -span / 2
    rows = {"in": y_in}
    for k in range(1, b.ports + 1):
        rows[str(k)] = y_in + (b.input_gap + k - 1) * b.pitch
    return rows


def pin_positions(b: I2CHubBoard) -> dict[str, dict[str, tuple[float, float]]]:
    """Through-hole centres per row: {'in': {'GND': (x, y), ...}, '1': {...}, ...}."""
    xs = _col_x(b)
    return {r: {n: (x, y) for n, x in zip(b.pins_order, xs)} for r, y in row_y(b).items()}


def _rounded(w: float, h: float, z0: float, t: float, r: float) -> cq.Shape:
    return cq.Workplane("XY").workplane(offset=z0).rect(w, h).extrude(t).edges("|Z").fillet(r).val()


def _solder(b: I2CHubBoard, pts: list[tuple[float, float]]) -> cq.Shape:
    s, _, tail = b.pin
    z = -b.pcb_t
    return union_all(cq.Solid.makeCone(b.solder_d / 2, s / 2, tail * 0.8, cq.Vector(x, y, z), cq.Vector(0, 0, -1))
                     for x, y in pts)


def board_parts(p: Params) -> dict[str, tuple[cq.Shape, tuple]]:
    b = p.i2c_hub
    w, h = b.size
    pcb = _rounded(w, h, -b.pcb_t, b.pcb_t, b.corner_r)
    rings = []
    for hx, hy in hole_centres(b):
        pcb = pcb.cut(cyl(b.hole_d, b.pcb_t + 2, (hx, hy, -b.pcb_t - 1), (0, 0, 1)))
        for z0 in (0.0, -b.pcb_t - 0.03):
            ring = cyl(b.ring_d, 0.03, (hx, hy, z0), (0, 0, 1)).cut(cyl(b.hole_d, 1, (hx, hy, z0 - 0.5), (0, 0, 1)))
            rings.append(ring)
    parts: dict[str, tuple[cq.Shape, tuple]] = {"i2c_hub_pcb": (pcb, PCB), "i2c_hub_rings": (union_all(rings), RING)}

    s, above, tail = b.pin
    pins = pin_positions(b)
    xs = _col_x(b)
    width = b.pitch * len(xs)

    # ports: straight male headers, one body per row (the photos show no gaps between rows: drawn as one strip each)
    port_rows = [str(k) for k in range(1, b.ports + 1)]
    ys = [row_y(b)[r] for r in port_rows]
    y_mid = (ys[0] + ys[-1]) / 2
    body = box(0.0, y_mid, b.header_body_h / 2, width, b.pitch * b.ports, b.header_body_h)
    z_top = b.header_body_h + above
    metal = [box(x, y, (z_top - b.pcb_t - tail) / 2, s, s, z_top + b.pcb_t + tail)
             for r in port_rows for x, y in pins[r].values()]

    # input: right-angle header, vertical legs from the back up to the bend, horizontal legs out past the -y edge
    y_in = row_y(b)["in"]
    d_in, depth = b.ra_body
    y_body_in, y_body_out = y_in - d_in, y_in - d_in - depth
    z_bend = b.ra_pin_z
    ra_body = box(0.0, (y_body_in + y_body_out) / 2, b.pitch / 2, width, depth, b.pitch)
    y_tip = y_body_out - b.ra_pin_out
    for x in xs:
        metal.append(box(x, y_in, (z_bend + s / 2 - b.pcb_t - tail) / 2, s, s, z_bend + s / 2 + b.pcb_t + tail))
        metal.append(box(x, (y_in + s / 2 + y_tip) / 2, z_bend, s, y_in + s / 2 - y_tip, s))

    parts["i2c_hub_headers"] = (union_all([body, ra_body]), HEADER)
    parts["i2c_hub_pins"] = (union_all(metal), PIN)
    parts["i2c_hub_solder"] = (_solder(b, [xy for r in pins.values() for xy in r.values()]), SOLDER)

    if b.plug and b.plugged:
        gap = 0.1   # housings drawn apart so they read as separate plugs
        parts["i2c_hub_dupont"] = (union_all(
            box(0.0, row_y(b)[str(k)], b.header_body_h + b.plug_h / 2, width - gap, b.pitch - gap, b.plug_h)
            for k in b.plugged), HEADER)
    if b.plug and b.input_plug:
        # housing slid onto the horizontal pins, from the body's outer face outwards (-y)
        parts["i2c_hub_input_plug"] = (box(0.0, y_body_out - b.plug_h / 2, z_bend, width - 0.1, b.plug_h, b.pitch - 0.1),
                                       HEADER)
    return parts


def port_devices(b: I2CHubBoard) -> dict[str, str]:
    """Device on each plugged port, port numbers counted from the input end."""
    return {str(k): name for k, name in zip(b.plugged, b.port_devices)}


def envelope(p: Params) -> dict:
    """Bounding box of the board in its frame (with the plugs when drawn), and what a mount needs."""
    bb = union_all(s for s, _ in board_parts(p).values()).BoundingBox()
    b = p.i2c_hub
    hc = hole_centres(b)
    return {
        "xmin": round(bb.xmin, 2), "xmax": round(bb.xmax, 2),
        "ymin": round(bb.ymin, 2), "ymax": round(bb.ymax, 2),
        "zmin": round(bb.zmin, 2), "zmax": round(bb.zmax, 2),
        "hole_spacing_xy": [round(hc[3][0] - hc[0][0], 2), round(hc[3][1] - hc[0][1], 2)],
        "input_past_edge": round(-b.size[1] / 2 - bb.ymin, 2),
        "back_clearance": round(-bb.zmin - b.pcb_t, 2),
    }
